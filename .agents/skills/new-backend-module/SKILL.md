---
name: new-backend-module
description: 在 vue-fastapi-admin 后端（app/）中新建或重构业务模块、FastAPI 路由、SQLAlchemy 2.0 模型、Pydantic v2 Schema 或异步 Controller 时使用。强制对齐全异步架构、CRUDBase、Alembic 迁移、Loguru 与 pytest 规范。
---

# 新建后端业务模块标准流程（vue-fastapi-admin）

> 适用场景：在 `app/` 下新增或改写数据模型、Schema、Controller、`/api/v1` 路由及集成测试。执行前需已阅读 [app/AGENTS.md](../../../app/AGENTS.md)。

## 一、强制 6 步开发流水线

1. **定义 SQLAlchemy 2.0 模型（`app/models/`）**
   - 继承 `Base` + `IDMixin` + `TimestampMixin`（`app/models/base.py`）。
   - 字段一律使用 `Mapped[...]` + `mapped_column(...)`，外键及多对多关联声明 `relationship(...)`。
   - 在 `app/models/__init__.py` 中导出新模型，确保 Alembic 自动识别元数据。
2. **生成并执行 Alembic 迁移**
   - 运行 `make migrate m="add <module> table"`，核查生成的迁移脚本无误后执行 `make upgrade`。
   - 严禁在应用启动钩子中直接 `create_all` 或写手搓 SQL 建表补丁。
3. **定义 Pydantic v2 Schema（`app/schemas/<module>.py`）**
   - 拆分 `Base` / `Create` / `Update`（或响应序列化模型），使用 `Field(..., description="...")`。
   - 使用 Pydantic v2 API（`ConfigDict`、`model_dump()`），禁止使用 v1 废弃 API（如 `.dict()`、`class Config:`）。
4. **编写异步 Controller（`app/controllers/<module>.py`）**
   - 继承 `CRUDBase[Model, CreateSchema, UpdateSchema]`，并在 `app/controllers/__init__.py` 导出单例实例。
   - 保持 Controller 纯净：仅操作 `session`（`flush` / `refresh`），**不在 Controller 内调用 `await session.commit()`**。
5. **编写并挂载 FastAPI 路由（`app/api/v1/<module>/`）**
   - 路由注入 `session: AsyncSession = Depends(get_session)`；写入操作在路由层统一执行 `await session.commit()`。
   - 列表分页参数固定为 `page` / `page_size`，响应统一返回 `Success` / `SuccessExtra` / `Fail`；序列化模型走 `orm_to_dict(...)`，涉及多对多或外键关系时在查询中显式传 `options=[selectinload(...)]`。
   - 在 `app/api/v1/__init__.py` 注册路由并挂载 `dependencies=[DependPermission]`（公开/仅登录接口按规范使用 `DependAuth` 或无鉴权）。
   - 如涉及默认菜单或细粒度按钮权限，同步更新 `app/seeds/menu_seed.py` 保持幂等初始化。
6. **编写异步测试并全量验证**
   - 在 `tests/test_<module>.py` 中使用 `pytest` + `pytest-asyncio` + `httpx.AsyncClient` 覆盖增删改查、权限拦截与异常分支。
   - 运行 `make check && make test`，确认 0 格式/Lint 错误与全量测试通过。

## 二、标准后端模块代码模板

### 1. Model（`app/models/demo.py`）

```python
from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, IDMixin, TimestampMixin


class Demo(Base, IDMixin, TimestampMixin):
    """示例资源表模型。"""

    __tablename__ = "demo"

    name: Mapped[str] = mapped_column(String(64), unique=True, index=True, comment="名称")
    remark: Mapped[str] = mapped_column(String(255), default="", comment="备注")
```

### 2. Schema（`app/schemas/demo.py`）

```python
from pydantic import BaseModel, Field


class BaseDemo(BaseModel):
    name: str = Field(..., max_length=64, description="名称")
    remark: str = Field("", max_length=255, description="备注")


class DemoCreate(BaseDemo):
    pass


class DemoUpdate(BaseDemo):
    id: int = Field(..., description="主键 ID")
```

### 3. Controller（`app/controllers/demo.py`）

```python
from app.core.crud import CRUDBase
from app.models.demo import Demo
from app.schemas.demo import DemoCreate, DemoUpdate


class DemoController(CRUDBase[Demo, DemoCreate, DemoUpdate]):
    """示例资源控制器（基于 SQLAlchemy 2.0 AsyncSession）。"""

    def __init__(self) -> None:
        super().__init__(model=Demo)


demo_controller = DemoController()
```

### 4. Router（`app/api/v1/demo/demo.py`）

```python
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.controllers.demo import demo_controller
from app.core.database import get_session
from app.models.base import orm_to_dict
from app.models.demo import Demo
from app.schemas.base import Success, SuccessExtra
from app.schemas.demo import DemoCreate, DemoUpdate

router = APIRouter()


@router.get("/list", summary="查看示例列表")
async def list_demo(
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=100, description="每页数量"),
    name: str | None = Query(None, description="名称关键字"),
    session: AsyncSession = Depends(get_session),
):
    where_clauses = [Demo.name.contains(name)] if name else []
    total, items = await demo_controller.list(
        session,
        page=page,
        page_size=page_size,
        where_clauses=where_clauses,
        order_by=[Demo.id.desc()],
    )
    data = [orm_to_dict(obj) for obj in items]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)


@router.post("/create", summary="创建示例")
async def create_demo(
    demo_in: DemoCreate,
    session: AsyncSession = Depends(get_session),
):
    await demo_controller.create(session, obj_in=demo_in)
    await session.commit()
    return Success(msg="Created Successfully")


@router.post("/update", summary="更新示例")
async def update_demo(
    demo_in: DemoUpdate,
    session: AsyncSession = Depends(get_session),
):
    await demo_controller.update(session, id=demo_in.id, obj_in=demo_in)
    await session.commit()
    return Success(msg="Update Successfully")


@router.delete("/delete", summary="删除示例")
async def delete_demo(
    id: int = Query(..., description="主键 ID"),
    session: AsyncSession = Depends(get_session),
):
    await demo_controller.remove(session, id=id)
    await session.commit()
    return Success(msg="Deleted Success")
```

## 三、交付前自检清单

- [ ] 未使用标准库 `logging`、同步 `requests` 或同步 SQLAlchemy（`create_engine` / `Session` / `sessionmaker`）。
- [ ] 所有异步接口均无阻塞同步调用（如 `time.sleep`），事务提交统一由路由层 `await session.commit()` 完成。
- [ ] 查询多对多或关联字段前显式传入 `selectinload(...)`，序列化走 `orm_to_dict(...)`。
- [ ] 新增数据表已生成 Alembic 迁移脚本，未直接改库或依赖应用启动建表。
- [ ] 仓库根目录执行并通过：

```bash
make check && make test
```
