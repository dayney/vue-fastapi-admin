# vue-fastapi-admin 后端开发铁律（app/）

> 本文件位于 `app/` 目录，在开发或修改后端代码时自动生效。凡涉及新增后端业务模块、接口或数据模型，**必须**同步遵循 `.agents/skills/new-backend-module/SKILL.md` 的标准化流程与代码模板。

## 1. 后端技术栈唯一白名单

本项目后端代码**只能**使用以下已选型技术栈与库版本（来自 [pyproject.toml](../pyproject.toml)）：

- **运行时与包管理**：Python >= 3.11 + `uv`
- **Web 与校验**：FastAPI >= 0.115 + Uvicorn + Pydantic v2（`>= 2.10`、`pydantic-settings`）+ `python-multipart`（支持 `UploadFile` / `Form` 上传）
- **异步数据库与迁移**：SQLAlchemy 2.0 异步会话（`AsyncSession`）+ `asyncpg` + Alembic
- **鉴权与安全**：PyJWT + `pwdlib[argon2]`
- **日志与质检**：Loguru（统一通过 `app.log.logger`）+ Ruff（`E`, `F`, `I`, `ASYNC`, `TID`）+ pytest / `pytest-asyncio` / `httpx`

## 2. 分层架构与强制复用映射表

| 所属层级 | 目录路径 | 核心约定与复用入口 |
| :--- | :--- | :--- |
| **路由层（Router）** | `app/api/v1/<module>/` | 使用 `APIRouter`，通过 `session: AsyncSession = Depends(get_session)` 获取会话；返回 `Success` / `SuccessExtra` / `Fail`（[base.py](./schemas/base.py)）；**`await session.commit()` 事务提交统一放在路由层**。 |
| **控制器层（Controller）** | `app/controllers/` | 继承 `CRUDBase[Model, CreateSchema, UpdateSchema]`（[crud.py](./core/crud.py)）；内部只做 `flush` / `refresh`，禁止在 Controller 中私自 `commit()`；查询不存在直接抛出 `NotFoundError`。 |
| **模型层（Model）** | `app/models/` | 继承 `Base` + `IDMixin` + `TimestampMixin`（[base.py](./models/base.py)）；使用 SQLAlchemy 2.0 `Mapped[...]`、`mapped_column(...)` 与 `select(...)`；序列化走 `orm_to_dict(...)`，关联查询必须显式 `selectinload(...)`，严禁懒加载。 |
| **契约层（Schema）** | `app/schemas/` | 使用 Pydantic v2 `BaseModel`、`Field`、`ConfigDict`、`model_dump()`；分页查询参数统一为 `page` / `page_size`。 |
| **鉴权与依赖** | `app/core/dependency.py` | 在 `app/api/v1/__init__.py` 按模块挂载 `DependPermission` 或 `DependAuth`；JWT 走 `app.utils.jwt_utils`，密码哈希走 `app.utils.password`。 |
| **日志工具** | `app/log/` | 全项目统一使用 `from app.log import logger`。 |
| **迁移与种子** | `alembic/` & `app/seeds/` | 表结构变更必须走 `make migrate m="..."` + `make upgrade`；默认菜单与按钮权限维护在 `app/seeds/menu_seed.py`（幂等）。 |

## 3. 架构红线（由 Ruff `ASYNC` + `TID251` 强拦截）

1. **严禁破坏全异步链路**：禁止引入同步 `requests`（异步 HTTP 请求用 `httpx.AsyncClient`）、禁止使用同步 SQLAlchemy API（`sqlalchemy.create_engine` / `Session` / `sessionmaker`）、禁止在 `async def` 中调用 `time.sleep` 或阻塞式同步 IO。
2. **严禁绕过统一日志与上下文会话**：业务与路由层禁止直接 `import logging`（统一用 `from app.log import logger`）；禁止私自构造裸连接或绕过 `Depends(get_session)`（后台脚本/中间件/测试例外）。
3. **Fail-Fast 与零冗余防御**：可信内部函数参数和上层已保证存在的字段直接访问，禁止静默兜底或吞掉异常；业务异常使用 `app.core.exceptions` 定义的标准异常类型。
4. **文档与响应语言**：代码注释、Docstring 与新增接口错误提示保持简体中文（代码标识符、字段与路径保持英文）。

## 4. 黄金参考样本（新增模块前先对齐）

- **标准路由**：[apis.py](./api/v1/apis/apis.py)
- **异步控制器**：[api.py](./controllers/api.py)
- **Pydantic v2 Schema**：[apis.py (Schema)](./schemas/apis.py)
- **SQLAlchemy 2.0 模型与基类**：[base.py](./models/base.py) 与 [admin.py](./models/admin.py)
- **RBAC 与异步集成测试**：[test_rbac_controls.py](../tests/test_rbac_controls.py)

## 5. 提交前强制验证序列

每次修改后端代码后，必须在仓库根目录依次跑通以下检查（0 错误，0 跳过）：

```bash
make check && make test
```
