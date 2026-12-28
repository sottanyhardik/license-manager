import logging
from unittest import mock

from django.test import RequestFactory

from apps.core.middleware import _get_client_ip
from apps.license.parsers import dfia_pdf


class _Resp:
    def __init__(self, status=200, location=None, content=b"%PDF-1", text=""):
        self.status_code, self.headers, self.content, self.text = status, ({"Location": location} if location else {}), content, text
        self.is_redirect = location is not None and status in (301, 302)
        self.url = ""


def test_redirect_off_dgft_is_refused():
    session = mock.Mock()
    session.get.return_value = _Resp(302, location="http://169.254.169.254/latest/meta-data")
    assert dfia_pdf._get_dgft(session, "https://www.dgft.gov.in/x") is None
    assert session.get.call_count == 1  # never requested the internal address


def test_redirect_within_dgft_is_followed():
    session = mock.Mock()
    session.get.side_effect = [_Resp(302, location="/next"), _Resp(200)]
    assert dfia_pdf._get_dgft(session, "https://www.dgft.gov.in/x").status_code == 200
    assert session.get.call_args.args[0] == "https://www.dgft.gov.in/next"


def test_non_dgft_start_url_never_requested():
    session = mock.Mock()
    assert dfia_pdf._get_dgft(session, "https://evil.example/x") is None
    session.get.assert_not_called()


def test_redirect_loop_is_bounded():
    session = mock.Mock()
    session.get.return_value = _Resp(302, location="/again")
    assert dfia_pdf._get_dgft(session, "https://www.dgft.gov.in/x") is None
    assert session.get.call_count == dfia_pdf._MAX_DGFT_REDIRECTS + 1


def test_client_ip_ignores_spoofed_first_forwarded_entry():
    req = RequestFactory().get("/", HTTP_X_FORWARDED_FOR="6.6.6.6, 203.0.113.9", REMOTE_ADDR="10.0.0.1")
    assert _get_client_ip(req) == "203.0.113.9"
    assert _get_client_ip(RequestFactory().get("/", REMOTE_ADDR="10.0.0.1")) == "10.0.0.1"


def test_proxy_credentials_not_logged(caplog):
    from apps.license.services import dgft_ownership

    with caplog.at_level(logging.INFO), mock.patch.object(dgft_ownership.requests, "post", side_effect=RuntimeError("stop")), \
            mock.patch.object(dgft_ownership.requests, "get", side_effect=RuntimeError("stop")):
        try:
            dgft_ownership.fetch_scrip_ownership(
                scrip_number="1", scrip_issue_date="01/01/2020", iec_number="1", app_id="1",
                session_id="s", csrf_token="c", proxy="http://user:s3cret@proxy.example:8080",
            )
        except Exception:
            pass
    assert "proxy.example" in caplog.text
    assert "s3cret" not in caplog.text
