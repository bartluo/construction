"""统一日志：JSON 行格式 + 敏感信息脱敏。

日志字段固定包含时间、级别、服务名、request_id、模块、消息、错误类型。
密码、Token、Authorization、连接串等敏感内容在输出前统一掩码。
"""

from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime

from app.core.request_context import get_request_id

SERVICE_NAME = "construction-pm-api"

# 命中这些关键字的字段/内容需要脱敏
_SENSITIVE_KEYS = re.compile(
    r"(password|passwd|secret|token|authorization|api[_-]?key|dsn|database_url|redis_url)",
    re.IGNORECASE,
)
# 直接匹配连接串中的凭据，例如 postgresql://user:pass@host
_CREDENTIAL_IN_URL = re.compile(r"(://[^:/@\s]+:)[^@\s]+(@)")


def mask_sensitive(text: str) -> str:
    """把文本中的敏感片段替换为 ******。"""
    masked = _CREDENTIAL_IN_URL.sub(r"\1******\2", text)
    for match in _SENSITIVE_KEYS.finditer(masked):
        masked = masked.replace(match.group(0), match.group(0)[:2] + "******")
    return masked


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "service": SERVICE_NAME,
            "request_id": get_request_id(),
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
    # 降低访问日志库的噪音，应用日志仍记录请求中间件
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
