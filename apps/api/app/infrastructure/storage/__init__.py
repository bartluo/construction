"""附件存储抽象与适配器。"""

from app.infrastructure.storage.base import StorageInterface
from app.infrastructure.storage.local import LocalStorageAdapter

__all__ = ["LocalStorageAdapter", "StorageInterface", "build_storage"]


def build_storage(backend: str, root: str) -> StorageInterface:
    """工厂：当前仅实现 local；minio 保留扩展位（P0-A 不部署）。"""
    if backend == "local":
        return LocalStorageAdapter(root)
    if backend == "minio":
        # 预留：未来在此返回 MinioStorageAdapter，业务模块只依赖 StorageInterface
        raise NotImplementedError("MinIO 适配器属于后续阶段，P0-A 未实现")
    raise ValueError(f"未知存储后端: {backend}")
