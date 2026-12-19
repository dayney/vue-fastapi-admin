import asyncio
import csv
import hashlib
import hmac
import io
import json
import re
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import FastAPI, HTTPException
from openpyxl import load_workbook
from pydantic import BaseModel, EmailStr, Field, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.users.import_export import _IMPORT_COLUMNS, _SEX_INPUT_MAP, _split_multi_values
from app.models.admin import Dept, Role, User
from app.models.enums import CommonStatus
from app.models.post import Post
from app.schemas.agent import AgentExecutionMode, AgentSuggestionItem
from app.services.agent.policy import (
    ActionRisk,
    AuthorizedToolScope,
    classify_action_risk,
    is_endpoint_denied,
)
from app.services.agent.schema_normalizer import build_openai_tool_definition, normalize_tool_schema
from app.settings.config import settings

_EMAIL_ADAPTER = TypeAdapter(EmailStr)
_FILE_ID_RE = re.compile(r"^[a-f0-9]{32}$")
_ALLOWED_UPLOAD_EXTS = frozenset({".csv", ".xlsx"})
_MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB
_EXPORT_TTL_SECONDS = 3600  # 1 小时内有效
_MAX_PREVIEW_ROWS = 20

# 中文 / 英文 / 常见别名 -> 标准用户导入列
_HEADER_ALIAS_MAP: dict[str, str] = {
    # username
    "username": "username",
    "user": "username",
    "user_name": "username",
    "account": "username",
    "login": "username",
    "login_name": "username",
    "用户名": "username",
    "账号": "username",
    "账户": "username",
    "登录名": "username",
    "登录账号": "username",
    "工号": "username",
    # alias (姓名)
    "alias": "alias",
    "real_name": "alias",
    "realname": "alias",
    "name": "alias",
    "姓名": "alias",
    "真实姓名": "alias",
    "名字": "alias",
    "员工姓名": "alias",
    # nickname
    "nickname": "nickname",
    "nick": "nickname",
    "display_name": "nickname",
    "昵称": "nickname",
    "显示名": "nickname",
    "花名": "nickname",
    # email
    "email": "email",
    "mail": "email",
    "e-mail": "email",
    "邮箱": "email",
    "电子邮箱": "email",
    "邮箱地址": "email",
    "邮件": "email",
    "公司邮箱": "email",
    # phone
    "phone": "phone",
    "mobile": "phone",
    "tel": "phone",
    "telephone": "phone",
    "cell": "phone",
    "手机": "phone",
    "手机号": "phone",
    "手机号码": "phone",
    "电话": "phone",
    "联系电话": "phone",
    # sex
    "sex": "sex",
    "gender": "sex",
    "性别": "sex",
    # dept_name
    "dept_name": "dept_name",
    "dept": "dept_name",
    "department": "dept_name",
    "department_name": "dept_name",
    "部门": "dept_name",
    "部门名称": "dept_name",
    "所属部门": "dept_name",
    # post_codes
    "post_codes": "post_codes",
    "post_code": "post_codes",
    "post": "post_codes",
    "posts": "post_codes",
    "position": "post_codes",
    "岗位": "post_codes",
    "岗位编码": "post_codes",
    "岗位代码": "post_codes",
    "职位": "post_codes",
    # role_names
    "role_names": "role_names",
    "role_name": "role_names",
    "role": "role_names",
    "roles": "role_names",
    "角色": "role_names",
    "角色名称": "role_names",
    "所属角色": "role_names",
    # password
    "password": "password",
    "pwd": "password",
    "pass": "password",
    "init_password": "password",
    "initial_password": "password",
    "密码": "password",
    "初始密码": "password",
    "默认密码": "password",
    "口令": "password",
}


# ==================== 临时附件与导出文件隔离存储 ====================


def _temp_root() -> Path:
    root = Path(settings.AI_TEMP_DIR)
    if not root.is_absolute():
        root = Path(settings.BASE_DIR) / root
    return root


def _uploads_dir() -> Path:
    path = _temp_root() / "uploads"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _exports_dir() -> Path:
    path = _temp_root() / "exports"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _validate_file_id(file_id: str) -> str:
    cleaned = file_id.strip().lower()
    if not _FILE_ID_RE.match(cleaned):
        raise HTTPException(status_code=400, detail="非法的附件 file_id 格式")
    return cleaned


def _normalize_header_key(raw: str) -> str:
    cleaned = re.sub(r"[\s\*（）()]+", "", raw.strip()).lower()
    if cleaned in _HEADER_ALIAS_MAP:
        return _HEADER_ALIAS_MAP[cleaned]
    raw_lower = raw.strip().lower().lstrip("\ufeff")
    return _HEADER_ALIAS_MAP.get(raw_lower, raw_lower)


def _decode_csv_text(raw_bytes: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别 CSV 文件编码，请使用 UTF-8 或 GB18030 编码保存")


def _parse_xlsx_bytes(raw_bytes: bytes) -> tuple[list[str], list[dict[str, str]]]:
    """同步解析 Excel .xlsx 文件首个非空工作表（需在线程中调用）。"""
    wb = load_workbook(io.BytesIO(raw_bytes), read_only=True, data_only=True)
    try:
        target_ws = None
        for ws in wb.worksheets:
            if ws.max_row and ws.max_row > 0:
                target_ws = ws
                break
        if target_ws is None:
            raise ValueError("Excel 文件中未找到有效工作表")

        rows_iter = target_ws.iter_rows(values_only=True)
        header_row: tuple[Any, ...] | None = None
        for row in rows_iter:
            if row and any(cell is not None and str(cell).strip() for cell in row):
                header_row = row
                break
        if header_row is None:
            raise ValueError("Excel 文件缺少表头行")

        headers = [str(cell).strip() if cell is not None else "" for cell in header_row]
        records: list[dict[str, str]] = []
        for row in rows_iter:
            if not row or not any(cell is not None and str(cell).strip() for cell in row):
                continue
            record: dict[str, str] = {}
            for idx, col_name in enumerate(headers):
                if not col_name:
                    continue
                val = row[idx] if idx < len(row) else None
                record[col_name] = "" if val is None else str(val).strip()
            records.append(record)
        return [h for h in headers if h], records
    finally:
        wb.close()


def _parse_csv_bytes(raw_bytes: bytes) -> tuple[list[str], list[dict[str, str]]]:
    text = _decode_csv_text(raw_bytes)
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("CSV 文件缺少表头行")
    headers = [f.strip().lstrip("\ufeff") for f in reader.fieldnames if f is not None and f.strip()]
    records: list[dict[str, str]] = []
    for raw_row in reader:
        cleaned = {k.strip().lstrip("\ufeff"): (v or "").strip() for k, v in raw_row.items() if k is not None}
        if not any(cleaned.values()):
            continue
        records.append(cleaned)
    return headers, records


def _split_text_row(line: str, sep: str | None) -> list[str]:
    if sep == "whitespace":
        return [part.strip() for part in re.split(r"\s+", line.strip()) if part.strip()]
    assert sep is not None
    return [part.strip() for part in line.split(sep)]


def _parse_raw_roster_text(raw_text: str) -> tuple[list[str], list[dict[str, str]]]:
    """解析聊天框自由粘贴的花名册文本（兼容 TSV/CSV/竖线表格/空白分列/键值对多行格式）。"""
    lines = [line.strip() for line in raw_text.replace("\r\n", "\n").splitlines()]
    non_empty = [line for line in lines if line and not re.match(r"^[-=|`\s]+$", line)]
    if not non_empty:
        raise ValueError("粘贴的花名册文本为空")

    # 形态 1：键值对模式（如 "用户名: zhangsan, 姓名: 张三, 邮箱: zs@example.com, 密码: ..."）
    kv_pattern = re.compile(r"([\u4e00-\u9fa5A-Za-z_]+)\s*[:：=]\s*([^,;，；|\n]+)")
    kv_hits = sum(1 for line in non_empty if len(kv_pattern.findall(line)) >= 2)
    if kv_hits >= max(1, len(non_empty) // 2):
        records: list[dict[str, str]] = []
        headers_seen: list[str] = []
        for line in non_empty:
            pairs = kv_pattern.findall(line)
            if not pairs:
                continue
            row: dict[str, str] = {}
            for k, v in pairs:
                ck = k.strip()
                row[ck] = v.strip()
                if ck not in headers_seen:
                    headers_seen.append(ck)
            if row:
                records.append(row)
        if records:
            return headers_seen, records

    # 形态 2：分隔符表格（优先 Tab，其次竖线、英文逗号、中文逗号、空白）
    first = non_empty[0]
    sep: str | None = None
    for candidate in ("\t", "|", ",", "，"):
        if candidate in first:
            sep = candidate
            break
    if sep is None and len(re.split(r"\s+", first)) >= 2:
        sep = "whitespace"

    if sep is None:
        raise ValueError("未能识别粘贴文本的列分隔符，请使用制表符、逗号、竖线或“字段: 值”格式")

    def _clean_cells(line: str) -> list[str]:
        cells = _split_text_row(line, sep)
        if sep == "|":
            while cells and cells[0] == "":
                cells.pop(0)
            while cells and cells[-1] == "":
                cells.pop()
        return cells

    first_cells = _clean_cells(first)
    # 判断首行是否为表头（至少 2 个单元格能映射到已知列名）
    mapped_hits = sum(1 for cell in first_cells if _normalize_header_key(cell) in _IMPORT_COLUMNS)
    if mapped_hits >= 2:
        headers = first_cells
        data_lines = non_empty[1:]
    else:
        raise ValueError("粘贴的花名册缺少可识别的表头行（例如：用户名,姓名,邮箱,部门,密码）")

    records = []
    for line in data_lines:
        cells = _clean_cells(line)
        if not any(cells):
            continue
        row = {}
        for idx, col in enumerate(headers):
            row[col] = cells[idx] if idx < len(cells) else ""
        records.append(row)
    return headers, records


def _mask_preview_row(row: dict[str, Any]) -> dict[str, Any]:
    return {k: ("******" if k.lower() in {"password", "pwd", "密码", "初始密码"} and v else v) for k, v in row.items()}


def _write_upload_files(
    file_id: str,
    raw_bytes: bytes,
    ext: str,
    meta: dict[str, Any],
) -> None:
    uploads = _uploads_dir()
    (uploads / f"{file_id}{ext}").write_bytes(raw_bytes)
    (uploads / f"{file_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


async def save_uploaded_attachment(
    *,
    user_id: int,
    filename: str,
    content_bytes: bytes,
    mime_type: str = "",
) -> dict[str, Any]:
    """校验并持久化上传的 .csv / .xlsx 附件，返回元数据与脱敏预览。"""
    safe_name = Path(filename).name.strip()
    ext = Path(safe_name).suffix.lower()
    if ext not in _ALLOWED_UPLOAD_EXTS:
        raise HTTPException(status_code=400, detail="仅支持上传 .csv 或 .xlsx 文件")
    if not content_bytes:
        raise HTTPException(status_code=400, detail="上传文件不能为空")
    if len(content_bytes) > _MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="文件体积超出 10MB 上限")

    try:
        headers, records = await asyncio.to_thread(
            _parse_xlsx_bytes if ext == ".xlsx" else _parse_csv_bytes,
            content_bytes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"解析上传文件失败: {exc}") from exc

    file_id = uuid.uuid4().hex
    resolved_mime = mime_type or (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if ext == ".xlsx" else "text/csv"
    )
    meta = {
        "file_id": file_id,
        "owner_user_id": int(user_id),
        "filename": safe_name,
        "size": len(content_bytes),
        "mime_type": resolved_mime,
        "ext": ext,
        "kind": "upload",
        "row_count": len(records),
        "columns": headers,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await asyncio.to_thread(_write_upload_files, file_id, content_bytes, ext, meta)

    return {
        "file_id": file_id,
        "filename": safe_name,
        "size": len(content_bytes),
        "mime_type": resolved_mime,
        "ext": ext,
        "row_count": len(records),
        "columns": headers,
        "preview_rows": [_mask_preview_row(r) for r in records[:5]],
    }


def _read_upload_meta_and_bytes(file_id: str, owner_user_id: int) -> tuple[dict[str, Any], bytes]:
    uploads = _uploads_dir()
    meta_path = uploads / f"{file_id}.meta.json"
    if not meta_path.is_file():
        raise HTTPException(status_code=404, detail=f"附件 '{file_id}' 不存在或已过期")
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    if int(meta["owner_user_id"]) != int(owner_user_id):
        raise HTTPException(status_code=403, detail="无权访问其他用户上传的附件")
    data_path = uploads / f"{file_id}{meta['ext']}"
    if not data_path.is_file():
        raise HTTPException(status_code=404, detail="附件数据文件已失效")
    return meta, data_path.read_bytes()


async def load_user_attachment_meta(file_id: str, user_id: int) -> dict[str, Any]:
    """校验附件归属并返回脱敏元数据（供 chat/stream 持久化附件记录）。"""
    valid_id = _validate_file_id(file_id)

    def _read_meta() -> dict[str, Any]:
        meta_path = _uploads_dir() / f"{valid_id}.meta.json"
        if not meta_path.is_file():
            raise HTTPException(status_code=404, detail=f"附件 '{valid_id}' 不存在或已过期")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if int(meta["owner_user_id"]) != int(user_id):
            raise HTTPException(status_code=403, detail="无权访问其他用户上传的附件")
        return {
            "file_id": meta["file_id"],
            "filename": meta["filename"],
            "size": meta["size"],
            "mime_type": meta["mime_type"],
        }

    return await asyncio.to_thread(_read_meta)


def _sign_export_token(export_id: str, expires_ts: int, user_id: int) -> str:
    payload = f"{export_id}.{expires_ts}.{user_id}".encode("utf-8")
    sig = hmac.new(settings.SECRET_KEY.encode("utf-8"), payload, hashlib.sha256).hexdigest()[:32]
    return f"{export_id}.{expires_ts}.{sig}"


def _write_export_files(export_id: str, content_bytes: bytes, meta: dict[str, Any]) -> None:
    exports = _exports_dir()
    (exports / f"{export_id}.bin").write_bytes(content_bytes)
    (exports / f"{export_id}.meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


async def register_export_file(
    *,
    user_id: int,
    filename: str,
    content_bytes: bytes,
    media_type: str = "text/csv; charset=utf-8",
) -> dict[str, Any]:
    """保存导出文件并签发绑定当前用户的限时下载 token。"""
    export_id = uuid.uuid4().hex
    safe_name = Path(filename).name.strip() or "export.csv"
    expires_ts = int(time.time()) + _EXPORT_TTL_SECONDS
    token = _sign_export_token(export_id, expires_ts, user_id)
    meta = {
        "export_id": export_id,
        "owner_user_id": int(user_id),
        "filename": safe_name,
        "media_type": media_type,
        "size": len(content_bytes),
        "expires_ts": expires_ts,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await asyncio.to_thread(_write_export_files, export_id, content_bytes, meta)
    return {
        "token": token,
        "download_url": f"/api/v1/agent/exports/{token}",
        "filename": safe_name,
        "size": len(content_bytes),
        "media_type": media_type,
        "expires_at": datetime.fromtimestamp(expires_ts, tz=timezone.utc).isoformat(),
    }


async def verify_and_resolve_export(token: str, user_id: int) -> tuple[Path, dict[str, Any]]:
    """校验导出下载 token 的签名、有效期与用户归属，返回真实文件路径与元信息。"""
    parts = token.strip().split(".")
    if len(parts) != 3:
        raise HTTPException(status_code=400, detail="非法的下载凭证格式")
    export_id, expires_str, provided_sig = parts
    if not _FILE_ID_RE.match(export_id) or not expires_str.isdigit():
        raise HTTPException(status_code=400, detail="非法的下载凭证")
    expires_ts = int(expires_str)
    if int(time.time()) > expires_ts:
        raise HTTPException(status_code=410, detail="下载链接已过期，请重新导出")

    def _load() -> tuple[Path, dict[str, Any]]:
        exports = _exports_dir()
        meta_path = exports / f"{export_id}.meta.json"
        if not meta_path.is_file():
            raise HTTPException(status_code=404, detail="导出文件不存在或已被清理")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        owner_id = int(meta["owner_user_id"])
        if owner_id != int(user_id):
            raise HTTPException(status_code=403, detail="无权下载其他用户的导出文件")
        expected_token = _sign_export_token(export_id, expires_ts, owner_id)
        expected_sig = expected_token.split(".")[2]
        if not hmac.compare_digest(provided_sig, expected_sig):
            raise HTTPException(status_code=403, detail="下载凭证签名校验失败")
        data_path = exports / f"{export_id}.bin"
        if not data_path.is_file():
            raise HTTPException(status_code=404, detail="导出数据文件缺失")
        return data_path, meta

    return await asyncio.to_thread(_load)


# ==================== 花名册归一化与校验预览 ====================


def _validate_normalized_row(
    row: dict[str, str],
    *,
    existing_usernames: set[str],
    existing_emails: set[str],
    dept_names: set[str],
    post_codes: set[str],
    role_names: set[str],
) -> None:
    """复用 import_export.py 字段规则做快速无哈希预检。"""
    username = (row.get("username") or "").strip()
    if not username:
        raise ValueError("username 不能为空")
    if len(username) > 20:
        raise ValueError("username 长度不能超过 20 个字符")
    if username in existing_usernames:
        raise ValueError(f"username '{username}' 已存在")

    email = (row.get("email") or "").strip()
    if not email:
        raise ValueError("email 不能为空")
    try:
        normalized_email = str(_EMAIL_ADAPTER.validate_python(email))
    except ValidationError as exc:
        raise ValueError(f"email '{email}' 格式无效") from exc
    if normalized_email in existing_emails:
        raise ValueError(f"email '{normalized_email}' 已存在")

    password = (row.get("password") or "").strip()
    if len(password) < 6 or len(password) > 128:
        raise ValueError("password 长度需在 6 到 128 个字符之间")

    alias = (row.get("alias") or "").strip()
    if len(alias) > 30:
        raise ValueError("alias 长度不能超过 30 个字符")
    nickname = (row.get("nickname") or "").strip()
    if len(nickname) > 50:
        raise ValueError("nickname 长度不能超过 50 个字符")
    phone = (row.get("phone") or "").strip()
    if len(phone) > 20:
        raise ValueError("phone 长度不能超过 20 个字符")

    sex_raw = (row.get("sex") or "").strip()
    if sex_raw not in _SEX_INPUT_MAP:
        raise ValueError(f"sex '{sex_raw}' 无效（仅支持 0/1/2 或 未知/男/女）")

    dept_name = (row.get("dept_name") or "").strip()
    if dept_name and dept_name not in dept_names:
        raise ValueError(f"部门 '{dept_name}' 不存在")

    for code in _split_multi_values(row.get("post_codes") or ""):
        if code not in post_codes:
            raise ValueError(f"岗位编码 '{code}' 不存在")

    for rname in _split_multi_values(row.get("role_names") or ""):
        if rname not in role_names:
            raise ValueError(f"角色 '{rname}' 不存在")


async def normalize_and_preview_users_import_data(
    session: AsyncSession,
    *,
    user_id: int,
    file_id: str | None = None,
    raw_text: str | None = None,
) -> dict[str, Any]:
    """将 .csv / .xlsx 附件或粘贴花名册文本归一化为标准 UTF-8 CSV 并生成校验预览。"""
    source_name = "pasted_roster.txt"
    if file_id:
        valid_id = _validate_file_id(file_id)
        meta, raw_bytes = await asyncio.to_thread(_read_upload_meta_and_bytes, valid_id, user_id)
        source_name = meta["filename"]
        ext = meta["ext"]
        headers, raw_records = await asyncio.to_thread(
            _parse_xlsx_bytes if ext == ".xlsx" else _parse_csv_bytes,
            raw_bytes,
        )
    elif raw_text and raw_text.strip():
        headers, raw_records = await asyncio.to_thread(_parse_raw_roster_text, raw_text)
    else:
        raise ValueError("请提供已上传的 file_id 或粘贴的花名册 raw_text")

    if not raw_records:
        raise ValueError("未解析到任何待导入的用户数据行")

    mapped_headers: dict[str, str] = {}
    for orig_h in headers:
        target = _normalize_header_key(orig_h)
        if target in _IMPORT_COLUMNS:
            mapped_headers[orig_h] = target

    # 归一化每条记录至标准列
    normalized_rows: list[dict[str, str]] = []
    for raw_row in raw_records:
        std_row = {col: "" for col in _IMPORT_COLUMNS}
        for orig_k, val in raw_row.items():
            target = mapped_headers.get(orig_k) or _normalize_header_key(orig_k)
            if target in std_row:
                std_row[target] = (val or "").strip()
        if any(std_row.values()):
            normalized_rows.append(std_row)

    missing_required = sorted({"username", "email", "password"} - set(mapped_headers.values()))

    # 读取实时字典集用于冲突预检
    dept_names = set((await session.scalars(select(Dept.name).where(Dept.deleted_at.is_(None)))).all())
    post_codes = set((await session.scalars(select(Post.code).where(Post.deleted_at.is_(None)))).all())
    role_names = set((await session.scalars(select(Role.name).where(Role.deleted_at.is_(None)))).all())
    existing_usernames = set((await session.scalars(select(User.username).where(User.deleted_at.is_(None)))).all())
    existing_emails = set((await session.scalars(select(User.email).where(User.deleted_at.is_(None)))).all())

    seen_batch_usernames = set(existing_usernames)
    seen_batch_emails = set(existing_emails)
    valid_count = 0
    invalid_count = 0
    errors: list[dict[str, Any]] = []
    preview_rows: list[dict[str, Any]] = []

    for row_num, std_row in enumerate(normalized_rows, start=2):
        row_error = ""
        try:
            _validate_normalized_row(
                std_row,
                existing_usernames=seen_batch_usernames,
                existing_emails=seen_batch_emails,
                dept_names=dept_names,
                post_codes=post_codes,
                role_names=role_names,
            )
            seen_batch_usernames.add(std_row["username"])
            seen_batch_emails.add(std_row["email"])
            valid_count += 1
        except ValueError as exc:
            invalid_count += 1
            row_error = str(exc)
            errors.append({"row": row_num, "username": std_row.get("username", ""), "message": row_error})

        if len(preview_rows) < _MAX_PREVIEW_ROWS:
            preview_item = _mask_preview_row(std_row)
            preview_item["_row"] = row_num
            preview_item["_valid"] = row_error == ""
            preview_item["_error"] = row_error
            preview_rows.append(preview_item)

    # 生成标准 UTF-8 CSV 并落盘（绑定当前用户）
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(_IMPORT_COLUMNS))
    writer.writeheader()
    for std_row in normalized_rows:
        writer.writerow(std_row)
    csv_bytes = buf.getvalue().encode("utf-8-sig")

    normalized_file_id = uuid.uuid4().hex
    summary_meta = {
        "file_id": normalized_file_id,
        "owner_user_id": int(user_id),
        "filename": f"normalized_{Path(source_name).stem}.csv",
        "size": len(csv_bytes),
        "mime_type": "text/csv",
        "ext": ".csv",
        "kind": "normalized_import",
        "row_count": len(normalized_rows),
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "errors": errors[:50],
        "mapped_headers": mapped_headers,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    await asyncio.to_thread(_write_upload_files, normalized_file_id, csv_bytes, ".csv", summary_meta)

    return {
        "normalized_file_id": normalized_file_id,
        "source_filename": source_name,
        "mapped_headers": mapped_headers,
        "missing_required_columns": missing_required,
        "total": len(normalized_rows),
        "valid_count": valid_count,
        "invalid_count": invalid_count,
        "preview_rows": preview_rows,
        "errors": errors[:30],
    }


async def load_normalized_import_csv(file_id: str, user_id: int) -> tuple[dict[str, Any], bytes]:
    """读取归属当前用户的归一化标准 UTF-8 CSV 字节与校验摘要，供确认导入环回上传。"""
    valid_id = _validate_file_id(file_id)
    meta, raw_bytes = await asyncio.to_thread(_read_upload_meta_and_bytes, valid_id, user_id)
    if meta["ext"] != ".csv":
        raise HTTPException(status_code=400, detail="待导入文件不是标准 CSV 格式")
    return meta, raw_bytes


# ==================== L1 核心工具参数契约 ====================


class ListDeptsArgs(BaseModel):
    name: Optional[str] = Field(None, description="按部门名称模糊搜索")


class ListPostsArgs(BaseModel):
    pass


class ListRolesArgs(BaseModel):
    page: int = Field(1, ge=1, description="页码")
    page_size: int = Field(50, ge=1, le=100, description="每页数量")
    role_name: str = Field("", description="角色名称关键字")
    code: str = Field("", description="角色编码关键字")


class SearchUsersArgs(BaseModel):
    page: int = Field(1, ge=1, description="页码")
    page_size: int = Field(20, ge=1, le=100, description="每页数量")
    username: str = Field("", description="用户名关键字")
    email: str = Field("", description="邮箱关键字")
    phone: str = Field("", description="手机号关键字")
    status: Optional[int] = Field(None, description="状态(0正常 1停用)")
    dept_id: Optional[int] = Field(None, description="部门 ID")


class GetUserDetailArgs(BaseModel):
    user_id: int = Field(..., description="目标用户 ID")


class CreateUserArgs(BaseModel):
    username: str = Field(..., min_length=1, max_length=20, description="登录用户名")
    email: EmailStr = Field(..., description="电子邮箱")
    password: str = Field(..., min_length=6, max_length=128, description="初始密码（至少6位）")
    alias: Optional[str] = Field(None, max_length=30, description="真实姓名")
    nickname: Optional[str] = Field(None, max_length=50, description="昵称")
    phone: Optional[str] = Field(None, max_length=20, description="手机号")
    sex: int = Field(0, description="性别(0未知 1男 2女)")
    status: int = Field(0, description="状态(0正常 1停用)")
    dept_id: Optional[int] = Field(None, description="所属部门 ID")
    role_ids: list[int] = Field(default_factory=list, description="角色 ID 列表")
    post_ids: list[int] = Field(default_factory=list, description="岗位 ID 列表")
    remark: Optional[str] = Field(None, max_length=500, description="备注")


class UpdateUserArgs(BaseModel):
    id: int = Field(..., description="待更新用户 ID")
    email: Optional[EmailStr] = Field(None, description="电子邮箱")
    alias: Optional[str] = Field(None, max_length=30, description="真实姓名")
    nickname: Optional[str] = Field(None, max_length=50, description="昵称")
    phone: Optional[str] = Field(None, max_length=20, description="手机号")
    sex: Optional[int] = Field(None, description="性别(0未知 1男 2女)")
    status: Optional[int] = Field(None, description="状态(0正常 1停用)")
    dept_id: Optional[int] = Field(None, description="部门 ID")
    role_ids: Optional[list[int]] = Field(None, description="角色 ID 列表")
    post_ids: Optional[list[int]] = Field(None, description="岗位 ID 列表")
    remark: Optional[str] = Field(None, max_length=500, description="备注")


class BatchUpdateUserStatusArgs(BaseModel):
    user_ids: list[int] = Field(..., min_length=1, description="目标用户 ID 列表")
    status: int = Field(..., description="目标状态(0正常 1停用)")


class DeleteUserArgs(BaseModel):
    user_id: int = Field(..., description="待删除用户 ID")


class BatchDeleteUsersArgs(BaseModel):
    user_ids: list[int] = Field(..., min_length=1, description="待删除用户 ID 列表")


class ResetUserPasswordArgs(BaseModel):
    user_id: int = Field(..., description="目标用户 ID")
    new_password: Optional[str] = Field(None, description="指定新密码；留空则由后端自动生成12位随机强密码")


class CreateRoleArgs(BaseModel):
    name: str = Field(..., min_length=1, max_length=20, description="角色名称")
    code: Optional[str] = Field(None, max_length=64, description="角色编码")
    desc: str = Field("", max_length=500, description="角色描述")
    sort: int = Field(0, description="排序")
    status: int = Field(0, description="状态(0正常 1停用)")
    data_scope: int = Field(1, description="数据权限范围(1全部 2自定义 3本部门 4本部门及以下 5仅本人)")
    data_scope_dept_ids: Optional[list[int]] = Field(None, description="自定义数据权限部门 ID 列表")
    remark: Optional[str] = Field(None, max_length=500, description="备注")


class UpdateRoleArgs(BaseModel):
    id: int = Field(..., description="角色 ID")
    name: Optional[str] = Field(None, max_length=20, description="角色名称")
    code: Optional[str] = Field(None, max_length=64, description="角色编码")
    desc: Optional[str] = Field(None, max_length=500, description="角色描述")
    sort: Optional[int] = Field(None, description="排序")
    status: Optional[int] = Field(None, description="状态(0正常 1停用)")
    data_scope: Optional[int] = Field(None, description="数据权限范围")
    data_scope_dept_ids: Optional[list[int]] = Field(None, description="自定义数据权限部门 ID 列表")
    remark: Optional[str] = Field(None, max_length=500, description="备注")


class DeleteRoleArgs(BaseModel):
    role_id: int = Field(..., description="待删除角色 ID")


class UpdateRolePermissionsArgs(BaseModel):
    id: int = Field(..., description="角色 ID")
    menu_ids: list[int] = Field(default_factory=list, description="绑定的菜单/按钮 ID 列表")
    api_infos: list[dict[str, str]] = Field(default_factory=list, description="绑定的接口权限列表 [{method, path}]")


class NormalizeUsersImportArgs(BaseModel):
    file_id: Optional[str] = Field(None, description="用户上传的 .csv / .xlsx 附件 file_id")
    raw_text: Optional[str] = Field(None, description="用户在聊天框直接粘贴的花名册文本")


class ConfirmUsersImportArgs(BaseModel):
    normalized_file_id: str = Field(..., description="normalize_and_preview_users_import 返回的 normalized_file_id")


class ExportUsersCsvArgs(BaseModel):
    username: str = Field("", description="按用户名筛选")
    email: str = Field("", description="按邮箱筛选")
    phone: str = Field("", description="按手机号筛选")
    status: Optional[int] = Field(None, description="状态(0正常 1停用)")
    dept_id: Optional[int] = Field(None, description="部门 ID")


class DiscoverAdminApisArgs(BaseModel):
    keyword: str = Field("", description="按路径或中文摘要关键词筛选")
    domain: str = Field("", description="按路由模块前缀筛选，如 dict/config/job/notice/online/operatelog")


class CallAdminApiArgs(BaseModel):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = Field(..., description="HTTP 方法")
    path: str = Field(..., description="后端完整路径，如 /api/v1/config/list")
    query_params: Optional[dict[str, Any]] = Field(None, description="Query 查询参数")
    json_body: Optional[dict[str, Any]] = Field(None, description="JSON 请求体")


@dataclass(frozen=True, slots=True)
class ToolSpec:
    """AI 工具元数据定义。"""

    name: str
    description: str
    args_model: type[BaseModel]
    http_method: str
    http_path: str
    default_risk: ActionRisk
    domains: tuple[str, ...] = ()
    always_available: bool = False
    is_local_handler: bool = False

    def to_openai_tool(self) -> dict[str, Any]:
        return build_openai_tool_definition(
            self.name,
            self.description,
            self.args_model.model_json_schema(),
        )


L1_AND_L2_TOOLS: tuple[ToolSpec, ...] = (
    ToolSpec(
        name="list_depts",
        description="查询组织部门树列表，用于将用户提到的部门名称准确解析为 dept_id。",
        args_model=ListDeptsArgs,
        http_method="GET",
        http_path="/api/v1/dept/list",
        default_risk=ActionRisk.READ,
        domains=("dept",),
    ),
    ToolSpec(
        name="list_posts",
        description="查询所有启用岗位列表，用于将岗位名称解析为 post_id 或岗位编码。",
        args_model=ListPostsArgs,
        http_method="GET",
        http_path="/api/v1/post/all",
        default_risk=ActionRisk.READ,
        domains=("post",),
    ),
    ToolSpec(
        name="list_roles",
        description="查询系统角色列表，用于将角色名称解析为 role_id。",
        args_model=ListRolesArgs,
        http_method="GET",
        http_path="/api/v1/role/list",
        default_risk=ActionRisk.READ,
        domains=("role",),
    ),
    ToolSpec(
        name="search_users",
        description="按用户名、邮箱、手机号、状态或部门分页查询用户列表（受数据权限与脱敏控制）。",
        args_model=SearchUsersArgs,
        http_method="GET",
        http_path="/api/v1/user/list",
        default_risk=ActionRisk.READ,
        domains=("user",),
    ),
    ToolSpec(
        name="get_user_detail",
        description="根据 user_id 查询单个用户详细信息（受数据权限与脱敏控制）。",
        args_model=GetUserDetailArgs,
        http_method="GET",
        http_path="/api/v1/user/get",
        default_risk=ActionRisk.READ,
        domains=("user",),
    ),
    ToolSpec(
        name="create_user",
        description="创建单个新用户。必填：username、email、password；建议先查 list_depts/list_roles 确认 ID。",
        args_model=CreateUserArgs,
        http_method="POST",
        http_path="/api/v1/user/create",
        default_risk=ActionRisk.WRITE,
        domains=("user",),
    ),
    ToolSpec(
        name="update_user",
        description="更新已有用户信息或调整部门/角色/岗位。",
        args_model=UpdateUserArgs,
        http_method="POST",
        http_path="/api/v1/user/update",
        default_risk=ActionRisk.WRITE,
        domains=("user",),
    ),
    ToolSpec(
        name="batch_update_user_status",
        description="批量启用(status=0)或停用(status=1)多个用户；停用属于高危操作。",
        args_model=BatchUpdateUserStatusArgs,
        http_method="POST",
        http_path="/api/v1/user/batch_status",
        default_risk=ActionRisk.DESTRUCTIVE,
        domains=("user",),
    ),
    ToolSpec(
        name="delete_user",
        description="软删除指定用户（高危操作，始终需要人工审批确认）。",
        args_model=DeleteUserArgs,
        http_method="DELETE",
        http_path="/api/v1/user/delete",
        default_risk=ActionRisk.DESTRUCTIVE,
        domains=("user",),
    ),
    ToolSpec(
        name="batch_delete_users",
        description="批量软删除多个用户（高危操作，始终需要人工审批确认）。",
        args_model=BatchDeleteUsersArgs,
        http_method="POST",
        http_path="/api/v1/user/batch_delete",
        default_risk=ActionRisk.DESTRUCTIVE,
        domains=("user",),
    ),
    ToolSpec(
        name="reset_user_password",
        description="重置用户密码（高危操作）；new_password 留空时后端自动生成随机密码并通过阅后即焚安全卡片交付。",
        args_model=ResetUserPasswordArgs,
        http_method="POST",
        http_path="/api/v1/user/reset_password",
        default_risk=ActionRisk.DESTRUCTIVE,
        domains=("user",),
    ),
    ToolSpec(
        name="create_role",
        description="新建业务角色。",
        args_model=CreateRoleArgs,
        http_method="POST",
        http_path="/api/v1/role/create",
        default_risk=ActionRisk.WRITE,
        domains=("role",),
    ),
    ToolSpec(
        name="update_role",
        description="编辑角色基本信息或数据权限范围。",
        args_model=UpdateRoleArgs,
        http_method="POST",
        http_path="/api/v1/role/update",
        default_risk=ActionRisk.WRITE,
        domains=("role",),
    ),
    ToolSpec(
        name="delete_role",
        description="软删除非内置角色（高危操作）。",
        args_model=DeleteRoleArgs,
        http_method="DELETE",
        http_path="/api/v1/role/delete",
        default_risk=ActionRisk.DESTRUCTIVE,
        domains=("role",),
    ),
    ToolSpec(
        name="update_role_permissions",
        description="变更角色的菜单与接口权限绑定（高危操作）。",
        args_model=UpdateRolePermissionsArgs,
        http_method="POST",
        http_path="/api/v1/role/authorized",
        default_risk=ActionRisk.DESTRUCTIVE,
        domains=("role",),
    ),
    ToolSpec(
        name="normalize_and_preview_users_import",
        description=(
            "将上传的 .csv / .xlsx 附件（传 file_id）或聊天框直接粘贴的花名册文本（传 raw_text）"
            "自动识别中文/乱序表头并归一化为标准 UTF-8 CSV，执行预校验并返回预览摘要与 normalized_file_id。"
        ),
        args_model=NormalizeUsersImportArgs,
        http_method="POST",
        http_path="/api/v1/user/import",
        default_risk=ActionRisk.READ,
        domains=("user",),
        is_local_handler=True,
    ),
    ToolSpec(
        name="confirm_users_import_csv",
        description="提交已预校验通过的 normalized_file_id，发起批量导入用户的只读审批确认单。",
        args_model=ConfirmUsersImportArgs,
        http_method="POST",
        http_path="/api/v1/user/import",
        default_risk=ActionRisk.WRITE,
        domains=("user",),
    ),
    ToolSpec(
        name="export_users_csv",
        description="按条件导出用户列表 CSV 文件，并返回带一次性下载链接的导出卡片（切勿在文本中倾倒全表）。",
        args_model=ExportUsersCsvArgs,
        http_method="GET",
        http_path="/api/v1/user/export",
        default_risk=ActionRisk.READ,
        domains=("user",),
    ),
    ToolSpec(
        name="discover_admin_apis",
        description=(
            "当上述核心工具不覆盖目标后台模块（如字典、参数配置、站点配置、公告、定时任务、备份、在线用户、四维日志）时，"
            "按关键词或模块前缀动态发现当前账号有权调用的后台 API 与参数 Schema。"
        ),
        args_model=DiscoverAdminApisArgs,
        http_method="GET",
        http_path="/openapi.json",
        default_risk=ActionRisk.READ,
        always_available=True,
        is_local_handler=True,
    ),
    ToolSpec(
        name="call_admin_api",
        description="调用 discover_admin_apis 发现的后台 API；读接口直接返回，写/删接口自动触发审批确认流程。",
        args_model=CallAdminApiArgs,
        http_method="GET",
        http_path="/api/v1/*",
        default_risk=ActionRisk.WRITE,
        always_available=True,
        is_local_handler=True,
    ),
)

TOOL_SPEC_MAP: dict[str, ToolSpec] = {spec.name: spec for spec in L1_AND_L2_TOOLS}


def get_available_tools(
    scope: AuthorizedToolScope,
    execution_mode: AgentExecutionMode,
) -> list[ToolSpec]:
    """按用户有效 RBAC 权限交集、黑名单与执行模式裁剪暴露给 LLM 的工具清单。"""
    visible: list[ToolSpec] = []
    for spec in L1_AND_L2_TOOLS:
        if execution_mode == AgentExecutionMode.SAFE_READONLY and spec.default_risk != ActionRisk.READ:
            continue
        if spec.always_available:
            visible.append(spec)
            continue
        if scope.can_call(spec.http_method, spec.http_path):
            visible.append(spec)
    return visible


def resolve_tool_risk(spec: ToolSpec, args: dict[str, Any]) -> tuple[ActionRisk, str, str]:
    """解析单次工具调用的真实风险等级、HTTP 方法与路径。"""
    if spec.name == "call_admin_api":
        method = str(args["method"]).upper()
        path = str(args["path"]).strip()
        return classify_action_risk(method, path), method, path

    if spec.name == "batch_update_user_status":
        status_val = int(args["status"])
        risk = ActionRisk.DESTRUCTIVE if status_val != CommonStatus.NORMAL.value else ActionRisk.WRITE
        return risk, spec.http_method, spec.http_path

    return spec.default_risk, spec.http_method, spec.http_path


def infer_domains_from_path(path: str) -> list[str]:
    """根据目标 API 路径推断受影响的业务域，用于推送 domain_mutated 刷新表格。"""
    norm = path.lower()
    mapping = (
        ("/api/v1/user/", "user"),
        ("/api/v1/role/", "role"),
        ("/api/v1/dept/", "dept"),
        ("/api/v1/post/", "post"),
        ("/api/v1/menu/", "menu"),
        ("/api/v1/dict/", "dict"),
        ("/api/v1/config/", "config"),
        ("/api/v1/notice/", "notice"),
        ("/api/v1/job/", "job"),
        ("/api/v1/ai-model/", "ai_model"),
    )
    return [domain for prefix, domain in mapping if norm.startswith(prefix)]


def discover_admin_apis(
    fastapi_app: FastAPI,
    scope: AuthorizedToolScope,
    *,
    keyword: str = "",
    domain: str = "",
    limit: int = 25,
) -> list[dict[str, Any]]:
    """从 FastAPI OpenAPI 动态裁剪出当前用户有权调用且不在黑名单内的后台 API 摘要。"""
    schema = fastapi_app.openapi()
    paths = schema.get("paths") or {}
    kw_lower = keyword.strip().lower()
    domain_lower = domain.strip().lower().strip("/")

    results: list[dict[str, Any]] = []
    for path, path_item in sorted(paths.items()):
        if not path.startswith("/api/v1/") or path.startswith("/api/v1/agent/"):
            continue
        if domain_lower and not path.lower().startswith(f"/api/v1/{domain_lower}"):
            continue
        if not isinstance(path_item, dict):
            continue

        for method_raw, op in path_item.items():
            method = method_raw.upper()
            if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
                continue
            if is_endpoint_denied(method, path):
                continue
            if not scope.can_call(method, path):
                continue
            if not isinstance(op, dict):
                continue

            summary = str(op.get("summary") or op.get("description") or "")
            haystack = f"{method} {path} {summary}".lower()
            if kw_lower and kw_lower not in haystack:
                continue

            params_brief: list[dict[str, Any]] = []
            for p in op.get("parameters") or []:
                if isinstance(p, dict) and p.get("in") == "query":
                    params_brief.append(
                        {
                            "name": p.get("name"),
                            "required": bool(p.get("required", False)),
                            "description": str(p.get("description") or ""),
                        }
                    )

            body_schema: dict[str, Any] | None = None
            req_body = op.get("requestBody")
            if isinstance(req_body, dict):
                json_content = (req_body.get("content") or {}).get("application/json")
                if isinstance(json_content, dict) and isinstance(json_content.get("schema"), dict):
                    raw_body_schema = dict(json_content["schema"])
                    if "components" in schema and "schemas" in schema["components"]:
                        raw_body_schema.setdefault("definitions", schema["components"]["schemas"])
                    body_schema = normalize_tool_schema(raw_body_schema)

            results.append(
                {
                    "method": method,
                    "path": path,
                    "summary": summary,
                    "risk_level": classify_action_risk(method, path).value,
                    "query_params": params_brief,
                    "json_body_schema": body_schema,
                }
            )
            if len(results) >= limit:
                return results
    return results


def build_suggestions(scope: AuthorizedToolScope, route_path: str = "") -> list[AgentSuggestionItem]:
    """根据当前用户有效 RBAC 权限与所在页面路径，动态生成 3~4 条冷启动快捷指令胶囊。"""
    route = route_path.lower()
    items: list[AgentSuggestionItem] = []

    if "/user" in route and scope.can_call("GET", "/api/v1/user/list"):
        items.append(
            AgentSuggestionItem(
                label="查看异常/停用用户",
                prompt="帮我查询当前所有处于停用状态的用户列表",
                icon="carbon:user-multiple",
            )
        )
        if scope.can_call("POST", "/api/v1/user/import"):
            items.append(
                AgentSuggestionItem(
                    label="批量导入新员工",
                    prompt="我要批量导入用户，请告诉我支持的表格格式或直接让我上传 Excel/CSV 文件",
                    icon="carbon:upload",
                )
            )
        if scope.can_call("GET", "/api/v1/user/export"):
            items.append(
                AgentSuggestionItem(
                    label="导出用户花名册",
                    prompt="帮我导出全部正常状态的用户列表 CSV 文件",
                    icon="carbon:download",
                )
            )
    elif "/role" in route and scope.can_call("GET", "/api/v1/role/list"):
        items.append(
            AgentSuggestionItem(
                label="查看全部角色清单",
                prompt="帮我列出当前系统所有角色及其数据权限范围",
                icon="carbon:user-role",
            )
        )
        if scope.can_call("POST", "/api/v1/role/create"):
            items.append(
                AgentSuggestionItem(
                    label="新建业务角色",
                    prompt="我想新建一个角色，请一次性列出需要我提供的字段",
                    icon="carbon:add-alt",
                )
            )

    # 通用兜底胶囊（严格按权限过滤）
    candidates: list[AgentSuggestionItem] = []
    if scope.can_call("GET", "/api/v1/dept/list"):
        candidates.append(
            AgentSuggestionItem(
                label="梳理组织架构",
                prompt="帮我查询当前部门树结构，列出各部门层级关系",
                icon="carbon:flow",
            )
        )
    if scope.can_call("GET", "/api/v1/user/list"):
        candidates.append(
            AgentSuggestionItem(
                label="检索用户信息",
                prompt="帮我查询最近活跃的用户列表",
                icon="carbon:search",
            )
        )
    if scope.can_call("GET", "/api/v1/online/list"):
        candidates.append(
            AgentSuggestionItem(
                label="查看在线会话",
                prompt="帮我查询当前在线登录的用户会话情况",
                icon="carbon:activity",
            )
        )
    if scope.can_call("GET", "/api/v1/operatelog/list"):
        candidates.append(
            AgentSuggestionItem(
                label="排查近期操作日志",
                prompt="帮我查看最近 10 条业务操作日志摘要",
                icon="carbon:document-tasks",
            )
        )
    candidates.append(
        AgentSuggestionItem(
            label="你能帮我做什么",
            prompt="根据我当前的账号权限，简要列出你能协助我完成的后台操作",
            icon="carbon:idea",
        )
    )

    seen_labels = {item.label for item in items}
    for cand in candidates:
        if len(items) >= 4:
            break
        if cand.label not in seen_labels:
            items.append(cand)
            seen_labels.add(cand.label)
    return items[:4]
