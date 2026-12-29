"""AutomationJob state machine. Every transition runs under a row lock and writes an AutomationEvent.

PENDING -claim-> RUNNING -> SUCCEEDED | PENDING (retry + exponential backoff) | FAILED (non-retryable) | DEAD (retries
exhausted = dead-letter) | NEEDS_HUMAN (CAPTCHA/OTP/MFA hand-off; never bypassed). PAUSED/CANCELLED are operator controls.
"""
from __future__ import annotations

import re
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from apps.automation.models import AutomationEvent, AutomationJob as J

BASE_BACKOFF_SECONDS = 30
MAX_BACKOFF_SECONDS = 3600
MAX_ERROR_CHARS = 2000

_SECRET_KEY = re.compile(r"password|passwd|pwd|secret|token|cookie|otp|authorization|api_?key", re.I)
_SECRET_TEXT = re.compile(r"(?i)\b(password|passwd|pwd|token|secret|cookie|otp|authorization|api[_-]?key)\b(\s*[=:]\s*)\S+")

_ALLOWED = {
    J.PENDING: {J.RUNNING, J.PAUSED, J.CANCELLED},
    J.RUNNING: {J.SUCCEEDED, J.PENDING, J.FAILED, J.DEAD, J.NEEDS_HUMAN, J.CANCELLED},
    J.NEEDS_HUMAN: {J.PENDING, J.CANCELLED},
    J.PAUSED: {J.PENDING, J.CANCELLED},
    J.FAILED: {J.PENDING},  # operator requeue only
    J.DEAD: {J.PENDING},
}


class InvalidTransition(Exception):
    pass


def backoff_seconds(attempt: int) -> int:
    return min(BASE_BACKOFF_SECONDS * 2 ** max(attempt - 1, 0), MAX_BACKOFF_SECONDS)


def redact(text: str) -> str:
    return _SECRET_TEXT.sub(r"\1\2[REDACTED]", text or "")[:MAX_ERROR_CHARS]


def _assert_no_secrets(value, path="payload"):
    if isinstance(value, dict):
        for k, v in value.items():
            if _SECRET_KEY.search(str(k)):
                raise ValueError(f"{path}.{k}: automation payloads must not carry secrets")
            _assert_no_secrets(v, f"{path}.{k}")
    elif isinstance(value, (list, tuple)):
        for i, v in enumerate(value):
            _assert_no_secrets(v, f"{path}[{i}]")


def _event(job: J, old: str, new: str, note: str = "") -> None:
    AutomationEvent.objects.create(job=job, from_status=old, to_status=new, note=redact(note))


def _move(job: J, new: str, note: str = "") -> J:
    if new not in _ALLOWED.get(job.status, set()):
        raise InvalidTransition(f"{job.status} -> {new} is not allowed")
    old, job.status = job.status, new
    if new in J.TERMINAL:
        job.finished_at = timezone.now()
    job.save()
    _event(job, old, new, note)
    return job


def _locked(job_id: int) -> J:
    return J.objects.select_for_update().get(pk=job_id)


def create_job(*, job_type: str, key: str, payload: dict | None = None, max_attempts: int = 5, user=None) -> tuple[J, bool]:
    """→ (job, created). Idempotent by (job_type, key)."""
    _assert_no_secrets(payload or {})
    existing = J.objects.filter(job_type=job_type, key=key).first()
    if existing:
        return existing, False
    try:
        with transaction.atomic():
            job = J.objects.create(job_type=job_type, key=key, payload=payload or {}, max_attempts=max_attempts, created_by=user)
            _event(job, "", J.PENDING, "created")
        return job, True
    except IntegrityError:
        return J.objects.get(job_type=job_type, key=key), False


def due_jobs(job_type: str | None = None, limit: int = 50):
    now = timezone.now()
    qs = J.objects.filter(status=J.PENDING).filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now))
    return qs.filter(job_type=job_type).order_by("id")[:limit] if job_type else qs.order_by("id")[:limit]


@transaction.atomic
def claim(job_id: int) -> J | None:
    """Atomically take a due PENDING job (None if taken, paused, not due or terminal)."""
    now = timezone.now()
    job = (J.objects.select_for_update(skip_locked=True)
           .filter(pk=job_id, status=J.PENDING).filter(Q(next_attempt_at__isnull=True) | Q(next_attempt_at__lte=now)).first())
    if job is None:
        return None
    job.attempts += 1
    job.started_at, job.next_attempt_at = now, None
    return _move(job, J.RUNNING, f"attempt {job.attempts}/{job.max_attempts}")


@transaction.atomic
def succeed(job_id: int, result: dict | None = None) -> J:
    job = _locked(job_id)
    job.result = result or {}
    return _move(job, J.SUCCEEDED)


@transaction.atomic
def fail(job_id: int, error: str, *, retryable: bool = True) -> J:
    job = _locked(job_id)
    job.last_error = redact(error)
    if not retryable:
        return _move(job, J.FAILED, job.last_error)
    if job.attempts >= job.max_attempts:
        return _move(job, J.DEAD, f"retries exhausted: {job.last_error}")
    job.next_attempt_at = timezone.now() + timedelta(seconds=backoff_seconds(job.attempts))
    return _move(job, J.PENDING, f"retry in {backoff_seconds(job.attempts)}s: {job.last_error}")


@transaction.atomic
def need_human(job_id: int, *, reason: str, prompt: str = "") -> J:
    """CAPTCHA/OTP/MFA hand-off. The job waits for a person; it never solves or bypasses the challenge."""
    job = _locked(job_id)
    job.human_reason, job.human_prompt = reason, prompt
    return _move(job, J.NEEDS_HUMAN, reason)


@transaction.atomic
def resolve_human(job_id: int) -> J:
    job = _locked(job_id)
    if job.status != J.NEEDS_HUMAN:
        raise InvalidTransition(f"{job.status} is not waiting for a human")
    job.attempts = max(job.attempts - 1, 0)  # waiting for a person is not a failed attempt
    job.human_reason, job.human_prompt, job.next_attempt_at = "", "", None
    return _move(job, J.PENDING, "human step done")


@transaction.atomic
def pause(job_id: int) -> J:
    return _move(_locked(job_id), J.PAUSED)


@transaction.atomic
def resume(job_id: int) -> J:
    job = _locked(job_id)
    if job.status != J.PAUSED:
        raise InvalidTransition(f"{job.status} is not paused")
    return _move(job, J.PENDING, "resumed")


@transaction.atomic
def cancel(job_id: int) -> J:
    return _move(_locked(job_id), J.CANCELLED)


@transaction.atomic
def requeue(job_id: int) -> J:
    """Operator replay of a FAILED/DEAD job: attempts reset, error kept for the record."""
    job = _locked(job_id)
    job.attempts, job.next_attempt_at, job.finished_at = 0, None, None
    return _move(job, J.PENDING, "requeued by operator")


def save_progress(job_id: int, result: dict) -> bool:
    """Persist partial step results of a RUNNING job (no state change). False if the job is no longer running."""
    return bool(J.objects.filter(pk=job_id, status=J.RUNNING).update(result=result, updated_on=timezone.now()))


def is_cancelled(job_id: int) -> bool:
    return J.objects.filter(pk=job_id, status=J.CANCELLED).exists()
