from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.backup import backup_controller
from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.core.dependency import AuthControl, DependPermission
from app.core.operate_log import record_operate_log
from app.models.admin import User
from app.models.base import orm_to_dict
from app.models.enums import BackupStatus, OperateType
from app.models.job import DbBackup
from app.schemas.backups import BackupCreateIn
from app.schemas.base import Fail, Success, SuccessExtra
from app.utils.password import verify_password

router = APIRouter(dependencies=[DependPermission])


@router.get("/list", summary="查看数据库备份列表")
async def list_backups(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    status: Optional[int] = Query(None, description="备份状态(0备份中 1成功 2失败)"),
    trigger_type: Optional[str] = Query(None, description="触发方式(manual/schedule)"),
    filename: Optional[str] = Query(None, description="备份文件名"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if status is not None:
        where_clauses.append(DbBackup.status == status)
    if trigger_type:
        where_clauses.append(DbBackup.trigger_type == trigger_type)
    if filename:
        where_clauses.append(DbBackup.filename.contains(filename))

    total, items = await backup_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[DbBackup.id.desc()],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.post("/create", summary="立即执行数据库备份")
async def create_backup(
    req_in: BackupCreateIn,
    session: AsyncSession = Depends(get_session),
):
    user_id = CTX_USER_ID.get() or None
    backup = await backup_controller.run_backup(
        session,
        trigger_type="manual",
        include_uploads=req_in.include_uploads,
        created_by=user_id,
    )
    await record_operate_log(
        session,
        type="backup",
        sub_type=OperateType.CREATE,
        biz_id=backup.id,
        action=f"手动备份数据库 {backup.filename}",
        success=backup.status == BackupStatus.SUCCESS.value,
    )
    await session.commit()
    if backup.status == BackupStatus.FAILED.value:
        return Fail(code=500, msg=f"数据库备份失败: {backup.error_msg}", data=orm_to_dict(backup))
    return Success(msg="备份成功", data=orm_to_dict(backup))


@router.get("/download/{backup_id}", summary="下载数据库备份文件（仅超管且需二次密码验证）")
async def download_backup(
    backup_id: int,
    password: Optional[str] = Query(None, description="当前管理员二次验证密码"),
    x_confirm_password: Optional[str] = Header(None, alias="X-Confirm-Password"),
    current_user: User = Depends(AuthControl.is_authed),
    session: AsyncSession = Depends(get_session),
):
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="仅超级管理员允许下载数据库备份")

    confirm_password = password or x_confirm_password
    if not confirm_password:
        raise HTTPException(status_code=400, detail="下载数据库备份需要提供当前管理员密码进行二次验证")

    if not current_user.password or not verify_password(confirm_password, current_user.password):
        raise HTTPException(status_code=403, detail="二次密码验证失败")

    backup = await backup_controller.get(session, id=backup_id)
    if backup.status != BackupStatus.SUCCESS.value:
        raise HTTPException(status_code=400, detail="仅成功状态的备份文件允许下载")

    file_path = Path(backup.file_path)
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="备份物理文件不存在或已被清理")

    await record_operate_log(
        session,
        type="backup",
        sub_type=OperateType.EXPORT,
        biz_id=backup.id,
        action=f"下载数据库备份 {backup.filename}",
        user_id=current_user.id,
        username=current_user.username,
    )
    await session.commit()

    return FileResponse(
        path=str(file_path),
        filename=backup.filename,
        media_type="application/octet-stream",
    )


@router.delete("/delete", summary="删除数据库备份记录及物理文件")
async def delete_backup(
    id: int = Query(..., description="备份ID"),
    session: AsyncSession = Depends(get_session),
):
    backup = await backup_controller.get(session, id=id)
    await backup_controller.delete_backup(session, backup_id=id)
    await record_operate_log(
        session,
        type="backup",
        sub_type=OperateType.DELETE,
        biz_id=id,
        action=f"删除数据库备份 {backup.filename}",
    )
    await session.commit()
    return Success(msg="Deleted Success")


@router.get("/restore_guide/{backup_id}", summary="获取只读 pg_restore 恢复指引")
async def get_restore_guide(
    backup_id: int,
    session: AsyncSession = Depends(get_session),
):
    backup = await backup_controller.get(session, id=backup_id)
    guide = backup_controller.build_restore_guide(backup)
    return Success(data=guide)
