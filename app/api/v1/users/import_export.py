import csv
import io
import json
import re
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, File, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, EmailStr, Field, TypeAdapter, ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.ctx import CTX_USER_ID
from app.core.data_scope import build_data_scope_filter, invalidate_permission_cache
from app.core.database import get_session
from app.core.dependency import DependAuth
from app.core.operate_log import record_operate_log
from app.models.admin import Dept, Role, User
from app.models.enums import CommonStatus, OperateType, UserSex
from app.models.post import Post
from app.schemas.base import Success
from app.settings.config import settings
from app.utils.password import get_password_hash

admin_router = APIRouter()
preferences_router = APIRouter()
router = APIRouter()

_EMAIL_ADAPTER = TypeAdapter(EmailStr)
_IMPORT_COLUMNS = (
    "username",
    "alias",
    "nickname",
    "email",
    "phone",
    "sex",
    "dept_name",
    "post_codes",
    "role_names",
    "password",
)
_REQUIRED_IMPORT_COLUMNS = frozenset({"username", "email", "password"})
_SEX_LABELS = {
    UserSex.UNKNOWN.value: "未知",
    UserSex.MALE.value: "男",
    UserSex.FEMALE.value: "女",
}
_SEX_INPUT_MAP = {
    "": UserSex.UNKNOWN.value,
    "0": UserSex.UNKNOWN.value,
    "未知": UserSex.UNKNOWN.value,
    "1": UserSex.MALE.value,
    "男": UserSex.MALE.value,
    "2": UserSex.FEMALE.value,
    "女": UserSex.FEMALE.value,
}
_MAX_PREFERENCES_BYTES = 65536


class UserBatchStatusIn(BaseModel):
    """批量启停用户入参模型。"""

    user_ids: list[int] = Field(..., min_length=1, description="用户ID列表")
    status: CommonStatus = Field(..., description="目标状态(0正常 1停用)")


class UserBatchDeleteIn(BaseModel):
    """批量删除用户入参模型。"""

    user_ids: list[int] = Field(..., min_length=1, description="用户ID列表")


async def _count_active_superusers(session: AsyncSession) -> int:
    count = await session.scalar(
        select(func.count())
        .select_from(User)
        .where(
            User.is_superuser.is_(True),
            User.status == CommonStatus.NORMAL.value,
            User.deleted_at.is_(None),
        )
    )
    return int(count or 0)


async def _load_target_users_for_batch(
    session: AsyncSession,
    user_ids: list[int],
    *,
    action_label: str,
) -> list[User]:
    unique_ids = list(dict.fromkeys(user_ids))
    current_user_id = CTX_USER_ID.get()
    if current_user_id in unique_ids:
        raise HTTPException(status_code=400, detail=f"批量{action_label}不能包含当前登录用户")

    users = list((await session.scalars(select(User).where(User.id.in_(unique_ids), User.deleted_at.is_(None)))).all())
    user_map = {user.id: user for user in users}
    missing_ids = [uid for uid in unique_ids if uid not in user_map]
    if missing_ids:
        raise HTTPException(status_code=400, detail=f"用户不存在: {missing_ids}")
    return [user_map[uid] for uid in unique_ids]


async def _ensure_remaining_active_superuser(
    session: AsyncSession,
    target_users: list[User],
    *,
    action_label: str,
) -> None:
    affected_active_superusers = sum(
        1 for user in target_users if user.is_superuser and user.status == CommonStatus.NORMAL.value
    )
    if affected_active_superusers == 0:
        return
    total_active_superusers = await _count_active_superusers(session)
    if total_active_superusers - affected_active_superusers < 1:
        raise HTTPException(status_code=400, detail=f"不能{action_label}最后一个处于启用状态的超级管理员")


def _split_multi_values(raw: str) -> list[str]:
    return [item.strip() for item in re.split(r"[,;|]", raw) if item.strip()]


def _parse_and_validate_import_row(
    raw_row: dict[str, str | None],
    *,
    existing_usernames: set[str],
    existing_emails: set[str],
    dept_map: dict[str, Dept],
    post_map: dict[str, Post],
    role_map: dict[str, Role],
) -> tuple[dict[str, Any], list[Post], list[Role]]:
    username = (raw_row.get("username") or "").strip()
    if not username:
        raise ValueError("username 不能为空")
    if len(username) > 20:
        raise ValueError("username 长度不能超过 20 个字符")
    if username in existing_usernames:
        raise ValueError(f"username '{username}' 已存在")

    email = (raw_row.get("email") or "").strip()
    if not email:
        raise ValueError("email 不能为空")
    try:
        normalized_email = str(_EMAIL_ADAPTER.validate_python(email))
    except ValidationError as exc:
        raise ValueError(f"email '{email}' 格式无效") from exc
    if normalized_email in existing_emails:
        raise ValueError(f"email '{normalized_email}' 已存在")

    password = (raw_row.get("password") or "").strip()
    if len(password) < 6 or len(password) > 128:
        raise ValueError("password 长度需在 6 到 128 个字符之间")

    alias = (raw_row.get("alias") or "").strip() or None
    if alias is not None and len(alias) > 30:
        raise ValueError("alias 长度不能超过 30 个字符")

    nickname = (raw_row.get("nickname") or "").strip() or None
    if nickname is not None and len(nickname) > 50:
        raise ValueError("nickname 长度不能超过 50 个字符")

    phone = (raw_row.get("phone") or "").strip() or None
    if phone is not None and len(phone) > 20:
        raise ValueError("phone 长度不能超过 20 个字符")

    sex_raw = (raw_row.get("sex") or "").strip()
    if sex_raw not in _SEX_INPUT_MAP:
        raise ValueError(f"sex '{sex_raw}' 无效（仅支持 0/1/2 或 未知/男/女）")
    sex_val = _SEX_INPUT_MAP[sex_raw]

    dept_name = (raw_row.get("dept_name") or "").strip()
    dept_id: Optional[int] = None
    if dept_name:
        dept_obj = dept_map.get(dept_name)
        if dept_obj is None:
            raise ValueError(f"部门 '{dept_name}' 不存在")
        dept_id = dept_obj.id

    post_objs: list[Post] = []
    seen_post_codes: set[str] = set()
    for code in _split_multi_values(raw_row.get("post_codes") or ""):
        post_obj = post_map.get(code)
        if post_obj is None:
            raise ValueError(f"岗位编码 '{code}' 不存在")
        if code not in seen_post_codes:
            seen_post_codes.add(code)
            post_objs.append(post_obj)

    role_objs: list[Role] = []
    seen_role_names: set[str] = set()
    for role_name in _split_multi_values(raw_row.get("role_names") or ""):
        role_obj = role_map.get(role_name)
        if role_obj is None:
            raise ValueError(f"角色 '{role_name}' 不存在")
        if role_name not in seen_role_names:
            seen_role_names.add(role_name)
            role_objs.append(role_obj)

    user_fields = {
        "username": username,
        "alias": alias,
        "nickname": nickname,
        "email": normalized_email,
        "phone": phone,
        "sex": sex_val,
        "dept_id": dept_id,
        "password": get_password_hash(password),
        "must_change_password": True,
        "password_updated_at": datetime.now(timezone.utc),
        "status": CommonStatus.NORMAL.value,
        "is_superuser": False,
    }
    return user_fields, post_objs, role_objs


@admin_router.post("/batch_status", summary="批量启停用户")
async def batch_update_user_status(
    body: UserBatchStatusIn,
    session: AsyncSession = Depends(get_session),
):
    target_users = await _load_target_users_for_batch(session, body.user_ids, action_label="启停")
    if body.status == CommonStatus.DISABLED:
        await _ensure_remaining_active_superuser(session, target_users, action_label="停用")

    current_user_id = CTX_USER_ID.get() or None
    for user in target_users:
        user.status = int(body.status)
        if body.status == CommonStatus.DISABLED:
            user.token_version = (user.token_version or 1) + 1
        if current_user_id is not None:
            user.updated_by = current_user_id

    await record_operate_log(
        session,
        type="user",
        sub_type=OperateType.UPDATE,
        action=f"批量更新 {len(target_users)} 名用户状态为 {int(body.status)}",
        extra={"user_ids": [u.id for u in target_users], "status": int(body.status)},
    )
    await session.commit()
    return Success(msg="Updated Successfully", data={"updated_count": len(target_users)})


@admin_router.post("/batch_delete", summary="批量软删除用户")
async def batch_delete_users(
    body: UserBatchDeleteIn,
    session: AsyncSession = Depends(get_session),
):
    target_users = await _load_target_users_for_batch(session, body.user_ids, action_label="删除")
    await _ensure_remaining_active_superuser(session, target_users, action_label="删除")

    now = datetime.now(timezone.utc)
    current_user_id = CTX_USER_ID.get() or None
    for user in target_users:
        user.deleted_at = now
        user.token_version = (user.token_version or 1) + 1
        if current_user_id is not None:
            user.updated_by = current_user_id

    await record_operate_log(
        session,
        type="user",
        sub_type=OperateType.DELETE,
        action=f"批量删除 {len(target_users)} 名用户",
        extra={"user_ids": [u.id for u in target_users]},
    )
    await session.commit()
    invalidate_permission_cache()
    return Success(msg="Deleted Successfully", data={"deleted_count": len(target_users)})


@admin_router.get("/import_template", summary="下载用户导入CSV模板")
async def download_user_import_template():
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(_IMPORT_COLUMNS)
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="user_import_template.csv"'},
    )


@admin_router.post("/import", summary="批量导入用户CSV")
async def import_users_csv(
    file: UploadFile = File(..., description="CSV 文件"),
    session: AsyncSession = Depends(get_session),
):
    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="上传的 CSV 文件不能为空")

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=400, detail="CSV 文件编码必须为 UTF-8") from exc

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV 文件缺少表头")

    normalized_fields = {field.strip() for field in reader.fieldnames if field is not None}
    missing_cols = sorted(_REQUIRED_IMPORT_COLUMNS - normalized_fields)
    if missing_cols:
        raise HTTPException(status_code=400, detail=f"CSV 表头缺少必要列: {missing_cols}")

    dept_map = {
        dept.name: dept for dept in (await session.scalars(select(Dept).where(Dept.deleted_at.is_(None)))).all()
    }
    post_map = {
        post.code: post for post in (await session.scalars(select(Post).where(Post.deleted_at.is_(None)))).all()
    }
    role_map = {
        role.name: role for role in (await session.scalars(select(Role).where(Role.deleted_at.is_(None)))).all()
    }
    existing_usernames = set((await session.scalars(select(User.username).where(User.deleted_at.is_(None)))).all())
    existing_emails = set((await session.scalars(select(User.email).where(User.deleted_at.is_(None)))).all())

    current_user_id = CTX_USER_ID.get() or None
    total = 0
    success_count = 0
    fail_count = 0
    errors: list[dict[str, Any]] = []

    for row_num, raw_row in enumerate(reader, start=2):
        cleaned_row = {k.strip(): v for k, v in raw_row.items() if k is not None}
        if not any((val or "").strip() for val in cleaned_row.values()):
            continue

        total += 1
        try:
            user_fields, post_objs, role_objs = _parse_and_validate_import_row(
                cleaned_row,
                existing_usernames=existing_usernames,
                existing_emails=existing_emails,
                dept_map=dept_map,
                post_map=post_map,
                role_map=role_map,
            )
            if current_user_id is not None:
                user_fields["created_by"] = current_user_id
                user_fields["updated_by"] = current_user_id

            async with session.begin_nested():
                user_obj = User(**user_fields)
                user_obj.posts = post_objs
                user_obj.roles = role_objs
                session.add(user_obj)
                await session.flush()

            existing_usernames.add(user_fields["username"])
            existing_emails.add(user_fields["email"])
            success_count += 1
        except (ValueError, IntegrityError) as exc:
            fail_count += 1
            errors.append({"row": row_num, "message": str(exc)})

    await record_operate_log(
        session,
        type="user",
        sub_type=OperateType.IMPORT,
        action=f"CSV 批量导入用户：总计 {total} 条，成功 {success_count} 条，失败 {fail_count} 条",
        extra={"total": total, "success_count": success_count, "fail_count": fail_count},
    )
    await session.commit()
    return Success(
        msg="导入完成",
        data={
            "total": total,
            "success_count": success_count,
            "fail_count": fail_count,
            "errors": errors,
        },
    )


@admin_router.get("/export", summary="导出用户列表CSV")
async def export_users_csv(
    username: str = Query("", description="用户名称"),
    email: str = Query("", description="邮箱地址"),
    phone: str = Query("", description="手机号"),
    status: Optional[int] = Query(None, description="状态(0正常 1停用)"),
    dept_id: Optional[int] = Query(None, description="部门ID"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    where_clauses: list[Any] = [User.deleted_at.is_(None)]
    if username:
        where_clauses.append(User.username.contains(username))
    if email:
        where_clauses.append(User.email.contains(email))
    if phone:
        where_clauses.append(User.phone.contains(phone))
    if status is not None:
        where_clauses.append(User.status == status)
    if dept_id is not None:
        where_clauses.append(User.dept_id == dept_id)

    scope_clauses = await build_data_scope_filter(session, current_user, dept_col=User.dept_id, user_col=User.id)
    where_clauses.extend(scope_clauses)

    stmt = (
        select(User).options(selectinload(User.roles), selectinload(User.posts)).where(*where_clauses).order_by(User.id)
    )
    users = list((await session.scalars(stmt)).all())

    dept_ids = {user.dept_id for user in users if user.dept_id is not None}
    dept_name_map: dict[int, str] = {}
    if dept_ids:
        depts = (await session.scalars(select(Dept).where(Dept.id.in_(dept_ids), Dept.deleted_at.is_(None)))).all()
        dept_name_map = {dept.id: dept.name for dept in depts}

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["ID", "用户名", "姓名", "昵称", "邮箱", "手机号", "性别", "部门", "岗位", "角色", "状态", "创建时间"]
    )
    for user in users:
        dept_name = dept_name_map.get(user.dept_id, "") if user.dept_id else ""
        post_names = ",".join(post.name for post in user.posts if post.deleted_at is None)
        role_names = ",".join(role.name for role in user.roles if role.deleted_at is None)
        status_text = "正常" if user.status == CommonStatus.NORMAL.value else "停用"
        sex_text = _SEX_LABELS.get(user.sex, "未知")
        created_at_str = user.created_at.strftime(settings.DATETIME_FORMAT) if user.created_at else ""
        writer.writerow(
            [
                user.id,
                user.username,
                user.alias or "",
                user.nickname or "",
                user.email,
                user.phone or "",
                sex_text,
                dept_name,
                post_names,
                role_names,
                status_text,
                created_at_str,
            ]
        )

    await record_operate_log(
        session,
        type="user",
        sub_type=OperateType.EXPORT,
        action=f"导出用户列表 CSV（{len(users)} 条）",
    )
    await session.commit()
    return Response(
        content=buf.getvalue().encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="users.csv"'},
    )


@preferences_router.get("/preferences", summary="获取当前用户个人偏好设置", dependencies=[DependAuth])
async def get_user_preferences(current_user: User = DependAuth):
    return Success(data=current_user.preferences or {})


@preferences_router.post("/preferences", summary="保存当前用户个人偏好设置", dependencies=[DependAuth])
async def save_user_preferences(
    payload: dict[str, Any] = Body(..., description="用户偏好配置JSON"),
    current_user: User = DependAuth,
    session: AsyncSession = Depends(get_session),
):
    if set(payload.keys()) == {"preferences"} and isinstance(payload["preferences"], dict):
        incoming = payload["preferences"]
    else:
        incoming = payload

    merged = {**(current_user.preferences or {}), **incoming}
    if len(json.dumps(merged, ensure_ascii=False).encode("utf-8")) > _MAX_PREFERENCES_BYTES:
        raise HTTPException(status_code=400, detail="个人偏好配置体积超出限制")

    current_user.preferences = merged
    current_user.updated_by = current_user.id
    await session.commit()
    return Success(msg="Updated Successfully", data=merged)


router.include_router(admin_router)
router.include_router(preferences_router)
