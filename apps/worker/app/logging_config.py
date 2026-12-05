"""Worker 日志：与 API 保持同一 JSON 行格式和脱敏规则。"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime

SERVICE_NAME = "construction-pm-worker"
_CREDENTIAL_IN_URL = re.compile(r"(://[^:/@\s]+:)[^@\s]+(@)")
_SENSITIVE_KEYS = re.compile(
    r"(password|passwd|secret|token|authorization|api[_-]?key|dsn|database_url|redis_url)",
    re.IGNORECASE,
)


def mask_sensitive(text: str) -> str:
    masked = _CREDENTIAL_IN_URL.sub(r"\1******\2", text)
    for match in _SENSITIVE_KEYS.finditer(masked):
        masked = masked.replace(match.group(0), match.group(0)[:2] + "******")
    return masked


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service": SERVICE_NAME,
            "logger": record.name,
            "message": mask_sensitive(record.getMessage()),
        }
        if record.exc_info:
            payload["error_type"] = record.exc_info[0].__name__ if record.exc_info[0] else "Unknown"
            payload["error"] = mask_sensitive(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level.upper())
