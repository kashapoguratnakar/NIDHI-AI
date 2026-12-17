"""Structured logging with secret redaction."""

import logging
import re

_SECRET_PATTERN = re.compile(r"(gsk_[A-Za-z0-9_]+|Bearer\s+[A-Za-z0-9._-]+)", re.IGNORECASE)


class SecretRedactionFilter(logging.Filter):
    """Mask API keys and bearer tokens before log records are emitted."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _SECRET_PATTERN.sub("[REDACTED]", record.msg)
        if record.args:
            redacted_args = tuple(
                _SECRET_PATTERN.sub("[REDACTED]", arg) if isinstance(arg, str) else arg
                for arg in (record.args if isinstance(record.args, tuple) else (record.args,))
            )
            record.args = redacted_args
        return True


def configure_logging(debug: bool = False) -> None:
    """Configure root logger format and attach secret redaction."""
    level = logging.DEBUG if debug else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )
    redactor = SecretRedactionFilter()
    for handler in logging.getLogger().handlers:
        handler.addFilter(redactor)
