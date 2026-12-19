from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.file import file_controller
from app.core.ctx import CTX_USER_ID
from app.core.database import get_session
from app.core.dependency import DependAuth, DependPermission
from app.core.exceptions import NotFoundError
from app.core.rate_limit import rate_limit
from app.core.storage import local_storage
from app.models.base import orm_to_dict
from app.models.file import FileRecord
from app.schemas.base import Success, SuccessExtra
from app.schemas.files import FileAvatarOut

router = APIRouter()


@router.post("/upload", summary="上传文件", dependencies=[DependPermission, rate_limit("file_upload", 60, 60)])
async def upload_file(
    file: UploadFile = File(..., description="上传文件"),
    is_public: bool = Form(False, description="是否公开访问"),
    biz_type: Optional[str] = Form(None, description="业务类型"),
    biz_id: Optional[int] = Form(None, description="业务对象ID"),
    session: AsyncSession = Depends(get_session),
):
    record = await file_controller.upload_file(
        session,
        file=file,
        is_public=is_public,
        biz_type=biz_type,
        biz_id=biz_id,
    )
    await session.commit()
    return Success(msg="上传成功", data=orm_to_dict(record))


@router.get("/list", summary="查看文件列表", dependencies=[DependPermission])
async def list_files(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=200, description="每页数量"),
    name: Optional[str] = Query(None, description="文件名关键字"),
    mime_type: Optional[str] = Query(None, description="MIME类型"),
    is_public: Optional[bool] = Query(None, description="是否公开"),
    created_by: Optional[int] = Query(None, description="上传人ID"),
    biz_type: Optional[str] = Query(None, description="业务类型"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = []
    if name:
        where_clauses.append(FileRecord.name.contains(name))
    if mime_type:
        where_clauses.append(FileRecord.mime_type.contains(mime_type))
    if is_public is not None:
        where_clauses.append(FileRecord.is_public.is_(is_public))
    if created_by is not None:
        where_clauses.append(FileRecord.created_by == created_by)
    if biz_type:
        where_clauses.append(FileRecord.biz_type == biz_type)

    total, items = await file_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[FileRecord.id.desc()],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.get("/public/{file_id}", summary="免鉴权获取公开文件")
async def get_public_file(
    file_id: int,
    session: AsyncSession = Depends(get_session),
):
    record = await file_controller.get(session, id=file_id)
    if not record.is_public:
        raise HTTPException(status_code=403, detail="该文件未公开，禁止免鉴权访问")

    if not await local_storage.exists(record.storage_path):
        raise NotFoundError(f"物理文件不存在: id={file_id}")

    file_path = local_storage.resolve_path(record.storage_path)
    return FileResponse(
        path=str(file_path),
        media_type=record.mime_type or "application/octet-stream",
        filename=record.name,
    )


@router.get("/download/{file_id}", summary="鉴权下载文件", dependencies=[DependAuth])
async def download_file(
    file_id: int,
    session: AsyncSession = Depends(get_session),
):
    record = await file_controller.get(session, id=file_id)
    if not await local_storage.exists(record.storage_path):
        raise NotFoundError(f"物理文件不存在: id={file_id}")

    file_path = local_storage.resolve_path(record.storage_path)
    return FileResponse(
        path=str(file_path),
        media_type=record.mime_type or "application/octet-stream",
        filename=record.name,
    )


@router.delete("/delete", summary="删除文件", dependencies=[DependPermission])
async def delete_file(
    id: int = Query(..., description="文件ID"),
    session: AsyncSession = Depends(get_session),
):
    storage_path = await file_controller.delete_file_record(session, file_id=id)
    await session.commit()
    await local_storage.delete(storage_path)
    return Success(msg="Deleted Success")


@router.post("/avatar", summary="上传用户头像", dependencies=[DependAuth, rate_limit("file_upload", 60, 60)])
async def upload_avatar(
    file: UploadFile = File(..., description="头像图片"),
    session: AsyncSession = Depends(get_session),
):
    user_id = CTX_USER_ID.get()
    record = await file_controller.upload_avatar(session, user_id=user_id, file=file)
    await session.commit()
    out = FileAvatarOut(file_id=record.id, url=record.url)
    return Success(msg="头像上传成功", data=out.model_dump())
