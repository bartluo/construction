"""本地磁盘存储适配器。

安全要求：
- 所有相对路径规范化后必须位于 STORAGE_ROOT 之内，阻止路径穿越（../）；
- 非法文件名字符清洗，拒绝绝对路径与 Windows 盘符；
- 写入采用临时文件 + 原子替换，避免半截文件。
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from app.core.exceptions import NotFoundError
from app.infrastructure.storage.base import StorageInterface

_UNSAFE_NAME = re.compile(r'[<>:"|?*\x00-\x1f]')


class LocalStorageAdapter(StorageInterface):
    def __init__(self, root: str) -> None:
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def _resolve(self, relative_path: str) -> Path:
        if not relative_path or relative_path.isspace():
            raise ValueError("存储键不能为空")
        # 统一为正斜杠后拒绝绝对路径、盘符、UNC 与家目录
        normalized = relative_path.replace("\\", "/").lstrip("/")
        if relative_path.replace("\\", "/").startswith("/") or normalized.startswith("~"):
            raise ValueError("非法存储键：不允许绝对路径")
        if re.match(r"^[a-zA-Z]:", normalized):
            raise ValueError("非法存储键：不允许盘符")
        # 逐段清洗非法字符，丢弃 "." / ".."
        clean_parts: list[str] = []
        for part in normalized.split("/"):
            part = _UNSAFE_NAME.sub("_", part).strip()
            if part in {"", "."}:
                continue
            if part == "..":
                # 显式拒绝父目录跳转，而不是静默清洗，防止调用方误用
                raise ValueError("路径穿越被拒绝")
            clean_parts.append(part)
        if not clean_parts:
            raise ValueError("非法存储键：清洗后无有效路径")
        target = self._root.joinpath(*clean_parts).resolve()
        # 关键防护：解析后的真实路径必须仍在根目录内
        if target != self._root and self._root not in target.parents:
            raise ValueError("路径穿越被拒绝")
        return target

    async def save(self, relative_path: str, data: bytes) -> str:
        # 本地适配器本质是阻塞磁盘 IO 的异步包装；MinIO 适配器未来改用真异步 SDK
        target = self._resolve(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        # 同目录临时文件 + os.replace 原子落盘
        fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=".tmp-", suffix=".part")
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
            os.replace(tmp_name, target)
        except BaseException:
            Path(tmp_name).unlink(missing_ok=True)
            raise
        return target.relative_to(self._root).as_posix()

    async def read(self, relative_path: str) -> bytes:
        target = self._resolve(relative_path)
        if not target.is_file():
            raise NotFoundError(f"附件不存在: {relative_path}")
        return target.read_bytes()

    async def exists(self, relative_path: str) -> bool:
        return self._resolve(relative_path).is_file()

    async def delete(self, relative_path: str) -> None:
        target = self._resolve(relative_path)
        target.unlink(missing_ok=True)
