from collections.abc import AsyncGenerator
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from sqlalchemy import select

from app.core import database
from app.core.middlewares import HttpAuditLogMiddleware, flush_pending_audit_logs
from app.models.admin import AuditLog
from tests.conftest import ensure_test_database_configured, reset_test_database

BINARY_PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\xff"
BINARY_STREAM_BYTES = b"\x89PNG\r\n\x1a\n\x00\xff\x00\xfe"


@pytest.fixture(scope="module", autouse=True)
def setup_middleware_test_db() -> None:
    """初始化独立测试库表结构，确保异步审计日志真实写入 PostgreSQL JSONB。"""
    reset_test_database()


def _create_test_app(sample_file: Path) -> FastAPI:
    """构建挂载 HttpAuditLogMiddleware 的测试 FastAPI 应用。"""
    test_app = FastAPI()
    test_app.add_middleware(
        HttpAuditLogMiddleware,
        methods=["GET", "POST", "PUT", "DELETE"],
        exclude_paths=[],
    )

    @test_app.post("/upload")
    async def upload_file(
        file: UploadFile = File(...),
        remark: str = Form(""),
        password: str = Form(""),
    ) -> dict[str, object]:
        content = await file.read()
        return {
            "filename": file.filename,
            "size": len(content),
            "hex": content.hex(),
            "remark": remark,
            "has_password": bool(password),
        }

    @test_app.post("/form-url")
    async def submit_form(
        username: str = Form(...),
        password: str = Form(...),
    ) -> dict[str, str]:
        return {"username": username, "ok": "yes" if password else "no"}

    @test_app.post("/raw-json")
    async def raw_json(request: Request) -> JSONResponse:
        raw = await request.body()
        return JSONResponse({"received_len": len(raw)})

    @test_app.get("/download/file")
    async def download_file() -> FileResponse:
        return FileResponse(path=sample_file, media_type="image/png", filename="binary.png")

    @test_app.get("/download/stream")
    async def download_stream() -> StreamingResponse:
        async def _chunks() -> AsyncGenerator[bytes, None]:
            yield BINARY_STREAM_BYTES[:6]
            yield BINARY_STREAM_BYTES[6:]

        return StreamingResponse(_chunks(), media_type="image/png")

    @test_app.get("/download/csv-attachment")
    async def download_csv_attachment() -> StreamingResponse:
        async def _chunks() -> AsyncGenerator[bytes, None]:
            yield b"col1,col2\nval\x001,val2\n"

        return StreamingResponse(
            _chunks(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": 'attachment; filename="report.csv"'},
        )

    @test_app.get("/text-with-null")
    async def text_with_null() -> PlainTextResponse:
        return PlainTextResponse(content=b"prefix\x00suffix\xff", media_type="text/plain")

    return test_app


@pytest.mark.asyncio
async def test_multipart_binary_upload_no_500_and_persists_audit_log(tmp_path: Path) -> None:
    """上传含非 UTF-8 字节的 multipart/form-data 不触发 500，且下游与审计日志脱敏均正常。"""
    ensure_test_database_configured()
    sample_file = tmp_path / "dummy.png"
    sample_file.write_bytes(BINARY_PNG_BYTES)
    test_app = _create_test_app(sample_file)

    try:
        transport = httpx.ASGITransport(app=test_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/upload",
                files={"file": ("sample.png", BINARY_PNG_BYTES, "image/png")},
                data={"remark": "avatar", "password": "plain-secret-password"},
            )
            await flush_pending_audit_logs()

        assert resp.status_code == 200, resp.text
        payload = resp.json()
        assert payload["filename"] == "sample.png"
        assert payload["size"] == len(BINARY_PNG_BYTES)
        assert payload["hex"] == BINARY_PNG_BYTES.hex()
        assert payload["remark"] == "avatar"
        assert payload["has_password"] is True

        async with database.AsyncSessionLocal() as session:
            row = (
                await session.execute(
                    select(AuditLog).where(AuditLog.path == "/upload").order_by(AuditLog.id.desc()).limit(1)
                )
            ).scalar_one()
            assert row.status == 200
            assert row.request_args == {
                "file": "sample.png",
                "remark": "avatar",
                "password": "***",
            }
    finally:
        await database.engine.dispose()


@pytest.mark.asyncio
async def test_form_urlencoded_and_non_utf8_json_fallback(tmp_path: Path) -> None:
    """urlencoded 表单脱敏正常，非 UTF-8 字节的伪 JSON 请求触发兜底而不引发 500。"""
    ensure_test_database_configured()
    sample_file = tmp_path / "dummy.png"
    sample_file.write_bytes(BINARY_PNG_BYTES)
    test_app = _create_test_app(sample_file)

    try:
        transport = httpx.ASGITransport(app=test_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            form_resp = await client.post(
                "/form-url",
                data={"username": "alice", "password": "my-password"},
            )
            raw_resp = await client.post(
                "/raw-json",
                content=BINARY_PNG_BYTES,
                headers={"Content-Type": "application/json"},
            )
            await flush_pending_audit_logs()

        assert form_resp.status_code == 200
        assert form_resp.json() == {"username": "alice", "ok": "yes"}
        assert raw_resp.status_code == 200
        assert raw_resp.json() == {"received_len": len(BINARY_PNG_BYTES)}

        async with database.AsyncSessionLocal() as session:
            form_log = (
                await session.execute(
                    select(AuditLog).where(AuditLog.path == "/form-url").order_by(AuditLog.id.desc()).limit(1)
                )
            ).scalar_one()
            assert form_log.request_args == {"username": "alice", "password": "***"}

            raw_log = (
                await session.execute(
                    select(AuditLog).where(AuditLog.path == "/raw-json").order_by(AuditLog.id.desc()).limit(1)
                )
            ).scalar_one()
            assert raw_log.status == 200
            assert raw_log.request_args == {}
    finally:
        await database.engine.dispose()


@pytest.mark.asyncio
async def test_binary_file_and_streaming_response_skipped_without_pg_error(tmp_path: Path) -> None:
    """下载含 \\x00\\xff 的 FileResponse / StreamingResponse 不破坏流响应也不触发 PG JSONB \\u0000 错误。"""
    ensure_test_database_configured()
    sample_file = tmp_path / "binary.png"
    sample_file.write_bytes(BINARY_PNG_BYTES)
    test_app = _create_test_app(sample_file)

    try:
        transport = httpx.ASGITransport(app=test_app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            file_resp = await client.get("/download/file")
            stream_resp = await client.get("/download/stream")
            csv_resp = await client.get("/download/csv-attachment")
            text_resp = await client.get("/text-with-null")
            await flush_pending_audit_logs()

        assert file_resp.status_code == 200
        assert file_resp.content == BINARY_PNG_BYTES

        assert stream_resp.status_code == 200
        assert stream_resp.content == BINARY_STREAM_BYTES

        assert csv_resp.status_code == 200
        assert csv_resp.content == b"col1,col2\nval\x001,val2\n"

        assert text_resp.status_code == 200

        async with database.AsyncSessionLocal() as session:
            file_log = (
                await session.execute(
                    select(AuditLog).where(AuditLog.path == "/download/file").order_by(AuditLog.id.desc()).limit(1)
                )
            ).scalar_one()
            assert file_log.response_body == {
                "code": 0,
                "msg": "Binary response skipped (image/png)",
                "data": None,
            }

            stream_log = (
                await session.execute(
                    select(AuditLog).where(AuditLog.path == "/download/stream").order_by(AuditLog.id.desc()).limit(1)
                )
            ).scalar_one()
            assert stream_log.response_body == {
                "code": 0,
                "msg": "Binary response skipped (image/png)",
                "data": None,
            }

            csv_log = (
                await session.execute(
                    select(AuditLog)
                    .where(AuditLog.path == "/download/csv-attachment")
                    .order_by(AuditLog.id.desc())
                    .limit(1)
                )
            ).scalar_one()
            assert csv_log.response_body == {
                "code": 0,
                "msg": "Binary response skipped (text/csv; charset=utf-8)",
                "data": None,
            }

            text_log = (
                await session.execute(
                    select(AuditLog).where(AuditLog.path == "/text-with-null").order_by(AuditLog.id.desc()).limit(1)
                )
            ).scalar_one()
            assert text_log.response_body == "prefixsuffix\ufffd"
    finally:
        await database.engine.dispose()


@pytest.mark.asyncio
async def test_get_response_body_never_consumes_binary_body_iterator() -> None:
    """确认 get_response_body 对二进制及附件响应绝不遍历 body_iterator，且 lenient_json 清理 NUL 字符。"""
    middleware = HttpAuditLogMiddleware(app=FastAPI(), methods=["GET"], exclude_paths=[])
    consumed = False

    async def _guarded_iter() -> AsyncGenerator[bytes, None]:
        nonlocal consumed
        consumed = True
        yield b"\x89PNG\x00\xff"

    fake_request = Request({"type": "http", "method": "GET", "path": "/img", "headers": []})
    binary_resp = StreamingResponse(_guarded_iter(), media_type="image/png")
    attachment_resp = StreamingResponse(_guarded_iter(), media_type="", headers={"Content-Disposition": "attachment"})

    res_binary = await middleware.get_response_body(fake_request, binary_resp)
    res_attachment = await middleware.get_response_body(fake_request, attachment_resp)

    assert consumed is False
    assert res_binary == {"code": 0, "msg": "Binary response skipped (image/png)", "data": None}
    assert res_attachment == {"code": 0, "msg": "Binary response skipped (attachment)", "data": None}

    assert middleware.lenient_json(b"abc\x00def\xff") == "abcdef\ufffd"
    assert middleware.lenient_json(b'{"k": "a\x00b"}') == {"k": "ab"}
    assert middleware.lenient_json('{"k": "a\\u0000b"}') == {"k": "ab"}
    assert middleware.lenient_json(b"\x00") is None
    assert middleware.lenient_json("") is None
