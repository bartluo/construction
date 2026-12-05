"""存储接口：业务模块只允许依赖该抽象，不允许直接使用文件系统路径。"""

from __future__ import annotations

from abc import ABC, abstractmethod


class StorageInterface(ABC):
    """附件存储的最小契约，未来 MinIO 适配器实现同一接口即可替换。"""

    @abstractmethod
    async def save(self, relative_path: str, data: bytes) -> str:
        """保存字节内容，返回可用于再次读取的相对存储键。"""

    @abstractmethod
    async def read(self, relative_path: str) -> bytes:
        """读取完整文件内容；不存在时抛出 NotFoundError。"""

    @abstractmethod
    async def exists(self, relative_path: str) -> bool:
        """判断对象是否存在。"""

    @abstractmethod
    async def delete(self, relative_path: str) -> None:
        """删除对象；对象不存在时静默成功（删除应具备幂等性）。"""
