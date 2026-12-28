"""
Custom middleware for License Manager
"""
from django.utils.deprecation import MiddlewareMixin


class DisableCSRFForAPIMiddleware(MiddlewareMixin):
    """
    Disable CSRF validation only for API requests that present token auth.

    The API supports both JWT and DRF session authentication. Session-backed
    requests must keep DRF's CSRF enforcement; bearer-token requests do not use
    cookies as credentials and can safely skip CSRF checks.
    """

    def process_request(self, request):
        if request.path.startswith('/api/') and _uses_token_auth(request):
            setattr(request, '_dont_enforce_csrf_checks', True)
        return None


# ── Activity / Audit Log Middleware ──────────────────────────────────────────
import logging
import os
import re
import sys
import threading
import uuid

from django.db import connection

_logger = logging.getLogger('core.activity')

_DOWNLOAD_KEYWORDS = ('download', 'pdf', 'excel', 'export', 'generate-bill',
                      'balance-pdf', 'balance-excel', 'generate-transfer',
                      'generate-pdf', 'generate-purchase', 'balance-report')
_UPLOAD_KEYWORDS   = ('upload', 'ledger-csv', 'upload-ledger')


def _uses_token_auth(request):
    authorization = request.META.get('HTTP_AUTHORIZATION', '')
    if authorization.lower().startswith('bearer '):
        return True

    method = getattr(request, 'method', '').upper()
    path = getattr(request, 'path', '').lower()
    if method not in {'GET', 'HEAD'} or not any(k in path for k in _DOWNLOAD_KEYWORDS):
        return False

    query_params = getattr(request, 'GET', {})
    return bool(query_params.get('access_token'))


def _get_client_ip(request):
    x_fwd = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_fwd:
        # nginx appends the real peer address as the LAST entry; earlier entries are client-supplied
        # and spoofable, so the audit log must not trust the first one (one proxy: NUM_PROXIES=1).
        return x_fwd.split(',')[-1].strip()
    return request.META.get('REMOTE_ADDR')


def _infer_action(method, path):
    p = path.lower()
    if method == 'DELETE':
        return 'DELETE'
    if method in ('PUT', 'PATCH'):
        return 'UPDATE'
    if method == 'POST':
        if any(k in p for k in _UPLOAD_KEYWORDS):
            return 'UPLOAD'
        if any(k in p for k in _DOWNLOAD_KEYWORDS):
            return 'DOWNLOAD'
        return 'CREATE'
    # GET / HEAD
    if any(k in p for k in _DOWNLOAD_KEYWORDS):
        return 'DOWNLOAD'
    return 'VIEW'


def _infer_module(path):
    parts = [p for p in path.split('/') if p]
    if len(parts) >= 2 and parts[0] == 'api':
        return parts[1][:60]
    return (parts[1] if len(parts) > 1 else path)[:60]


def _infer_resource_id(path):
    for part in path.split('/'):
        if part.isdigit():
            return part
    return ''


def _activity_logging_disabled():
    # Disabled during any test run: manage.py test, pytest, or TESTING=true env var.
    if os.environ.get("TESTING", "").lower() in ("true", "1", "yes"):
        return True
    argv0 = sys.argv[0] if sys.argv else ""
    return "test" in sys.argv or "pytest" in argv0 or argv0.endswith("py.test")


def _start_log_thread(target, *args):
    """Run an audit write in a daemon thread and release its DB connection after.

    Each thread opens its own Postgres connection, and Django does not close it
    when the thread ends. Without the explicit close, every logged request
    leaves an idle session behind until max_connections is exhausted.
    """
    def _run():
        try:
            target(*args)
        finally:
            connection.close()
    threading.Thread(target=_run, daemon=True).start()


def _write_log_entry(user, request, status_code):
    if _activity_logging_disabled():
        return
    try:
        from apps.core.models import ActivityLog
        path   = request.path
        method = request.method
        ActivityLog.objects.create(
            user=user,
            username=user.username or '',
            action=_infer_action(method, path),
            module=_infer_module(path),
            resource_id=_infer_resource_id(path),
            description=f"{_infer_action(method,path)} {_infer_module(path)}"[:500],
            endpoint=path[:500],
            method=method,
            ip_address=_get_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:400],
            status_code=status_code,
        )
    except Exception:
        _logger.exception('ActivityLog: failed to write log entry')


class ActivityLogMiddleware:
    """Logs every authenticated API request asynchronously."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if (
            request.path.startswith('/api/')
            and request.method != 'OPTIONS'
            and hasattr(request, 'user')
            and getattr(request.user, 'is_authenticated', False)
        ):
            _start_log_thread(_write_log_entry, request.user, request, response.status_code)
        return response


# ── Explicit helpers called from login / logout views ────────────────────────

def log_login(user, request):
    _explicit(user, request, 'LOGIN', 'User logged in', status_code=200)


def log_logout(user, request):
    _explicit(user, request, 'LOGOUT', 'User logged out', status_code=205)


def _explicit(user, request, action, description, *, status_code):
    if _activity_logging_disabled():
        return

    def _do():
        try:
            from apps.core.models import ActivityLog
            ActivityLog.objects.create(
                user=user,
                username=getattr(user, 'username', '') or '',
                action=action,
                module='auth',
                description=description,
                endpoint=getattr(request, 'path', '')[:500],
                method=getattr(request, 'method', ''),
                ip_address=_get_client_ip(request),
                user_agent=(request.META.get('HTTP_USER_AGENT', '')[:400]
                            if hasattr(request, 'META') else ''),
                status_code=status_code,
            )
        except Exception:
            _logger.exception('ActivityLog explicit write failed')
    _start_log_thread(_do)


_REQUEST_ID_OK = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestIDMiddleware:
    """Tag each request with an ID (reuse a sane inbound X-Request-ID, else make one).

    Exposed as ``request.request_id`` and echoed in the ``X-Request-ID`` response header so a
    user-reported failure can be matched to server logs. Inbound values are only trusted when
    they are short and ``[A-Za-z0-9._-]`` (no header/log injection).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        inbound = request.headers.get("X-Request-ID", "")
        request.request_id = inbound if _REQUEST_ID_OK.match(inbound) else uuid.uuid4().hex
        response = self.get_response(request)
        response["X-Request-ID"] = request.request_id
        return response
