# Vue FastAPI Admin — 代码规范与工程指南

> 前后端分离 RBAC 后台脚手架：FastAPI 0.111 + Tortoise-ORM 0.23 + Vue 3.3 + Naive UI 2 + UnoCSS。

## 技术栈速览
- **后端**：Python >=3.11 (`uv sync`)、FastAPI 0.111.0、Pydantic 2.10、Tortoise-ORM 0.23.0、Aerich、PyJWT、Argon2 (`passlib`)、Loguru、SQLite (`db.sqlite3`)。
- **前端**：Vue 3.3、Vite 4、Pinia 2、Vue Router 4、Naive UI 2、UnoCSS（`1 单位 = 0.25rem = 1px`）、Axios、Vue I18n 9、`pnpm`。

## 硬性规则（提炼自真实代码）
1. **统一响应结构**：后端接口必须返回 `Success` / `Fail` / `SuccessExtra`（[app/schemas/base.py](file:///Users/krui/git/work/vue-fastapi-admin/app/schemas/base.py)），前端拦截器严格校验 `data?.code === 200`。
2. **自定义鉴权头**：前后端约定使用请求头 `token`（而非 `Authorization: Bearer`）传递 JWT。
3. **API 权限标识格式**：统一为 `"{method.lower()}{path}"`（如 `post/api/v1/user/create`），路由与前端 `v-permission` 必须完全一致。
4. **业务路由参数风格**：后端全部接口均使用 Query 或 Body 传参，**禁止使用动态路径参数**（如 `/user/{id}`），因为 `PermissionControl` 直接用 `request.url.path` 精确匹配 `Api.path`。
5. **模型注册与序列化**：新增 Tortoise 模型必须在 `app/models/__init__.py` 导出；返回 ORM 实例给 `Success()` 前必须 `await obj.to_dict()`。
6. **前端组件约定**：视图页统一置于 `web/src/views/<模块>/index.vue`（与后端 `Menu.component` 对应），CRUD 页面优先复用 `useCRUD` + `CrudTable` + `CrudModal`。
7. **代码格式化门禁**：后端 `black` / `isort` / `ruff`（行宽 120）；前端 `eslint` + `prettier`。

## 标准代码模板

### 后端新增业务接口 (`app/api/v1/<mod>/<mod>.py`)
```python
@router.get("/list", summary="查看列表")
async def list_items(page: int = Query(1), page_size: int = Query(10)):
    total, objs = await item_controller.list(page=page, page_size=page_size)
    data = [await obj.to_dict() for obj in objs]
    return SuccessExtra(data=data, total=total, page=page, page_size=page_size)
```
挂载到 `app/api/v1/__init__.py`：`v1_router.include_router(mod_router, prefix="/mod", dependencies=[DependPermission])`，并在 `app/api/v1/<mod>/__init__.py` 设置 `tags=["模块名"]`（供 `refresh_api` 读取）。

### 前端新增 CRUD 管理页 (`web/src/views/.../index.vue`)
```javascript
const { modalVisible, modalTitle, modalLoading, handleSave, modalForm, modalFormRef, handleEdit, handleDelete, handleAdd } = useCRUD({
  name: '实体名',
  initForm: {},
  doCreate: api.createXxx,
  doUpdate: api.updateXxx,
  doDelete: api.deleteXxx,
  refresh: () => $table.value?.handleSearch(),
})
```

## 异步与后台任务模式
- [app/core/bgtask.py](file:///Users/krui/git/work/vue-fastapi-admin/app/core/bgtask.py) + `BackGroundTaskMiddleware` 支持通过 `await BgTasks.add_task(fn, *args)` 在响应发送后执行异步任务（如发通知、异步写日志）。

## 常见踩坑清单
- **依赖安装**：`README.md` 与 `Makefile` 写了错误的 `uv add pyproject.toml`，应使用 `uv sync`；前端 `pnpm 10+` 需先 `pnpm approve-builds --all`。
- **`CrudModal` 事件名**：`CrudModal.vue` `defineEmits` 写了 `onSave`，但按钮实际触发 `emit('save')`，父组件必须监听 `@save`。
- **`CrudTable` 分页字段**：分页对象使用下划线 `page_size`（非 `pageSize`）以对齐后端 Query 参数。
- **动态路由刷新**：修改后端路由后需在页面点击「刷新 API」或调用 `POST /api/v1/api/refresh`，否则 `api` 表不会自动更新。

## 已知技术债务（待修复）
- 🔴 **安全**：`app/core/dependency.py#L15` 存在 `token == "dev"` 开发后门；`app/settings/config.py#L23` `SECRET_KEY` 硬编码；审计日志未脱敏密码字段。
- 🔴 **Bug**：`dependency.py#L23` `HTTPException(401)` 会被外层 `except Exception` 转为 500；`dept.py#L68` 更新父部门时闭包更新在 `update_from_dict` 之前；`menus.py#L35` `/menu/get` 未 `.to_dict()`；`views/system/api/index.vue#L135` 编辑读取不存在的 `row.roles`；`views/profile/index.vue` 校验失败卡死 loading 且调用 `/user/update` 覆盖角色。
- 🟡 **一致性**：`README.md` 依赖命令错误；`useAppStore` 默认语言 `'en'` 与 `i18n` `'cn'` 不一致；`LoadingEmptyWrapper.vue` 漏写 `defineProps`。
