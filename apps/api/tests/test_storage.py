"""本地存储适配器与路径穿越防护测试。"""

from __future__ import annotations

import pytest

from app.core.exceptions import NotFoundError
from app.infrastructure.storage.local import LocalStorageAdapter


@pytest.fixture
def adapter(tmp_path: object) -> LocalStorageAdapter:
    return LocalStorageAdapter(str(tmp_path))


async def test_save_read_exists_delete(adapter: LocalStorageAdapter) -> None:
    key = await adapter.save("contracts/a.txt", b"hello")
    assert key == "contracts/a.txt"
    assert await adapter.exists("contracts/a.txt") is True
    assert await adapter.read("contracts/a.txt") == b"hello"
    await adapter.delete("contracts/a.txt")
    assert await adapter.exists("contracts/a.txt") is False


async def test_read_missing_raises_not_found(adapter: LocalStorageAdapter) -> None:
    with pytest.raises(NotFoundError):
        await adapter.read("missing.bin")


async def test_delete_is_idempotent(adapter: LocalStorageAdapter) -> None:
    await adapter.delete("never-existed.txt")  # 不抛异常


@pytest.mark.parametrize(
    "evil_path",
    [
        "../escape.txt",
        "foo/../../escape.txt",
        "/etc/passwd",
        "C:/Windows/system32",
        "..\\..\\windows.txt",
        "//server/share",
    ],
)
async def test_path_traversal_rejected(adapter: LocalStorageAdapter, evil_path: str) -> None:
    with pytest.raises(ValueError, match=r"路径|存储键"):
        await adapter.save(evil_path, b"x")


async def test_unsafe_filename_sanitized(adapter: LocalStorageAdapter) -> None:
    key = await adapter.save("dir/a:b?.txt", b"x")
    assert ":" not in key and "?" not in key
    assert await adapter.exists(key)


async def test_empty_key_rejected(adapter: LocalStorageAdapter) -> None:
    with pytest.raises(ValueError):
        await adapter.save("   ", b"x")
