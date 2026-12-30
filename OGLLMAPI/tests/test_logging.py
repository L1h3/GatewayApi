import json
import logging
import sys

from app.core.logging import (
    ContextFilter,
    JsonFormatter,
    SensitiveDataFilter,
    bind_log_context,
    configure_logging,
    redact_text,
    reset_log_context,
)
from app.core.request_id import get_request_id, normalize_request_id


def test_redact_text_hides_common_secrets():
    message = (
        "api_key=sk-testsecret123456 "
        '"password": "quotedpass" '
        "password=plainpass "
        "Authorization: Bearer sk-live-abcdef123456"
    )

    redacted = redact_text(message)

    assert "sk-testsecret123456" not in redacted
    assert "quotedpass" not in redacted
    assert "plainpass" not in redacted
    assert "sk-live-abcdef123456" not in redacted
    assert redacted.count("[REDACTED]") >= 3


def test_context_filter_adds_request_context():
    token = bind_log_context(
        request_id="req-123",
        method="POST",
        path="/v1/chat/completions",
        user_id="user-1",
        org_id="org-1",
        api_key_id="key-1",
    )
    try:
        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="hello",
            args=(),
            exc_info=None,
        )

        assert ContextFilter().filter(record) is True

        assert record.request_id == "req-123"
        assert record.method == "POST"
        assert record.path == "/v1/chat/completions"
        assert record.user_id == "user-1"
        assert record.org_id == "org-1"
        assert record.api_key_id == "key-1"
    finally:
        reset_log_context(token)


def test_json_formatter_outputs_context_and_redacted_message():
    token = bind_log_context(request_id="req-json", path="/api/test")
    try:
        record = logging.LogRecord(
            name="test.logger",
            level=logging.ERROR,
            pathname=__file__,
            lineno=42,
            msg="failed with token=%s",
            args=("sk-secret123456789",),
            exc_info=None,
        )
        ContextFilter().filter(record)
        SensitiveDataFilter().filter(record)

        payload = json.loads(JsonFormatter().format(record))

        assert payload["request_id"] == "req-json"
        assert payload["path"] == "/api/test"
        assert payload["level"] == "ERROR"
        assert "sk-secret123456789" not in payload["message"]
        assert "[REDACTED]" in payload["message"]
        assert payload["location"].endswith(":42")
    finally:
        reset_log_context(token)


def test_json_formatter_redacts_exception_text():
    try:
        raise RuntimeError("upstream failed with api_key=sk-exception123456")
    except RuntimeError:
        record = logging.LogRecord(
            name="test.logger",
            level=logging.ERROR,
            pathname=__file__,
            lineno=80,
            msg="exception happened",
            args=(),
            exc_info=sys.exc_info(),
        )

    ContextFilter().filter(record)
    payload = json.loads(JsonFormatter().format(record))

    assert "sk-exception123456" not in payload["exception"]
    assert "[REDACTED]" in payload["exception"]


def test_get_request_id_reuses_request_state():
    class State:
        request_id = "req-from-state"

    class Request:
        state = State()
        headers = {"X-Request-Id": "req-from-header"}

    assert get_request_id(Request()) == "req-from-state"


def test_normalize_long_request_id_to_uuid():
    raw = "x" * 80
    normalized = normalize_request_id(raw)

    assert len(normalized) == 36
    assert normalized == normalize_request_id(raw)


def test_configure_logging_writes_error_file(monkeypatch, tmp_path):
    log_file = tmp_path / "ogllmapi.log"
    error_log_file = tmp_path / "ogllmapi-error.log"
    monkeypatch.setenv("LOG_FORMAT", "json")
    monkeypatch.setenv("LOG_FILE", str(log_file))
    monkeypatch.setenv("ERROR_LOG_FILE", str(error_log_file))

    configure_logging()
    logging.getLogger("test.file").error("failed api_key=sk-errorfile123456")
    for handler in logging.getLogger().handlers:
        handler.flush()

    error_text = error_log_file.read_text()
    assert "failed api_key=[REDACTED]" in error_text
    assert "sk-errorfile123456" not in error_text
