from collections.abc import Iterator, Sequence
from typing import Any

from fastapi.routing import APIRoute
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crud import CRUDBase
from app.log import logger
from app.models.admin import Api
from app.schemas.apis import ApiCreate, ApiUpdate


def _iter_api_routes(routes: Sequence[Any]) -> Iterator[Any]:
    """遍历有效 API 路由，兼容直接挂载的 APIRoute 与 FastAPI 0.168+ 的 _IncludedRouter。"""
    for route in routes:
        if isinstance(route, APIRoute):
            yield route
        elif hasattr(route, "effective_route_contexts"):
            for route_context in route.effective_route_contexts():
                if isinstance(route_context.original_route, APIRoute):
                    yield route_context


class ApiController(CRUDBase[Api, ApiCreate, ApiUpdate]):
    """后端 API 权限资源控制器（基于 SQLAlchemy 2.0 AsyncSession）。"""

    def __init__(self) -> None:
        super().__init__(model=Api)

    async def refresh_api(self, session: AsyncSession) -> dict[str, int]:
        """扫描带鉴权依赖的路由，同步删除废弃接口、更新已有接口并新增缺失接口。"""
        from app import app

        route_apis: dict[tuple[str, str], tuple[str, str]] = {}
        for route in _iter_api_routes(app.routes):
            # 只同步挂载了鉴权依赖的 APIRoute
            if len(route.dependencies) > 0:
                method = next(iter(route.methods))
                path = route.path_format
                summary = route.summary or ""
                tags = str(next(iter(route.tags))) if route.tags else ""
                route_apis[(method, path)] = (summary, tags)

        existing_apis = list((await session.scalars(select(Api))).all())
        existing_map: dict[tuple[str, str], Api] = {}
        deleted_count = 0
        updated_count = 0
        created_count = 0
        for api_obj in existing_apis:
            key = (api_obj.method, api_obj.path)
            if key not in route_apis:
                logger.debug(f"API Deleted {api_obj.method} {api_obj.path}")
                await session.delete(api_obj)
                deleted_count += 1
            else:
                existing_map[key] = api_obj

        for (method, path), (summary, tags) in route_apis.items():
            existing = existing_map.get((method, path))
            if existing is not None:
                if existing.summary != summary or existing.tags != tags:
                    existing.summary = summary
                    existing.tags = tags
                    updated_count += 1
            else:
                logger.debug(f"API Created {method} {path}")
                session.add(Api(method=method, path=path, summary=summary, tags=tags))
                created_count += 1

        await session.flush()
        return {"created": created_count, "updated": updated_count, "deleted": deleted_count}


api_controller = ApiController()
