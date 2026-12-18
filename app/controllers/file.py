import hashlib
import mimetypes
import re
from pathlib import Path
from typing import Optional

from fastapi import HTTPException, UploadFile
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.config import get_config_value
from app.core.crud import CRUDBase
from app.core.exceptions import NotFoundError
from app.core.storage import StorageBackend, local_storage
from app.models.admin import User
from app.models.file import FileRecord

# 严禁上传的危险可执行/脚本扩展名
FORBIDDEN_EXTENSIONS: frozenset[str] = frozenset(
    {
        "exe",
        "dll",
        "bat",
        "cmd",
        "com",
        "msi",
        "sh",
        "bash",
        "zsh",
        "ps1",
        "py",
        "pyc",
        "pyo",
        "php",
        "phtml",
        "jsp",
        "jspx",
        "asp",
        "aspx",
        "rb",
        "pl",
        "cgi",
        "jar",
        "war",
        "so",
        "dylib",
        "vbs",
        "wsf",
        "hta",
    }
)

AVATAR_EXTENSIONS: frozenset[str] = frozenset({"jpg", "jpeg", "png", "gif", "webp"})

_EXECUTABLE_MAGICS: tuple[bytes, ...] = (
    b"MZ",
    b"\x7fELF",
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xce\xfa\xed\xfe",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
)

_DANGEROUS_SVG_RE = re.compile(
    r"<\s*script\b|javascript\s*:|vbscript\s*:|<\s*foreignobject\b|on[a-z]+\s*=|<\?(?:php|=)",
    re.IGNORECASE,
)

_DANGEROUS_TEXT_RE = re.compile(r"<\?(?:php|=)|<\s*script\b", re.IGNORECASE)

_MIME_OVERRIDES: dict[str, str] = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "svg": "image/svg+xml",
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "csv": "text/csv",
    "txt": "text/plain",
    "zip": "application/zip",
}


def _decode_text_strict(content: bytes, ext: str) -> str:
    """校验文本文件不含空字节且可正常解码为文本。"""
    if b"\x00" in content:
        raise HTTPException(status_code=400, detail=f".{ext} 文件包含非法二进制空字节")
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise HTTPException(status_code=400, detail=f".{ext} 文件不是有效的文本编码")


def validate_file_magic(content: bytes, ext: str) -> None:
    """校验文件内容魔数与文本安全特征，拦截伪造扩展名的可执行/危险文件。"""
    if content.startswith(_EXECUTABLE_MAGICS):
        raise HTTPException(status_code=400, detail="检测到可执行文件头，禁止上传")

    if ext == "png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(status_code=400, detail="文件内容与 .png 格式不匹配")
    elif ext in ("jpg", "jpeg"):
        if not content.startswith(b"\xff\xd8\xff"):
            raise HTTPException(status_code=400, detail=f"文件内容与 .{ext} 格式不匹配")
    elif ext == "gif":
        if not content.startswith((b"GIF87a", b"GIF89a")):
            raise HTTPException(status_code=400, detail="文件内容与 .gif 格式不匹配")
    elif ext == "webp":
        if len(content) < 12 or content[:4] != b"RIFF" or content[8:12] != b"WEBP":
            raise HTTPException(status_code=400, detail="文件内容与 .webp 格式不匹配")
    elif ext == "pdf":
        if not content.lstrip(b"\xef\xbb\xbf\r\n\t ").startswith(b"%PDF-"):
            raise HTTPException(status_code=400, detail="文件内容与 .pdf 格式不匹配")
    elif ext in ("zip", "docx", "xlsx"):
        if not content.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
            raise HTTPException(status_code=400, detail=f"文件内容与 .{ext} 格式不匹配")
    elif ext in ("doc", "xls"):
        ole2_magic = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
        if ext == "doc":
            if not (content.startswith(ole2_magic) or content.lstrip().startswith(b"{\\rtf")):
                raise HTTPException(status_code=400, detail="文件内容与 .doc 格式不匹配")
        elif not content.startswith(ole2_magic):
            raise HTTPException(status_code=400, detail="文件内容与 .xls 格式不匹配")
    elif ext == "svg":
        text = _decode_text_strict(content, ext)
        if "<svg" not in text.lower():
            raise HTTPException(status_code=400, detail="文件内容不是有效的 SVG 图形")
        if _DANGEROUS_SVG_RE.search(text):
            raise HTTPException(status_code=400, detail="SVG 文件包含危险脚本或事件特征，禁止上传")
    elif ext in ("csv", "txt"):
        text = _decode_text_strict(content, ext)
        stripped = text.lstrip()
        if stripped.startswith("#!") or _DANGEROUS_TEXT_RE.search(text):
            raise HTTPException(status_code=400, detail=f".{ext} 文件包含危险可执行脚本特征，禁止上传")


class FileController(CRUDBase[FileRecord, BaseModel, BaseModel]):
    """文件记录与上传下载控制器。"""

    def __init__(self) -> None:
        super().__init__(model=FileRecord)

    async def upload_file(
        self,
        session: AsyncSession,
        *,
        file: UploadFile,
        is_public: bool = False,
        biz_type: Optional[str] = None,
        biz_id: Optional[int] = None,
        allowed_override: frozenset[str] | None = None,
        storage: StorageBackend = local_storage,
    ) -> FileRecord:
        """校验扩展名白名单、大小、魔数与安全特征，计算 SHA256 并落盘入库。"""
        max_size_mb = await get_config_value(session, "infra.upload_max_size_mb")
        allowed_extensions = await get_config_value(session, "infra.upload_allowed_extensions")

        if not isinstance(max_size_mb, (int, float)) or float(max_size_mb) <= 0:
            raise HTTPException(status_code=500, detail="系统参数 infra.upload_max_size_mb 配置非法")
        if not isinstance(allowed_extensions, list):
            raise HTTPException(status_code=500, detail="系统参数 infra.upload_allowed_extensions 必须为数组")

        allowed_set = {str(item).strip().lstrip(".").lower() for item in allowed_extensions if str(item).strip()}
        if allowed_override is not None:
            allowed_set = allowed_set & allowed_override

        raw_name = (file.filename or "").replace("\x00", "").strip()
        safe_name = Path(raw_name.replace("\\", "/")).name
        if not safe_name or "." not in safe_name:
            raise HTTPException(status_code=400, detail="文件名必须包含有效扩展名")

        ext = Path(safe_name).suffix.lstrip(".").lower()
        if not ext or not ext.isalnum():
            raise HTTPException(status_code=400, detail="非法文件扩展名")

        if ext in FORBIDDEN_EXTENSIONS:
            raise HTTPException(status_code=400, detail=f"出于安全策略，严禁上传可执行或脚本文件 (.{ext})")
        if ext not in allowed_set:
            raise HTTPException(status_code=400, detail=f"不允许上传扩展名为 .{ext} 的文件")

        content = await file.read()
        if not content:
            raise HTTPException(status_code=400, detail="不允许上传空文件")

        max_bytes = int(float(max_size_mb) * 1024 * 1024)
        if len(content) > max_bytes:
            raise HTTPException(status_code=400, detail=f"文件大小超过限制 ({max_size_mb} MB)")

        validate_file_magic(content, ext)

        sha256_hex = hashlib.sha256(content).hexdigest()
        mime_type = _MIME_OVERRIDES.get(ext) or file.content_type or mimetypes.guess_type(safe_name)[0]
        if not mime_type:
            mime_type = "application/octet-stream"

        relative_path = storage.generate_relative_path(ext)
        await storage.save(relative_path, content)

        try:
            record = await self.create(
                session,
                {
                    "name": safe_name[:255],
                    "storage_path": relative_path,
                    "url": "",
                    "mime_type": mime_type[:128],
                    "size": len(content),
                    "sha256": sha256_hex,
                    "storage": "local",
                    "is_public": is_public,
                    "biz_type": biz_type[:64] if biz_type else None,
                    "biz_id": biz_id,
                },
            )
            record.url = f"/api/v1/file/public/{record.id}" if is_public else f"/api/v1/file/download/{record.id}"
            await session.flush()
            await session.refresh(record)
            return record
        except Exception:
            await storage.delete(relative_path)
            raise

    async def upload_avatar(
        self,
        session: AsyncSession,
        *,
        user_id: int,
        file: UploadFile,
        storage: StorageBackend = local_storage,
    ) -> FileRecord:
        """上传用户头像并更新当前用户 avatar_file_id。"""
        user = await session.scalar(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
        if user is None:
            raise NotFoundError(f"User(id={user_id}) 不存在")

        record = await self.upload_file(
            session,
            file=file,
            is_public=True,
            biz_type="avatar",
            biz_id=user_id,
            allowed_override=AVATAR_EXTENSIONS,
            storage=storage,
        )
        user.avatar_file_id = record.id
        await session.flush()
        return record

    async def delete_file_record(self, session: AsyncSession, *, file_id: int) -> str:
        """删除文件数据库记录并返回待清理的相对存储路径。"""
        record = await self.get(session, id=file_id)
        storage_path = record.storage_path
        await self.remove(session, id=file_id, hard=True)
        return storage_path


file_controller = FileController()
