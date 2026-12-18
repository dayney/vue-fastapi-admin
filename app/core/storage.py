import asyncio
import uuid
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path

from app.settings.config import settings


def _write_file_sync(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def _read_file_sync(path: Path) -> bytes:
    return path.read_bytes()


def _delete_file_sync(path: Path) -> bool:
    if not path.exists():
        return False
    path.unlink()
    return True


def _exists_file_sync(path: Path) -> bool:
    return path.is_file()


class StorageBackend(ABC):
    """抽象文件存储后端接口。"""

    @abstractmethod
    def resolve_path(self, relative_path: str) -> Path:
        """校验并解析存储相对路径，防止路径穿越。"""

    @abstractmethod
    def generate_relative_path(self, ext: str) -> str:
        """按 YYYY/MM/<uuid>.<ext> 规则生成存储相对路径。"""

    @abstractmethod
    async def save(self, relative_path: str, content: bytes) -> str:
        """异步保存文件字节内容，返回规范化相对路径。"""

    @abstractmethod
    async def read(self, relative_path: str) -> bytes:
        """异步读取文件字节内容。"""

    @abstractmethod
    async def delete(self, relative_path: str) -> bool:
        """异步删除物理文件，文件存在并删除返回 True。"""

    @abstractmethod
    async def exists(self, relative_path: str) -> bool:
        """异步检查文件是否存在。"""


class LocalStorage(StorageBackend):
    """本地磁盘文件存储实现（所有文件 IO 均通过 asyncio.to_thread 异步执行）。"""

    def __init__(self, root_dir: str | Path | None = None) -> None:
        self._explicit_root = Path(root_dir) if root_dir is not None else None

    @property
    def root_dir(self) -> Path:
        raw = self._explicit_root if self._explicit_root is not None else Path(settings.STORAGE_DIR)
        if not raw.is_absolute():
            raw = Path(settings.BASE_DIR) / raw
        return raw.resolve()

    def resolve_path(self, relative_path: str) -> Path:
        """校验相对路径严格位于 root_dir 之内，杜绝路径穿越与绝对路径注入。"""
        if not relative_path or not relative_path.strip():
            raise ValueError("存储路径不能为空")
        if "\x00" in relative_path:
            raise ValueError("存储路径包含非法空字节")
        if relative_path.startswith(("/", "\\")) or Path(relative_path).is_absolute():
            raise ValueError("非法存储路径：禁止使用绝对路径")

        normalized = relative_path.replace("\\", "/")
        parts = Path(normalized).parts
        if any(part in ("..", "") for part in parts):
            raise ValueError("非法存储路径：禁止路径穿越")

        root = self.root_dir
        candidate = (root / normalized).resolve()
        if candidate == root or not candidate.is_relative_to(root):
            raise ValueError("非法存储路径：目标路径越界")
        return candidate

    def generate_relative_path(self, ext: str) -> str:
        """生成 YYYY/MM/<uuid>.<ext> 格式的相对存储路径。"""
        clean_ext = ext.strip().lstrip(".").lower()
        if not clean_ext or not clean_ext.isalnum():
            raise ValueError(f"非法文件扩展名: {ext}")
        now = datetime.now(timezone.utc)
        return f"{now:%Y}/{now:%m}/{uuid.uuid4().hex}.{clean_ext}"

    async def save(self, relative_path: str, content: bytes) -> str:
        target = self.resolve_path(relative_path)
        await asyncio.to_thread(_write_file_sync, target, content)
        return relative_path.replace("\\", "/")

    async def read(self, relative_path: str) -> bytes:
        target = self.resolve_path(relative_path)
        return await asyncio.to_thread(_read_file_sync, target)

    async def delete(self, relative_path: str) -> bool:
        target = self.resolve_path(relative_path)
        return await asyncio.to_thread(_delete_file_sync, target)

    async def exists(self, relative_path: str) -> bool:
        target = self.resolve_path(relative_path)
        return await asyncio.to_thread(_exists_file_sync, target)


local_storage = LocalStorage()
