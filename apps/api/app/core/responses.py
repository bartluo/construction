"""统一成功响应信封。

结构遵循 docs/engineering/10_API_CONVENTIONS.md：

- 单个资源：``{"data": ..., "request_id": "..."}``
- 列表：``{"data": [], "page": {...}, "request_id": "..."}``

错误结构由 ``app.core.exceptions`` 统一生成，不在此模块。
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.core.request_context import get_request_id


class PageInfo(BaseModel):
    """cursor 分页元信息。"""

    next_cursor: str | None = None
    limit: int = Field(default=50, ge=1, le=100)
    has_more: bool = False
    page: int | None = Field(default=None, ge=1)
    total: int | None = Field(default=None, ge=0)
    total_pages: int | None = Field(default=None, ge=0)


class Envelope[T](BaseModel):
    """成功响应信封。"""

    data: T
    request_id: str
    page: PageInfo | None = None


def build_envelope(data: Any, *, page: PageInfo | None = None) -> dict[str, Any]:
    """构造成功响应体，request_id 取自当前请求上下文。"""
    body: dict[str, Any] = {"data": data, "request_id": get_request_id()}
    if page is not None:
        body["page"] = page.model_dump(exclude_none=True, exclude={"next_cursor"})
        body["page"]["next_cursor"] = page.next_cursor
    return body
