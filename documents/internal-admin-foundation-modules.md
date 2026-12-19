# 内部管理系统基础模块方案 · 功能梳理（v1）

> 对标对象：`ruoyi-vue-pro` 的 `system_*` / `infra_*` 表结构（参考 ruoyi-vue-pro ERD）
> 落地对象：`vue-fastapi-admin`（FastAPI + SQLAlchemy 2.0 异步 + PostgreSQL / Vue 3.5 + Element Plus）
> 本文只梳理**模块与功能**，表结构细节与接口契约在后续每个子模块的设计文档中展开。
>
> 图例：✅ 已有 ｜ 🟡 已有需增强 ｜ 🆕 新建 ｜ ⏸ 本期不做

---

## 0. 范围裁剪：RuoYi 有但我们不做

| RuoYi 模块 / 表 | 结论 | 理由 |
|---|---|---|
| `system_tenant` / `system_tenant_package` / 全表 `tenant_id` | ❌ 不做 | 内部系统，无 SaaS 需求 |
| 序列号 / 单号规则 | ❌ 不做 | 已确认 |
| `system_oauth2_*`（client / code / approve） | ❌ 不做 | 开放平台授权能力，内部系统用不到；只借鉴其「令牌落库」的思路来实现会话管理 |
| `system_sms_*` | ⏸ | 无短信需求，消息通道预留扩展点 |
| `system_social_*` | ⏸ | 企微 / 钉钉 / 飞书登录后续按需接入 |
| `infra_codegen_*` | ⏸ | 目前用 AI Skill 生成代码，后续再评估 |
| `infra_data_source_config` | ❌ 不做 | 单库 |
| `infra_file_config` / `infra_file_content` | ❌ 不做 | 只用本地存储，存储后端用代码配置而非数据库配置（YAGNI），文件记录保留 `storage` 字段以便未来迁移 |

---

## 1. 横切规范（所有模块共享，先定下来）

| 规范 | RuoYi 做法 | 本项目方案 |
|---|---|---|
| 审计字段 | `creator` / `updater`（varchar）+ `create_time` / `update_time` | 已有 `created_at` / `updated_at`；🆕 增加 `created_by` / `updated_by`（BigInteger 用户 ID），通过请求上下文自动填充 |
| 软删除 | 全表 `deleted bit` | 🆕 **按需**使用 `deleted_at`（时间戳，NULL 表示未删除），只用在主数据表（用户、部门、角色、岗位、字典、公告）；日志类表不软删除。唯一约束用 PG **部分唯一索引** `WHERE deleted_at IS NULL`，避免 RuoYi「删除后同名不能再建」的老问题 |
| 状态 | `status tinyint`（0 正常 1 停用） | 统一 `status` 枚举，与字典 `common_status` 对齐；现有 `is_active` 布尔字段统一迁移为 `status` |
| 排序 | `sort` | 统一叫 `sort`（现有的 `order` 是 SQL 保留字，顺带改掉） |
| 链路追踪 | 日志表都带 `trace_id` | 🆕 中间件为每个请求生成 `X-Request-ID`，写入登录 / 操作 / 访问 / 异常日志，并在响应头和错误响应中返回 |
| 内置数据保护 | 角色 `type`（内置 / 自定义） | 🆕 角色、字典类型、参数配置、菜单都加 `is_builtin`，内置数据不允许删除或修改编码 |
| 缓存 | Redis | 暂不引入 Redis：字典、参数、站点配置、权限使用**进程内缓存 + 版本号失效**；会话与验证码落 PG |

---

## 2. 模块总览

```mermaid
flowchart TB
    subgraph SYS["系统管理"]
        U["用户"]:::up
        D["部门"]:::up
        P["岗位"]:::new
        R["角色 + 数据权限"]:::up
        M["菜单"]:::up
        A["API"]:::up
    end
    subgraph SEC["认证与安全"]
        AUTH["登录 / 登出 / 验证码"]:::up
        SESS["会话 / 在线用户"]:::new
        PWD["密码与账号策略"]:::new
        ME["个人中心"]:::up
    end
    subgraph PLAT["平台配置"]
        DICT["数据字典"]:::new
        CFG["参数配置"]:::new
        SITE["站点配置"]:::new
    end
    subgraph INFRA["基础设施"]
        FILE["文件管理（本地）"]:::new
        JOB["定时任务"]:::new
        BAK["数据库备份"]:::new
    end
    subgraph MSG["消息中心"]
        NOTICE["通知公告"]:::new
        NOTIFY["站内信"]:::new
        MAIL["邮件（可选）"]:::opt
    end
    subgraph LOG["日志审计"]
        LL["登录日志"]:::new
        OL["操作日志（业务）"]:::new
        AL["接口访问日志"]:::up
        EL["异常日志"]:::new
    end
    subgraph MON["系统监控"]
        HEALTH["健康检查"]:::new
        SERVER["服务监控"]:::new
    end
    classDef up fill:#fff4d6,stroke:#d4a017
    classDef new fill:#e3f2fd,stroke:#1e88e5
    classDef opt fill:#f5f5f5,stroke:#999,stroke-dasharray:4
```

图例：黄色 = 已有需增强，蓝色 = 新建，灰色虚线 = 可选

---

## 3. 模块功能详述

### 3.1 系统管理

#### 用户管理 🟡（参考 `system_users` / `system_user_role` / `system_user_post`）
- 列表：按部门树筛选，按账号 / 姓名 / 手机 / 状态 / 创建时间查询
- 新增 / 编辑：账号、昵称、部门、岗位（多选）、角色（多选）、手机、邮箱、性别（字典）、头像、备注、🆕 账号有效期
- 启用 / 停用、删除（软删除）、批量启停 / 批量删除
- 重置密码：生成随机密码或管理员手动指定，并强制用户下次登录修改（取代固定的 `123456`）
- 分配角色（独立弹窗）
- 🆕 Excel 导入（下载模板 → 上传 → 逐行校验 → 返回错误报告）、导出
- 🆕 自我保护：不能删除或停用自己，不能删除最后一个超级管理员
- 🆕 新增字段：`nickname`、`sex`、`avatar_file_id`、`remark`、`login_ip`、`login_date`、`must_change_password`、`password_updated_at`、`expire_at`

#### 部门管理 🟡（参考 `system_dept`）
- 树形表格、新增下级、编辑、删除（有子部门或用户时禁止删除）、拖拽排序（可选）
- 🆕 新增字段：负责人 `leader_user_id`、联系电话、邮箱、`status`
- 保留现有闭包表 `deptclosure`（比 RuoYi 的 `parent_id` 递归查询更适合做数据权限的子树过滤）

#### 岗位管理 🆕（参考 `system_post`）
- 岗位编码、名称、排序、状态、备注；CRUD + 导出
- 删除前检查是否有用户关联

#### 角色管理 🟡（参考 `system_role` / `system_role_menu`）
- 新增字段：`code`（角色标识）、`sort`、`status`、`is_builtin`、`remark`
- **菜单权限**：勾选菜单 / 按钮 / 页签
- 🆕 **数据权限**（`data_scope`）：全部数据 / 本部门 / 本部门及以下 / 仅本人 / 自定义部门（`data_scope_dept_ids`）
- 🆕 **按钮绑定 API**：授权时只勾菜单树，按钮关联的接口自动生效，取消原来「菜单树 + API 树」两处分别勾选的做法
- 🆕 查看角色下的用户、批量添加 / 移除成员

#### 菜单管理 🟡（参考 `system_menu`）
- 已有：目录 / 菜单 / 按钮 / 页签、图标、路由、组件、KeepAlive、显隐
- 🆕 `component_name`（KeepAlive 精确匹配）、`always_show`、`is_builtin`
- 🆕 按钮关联 API（多选，即 `menu_api` 关联表）

#### API 管理 🟡
- 已有：一键扫描 FastAPI 路由同步
- 🆕 标记「免权限接口」（只需登录即可访问），同步时识别已删除的路由并提示清理
- 定位调整：从「授权入口」降级为「接口目录 + 菜单按钮的关联来源」

### 3.2 认证与安全

#### 登录 / 登出 🟡
- 账号密码登录 ✅、双令牌刷新 ✅
- 🆕 图形验证码（参数配置可开关，无 Redis 时用签名验证码或 PG 短期表）
- 🆕 登出接口：吊销当前会话
- 🆕 登录失败锁定（阈值和锁定时长读参数配置）
- 🆕 维护模式下只有超级管理员能登录（读站点配置）
- 🔴 移除 `token == "dev"` 后门

#### 会话 / 在线用户 🆕（借鉴 `system_oauth2_access_token` 的令牌落库思路）
- 会话表：用户、refresh token 哈希、IP、UA、登录时间、最后活跃时间、过期时间、状态
- access token 携带会话 ID，校验时同时检查会话是否有效 → 实现**登出、强制下线、改密后其他端失效**
- 在线用户列表：查看、强制下线
- 可选：同一账号单端登录（参数配置开关）

#### 密码与账号策略 🆕（均由参数配置驱动）
- 密码复杂度（长度、字符种类）、有效期、不可与最近 N 次相同
- 首次登录 / 重置后强制改密
- 账号到期自动失效（由定时任务处理）
- 闲置超时自动登出
- 敏感操作二次验证（重置他人密码、下载 / 恢复备份前需输入当前密码）

#### 个人中心 🟡
- 基本资料、修改密码 ✅
- 🆕 头像上传（依赖文件管理）、我的登录记录、我的在线设备（可下线其他设备）
- 🆕 个人偏好（语言、主题、布局）保存到服务端

### 3.3 平台配置

#### 数据字典 🆕（参考 `system_dict_type` + `system_dict_data`）

**字典类型**：名称、类型编码 `type`（如 `system_user_sex`）、状态、🆕 `is_builtin`、备注
**字典数据**：

| 字段 | 来源 | 说明 |
|---|---|---|
| `dict_type` | RuoYi | 关联类型编码（字符串）；PG 中用外键引用 `dict_type.type` 并设置 `ON UPDATE CASCADE`，修改编码时自动级联 |
| `label` / `value` / `sort` / `status` / `remark` | RuoYi | — |
| `color_type` | RuoYi | 映射 Element Plus Tag 的 `type`：`primary / success / info / warning / danger` |
| `css_class` | RuoYi | 自定义样式（谨慎使用，需过 Design Token 门禁） |
| 🆕 `label_i18n` | 新增 | JSONB，如 `{"en-US": "Male"}`，配合现有中英 i18n |
| 🆕 `is_default` | 新增（RuoYi 老版本有） | 表单默认选中项 |

**功能**：类型 CRUD、数据 CRUD、刷新缓存、导出
**前端**：登录后一次性拉取全量启用字典并缓存到 Pinia；提供 `<DictTag>`、`<DictSelect>`、`<DictRadio>` 组件和 `useDict('type')` 组合式函数
**后端**：提供 `get_dict_label(type, value)`；🆕 启动时（或 CI 中）校验代码里用到的 Python 枚举与内置字典一致，避免两边对不上

**首批内置字典**：`common_status`、`system_user_sex`、`system_menu_type`、`system_data_scope`、`system_notice_type`、`system_login_type`、`system_login_result`、`system_operate_type`、`infra_job_status`、`infra_backup_status`、`infra_config_type`

#### 参数配置 🆕（参考 `infra_config`）
- 字段：分类 `category`、名称、键 `config_key`、值、类型（内置 / 自定义）、🆕 `value_type`（string / number / boolean / json，保存时按类型校验）、`visible`（敏感值是否在列表中隐藏）、备注
- 功能：CRUD、刷新缓存；后端提供 `get_config(key)`，配置缺失直接报错，不做静默兜底
- 首批内置参数：密码策略、登录锁定、验证码开关、会话超时、单端登录、上传大小 / 类型白名单、备份保留天数、日志保留天数

#### 站点配置 🆕
- 内容：系统名称、简称、Logo（亮色 / 暗色）、Favicon、Slogan、描述；登录页背景、欢迎语；版权、ICP 备案号、公安备案号、技术支持联系方式；默认语言 / 主题 / 主色；用户协议、隐私政策；全站公告横幅；维护模式；水印开关与模板
- 页面：**分组表单页**（不是 CRUD 列表），图片字段使用上传组件
- 🆕 免鉴权公开接口：只返回白名单字段，供登录页、页面标题、Favicon 使用
- 存储方式待定（见第 5 节的待决问题）

### 3.4 基础设施

#### 文件管理（本地存储）🆕（参考 `infra_file`）
- 字段：原文件名、存储路径、访问 URL、MIME、大小、🆕 `sha256`、🆕 `storage`（固定为 `local`，为未来迁移预留）、🆕 `is_public`、🆕 业务引用（`biz_type` / `biz_id`）、上传人
- 功能：统一上传接口、文件列表（按类型 / 上传人 / 时间筛选）、预览、下载、删除
- 安全：UUID 重命名、扩展名 + 文件头魔数双重校验、大小和类型白名单（读参数配置）、防路径穿越
- 访问：公开文件（Logo、头像）走静态目录；私有文件走鉴权下载接口
- 部署：上传目录 `data/uploads/YYYY/MM/` 必须挂载为 Docker volume
- 代码层：`StorageBackend` 接口，当前只有 `LocalStorage` 一种实现
- 孤儿文件清理（交给定时任务）

#### 定时任务 🆕（参考 `infra_job` / `infra_job_log`）
- 只允许执行**代码中注册的内置处理器**（`handler_name` 白名单），不开放执行任意代码或命令
- 任务字段：名称、处理器、参数（JSON）、Cron 表达式、状态、重试次数、重试间隔、超时时间
- 功能：启停、修改 Cron、立即执行一次、查看下次执行时间、执行日志（开始 / 结束时间、耗时、结果、异常堆栈）
- 调度器：进程内 APScheduler；🆕 使用 PG advisory lock 保证多 worker 部署时只执行一次
- 内置处理器：`db_backup`、`log_cleanup`、`file_orphan_cleanup`、`account_expire`、`session_cleanup`

#### 数据库备份 🆕（新增表 `infra_db_backup`，RuoYi 没有）
- 备份：调用 `pg_dump -Fc` 并压缩；可选同时打包上传目录
- 记录：文件名、大小、耗时、状态、触发方式（定时 / 手动）、操作人、错误信息
- 功能：立即备份、备份列表、下载（超管 + 二次验证 + 审计）、删除、过期自动清理
- 恢复：**不提供界面一键覆盖**，只提供恢复命令说明（或「恢复到新库」），避免误操作
- 失败通知：发站内信给超级管理员
- 部署依赖：Docker 镜像需要安装与 PG 服务端版本匹配的 `postgresql-client`；备份目录挂载为 volume

### 3.5 消息中心

#### 通知公告 🆕（参考 `system_notice`）
- 标题、内容（富文本）、类型（通知 / 公告，字典）、状态、🆕 是否置顶、🆕 发布范围（全员 / 指定部门 / 指定角色）、🆕 发布时间
- 发布后推送到对象的站内信；登录后弹窗展示未读重要公告

#### 站内信 🆕（参考 `system_notify_template` / `system_notify_message`）
- 模板：编码、名称、发送人名称、内容（支持 `{param}` 占位）、类型、状态
- 消息：接收人、模板快照、内容、参数、已读状态、已读时间
- 功能：我的消息（全部 / 未读、标记已读、全部已读）、顶栏铃铛未读数、后台消息管理
- 后端统一入口：`send_notify(user_ids, template_code, params)`，供备份失败、账号即将到期等场景调用
- 实时性：一期前端轮询，后续可升级为 SSE / WebSocket

#### 邮件 ⏸ 可选（参考 `system_mail_account` / `_template` / `_log`）
- 预留与站内信相同的模板机制，有需求时再接入

### 3.6 日志审计

| 日志 | 参考表 | 内容 | 现状 |
|---|---|---|---|
| 登录日志 | `system_login_log` | 类型（登录 / 登出 / 强制下线 / 令牌过期）、账号、结果（成功 / 密码错误 / 账号锁定 / 验证码错误 / 账号停用）、IP、UA、`trace_id` | 🆕 |
| 操作日志（业务语义） | `system_operate_log` V2 | 业务模块 `type`、操作类型 `sub_type`、业务对象 `biz_id`、操作描述 `action`（如「将用户 张三 的状态改为停用」）、是否成功、扩展信息 `extra`（字段 before / after 差异）、`trace_id` | 🆕 通过装饰器或显式调用记录 |
| 接口访问日志 | `infra_api_access_log` | 请求方法 / URL / 参数 / 响应 / 耗时 / 结果码 / IP / UA / `trace_id` | 🟡 就是现有 `auditlog`，补充 IP、UA、`trace_id`，并改为异步写入 |
| 异常日志 | `infra_api_error_log` | 异常类名 / 信息 / 根因 / 堆栈 / 请求上下文 / 🆕 处理状态（未处理 / 已处理 / 已忽略）、处理人 | 🆕 全局异常处理器自动采集 |

通用功能：多条件查询、详情抽屉、导出（导出行为本身记入操作日志）、按保留天数自动清理（定时任务）

### 3.7 系统监控

- 🆕 健康检查：`/health`（存活）、`/ready`（数据库可用、磁盘可写），不需要鉴权，不写访问日志
- 🆕 服务监控页：CPU、内存、**磁盘使用率（上传和备份都依赖磁盘）**、进程信息、Python / PG 版本、应用版本、Git 提交、启动时间、数据库连接池与库大小
- 🆕 接口限流：至少覆盖登录、验证码、上传接口（进程内令牌桶）
- 生产环境关闭 Swagger，或要求登录后才能访问

### 3.8 前端通用能力

| 能力 | 说明 |
|---|---|
| 字典组件 | `<DictTag>` / `<DictSelect>` / `<DictRadio>` + `useDict` |
| 上传组件 | `<ImageUpload>` / `<FileUpload>`，对接文件管理模块 |
| 导入导出 | `<ImportDialog>`（模板下载、上传、错误报告）、导出按钮 |
| 表格增强 | 列显隐与排序（本地保存）、批量操作工具栏 |
| 消息铃铛 | 未读数、下拉列表、跳转「我的消息」 |
| 站点品牌 | 动态标题、Favicon、Logo、页脚、水印、公告横幅、维护模式页 |
| 全局搜索 | Ctrl+K 搜索菜单 |
| 新版本检测 | 部署后提示刷新页面 |
| 工作台 | 真实统计数据（用户数、在线人数、今日登录、最近操作、未读消息、最近一次备份状态） |

---

## 4. 侧边栏菜单规划

```
工作台
系统管理
├── 用户管理 / 部门管理 / 岗位管理 / 角色管理 / 菜单管理 / API 管理
├── 数据字典 / 参数配置 / 站点配置
└── 通知公告
基础设施
├── 文件管理 / 定时任务 / 数据库备份
系统监控
├── 在线用户 / 服务监控
├── 登录日志 / 操作日志 / 访问日志 / 异常日志
个人中心（顶栏下拉）
├── 个人资料 / 我的消息 / 登录设备
```

---

## 5. 模块依赖与建议分期

```mermaid
flowchart LR
    X["横切规范"] --> DICT["数据字典"]
    X --> CFG["参数配置"]
    CFG --> FILE["文件管理"]
    FILE --> SITE["站点配置"]
    CFG --> SEC["认证与安全 + 会话"]
    SEC --> LOG["日志审计"]
    X --> ORG["岗位 + 角色数据权限 + 按钮绑定 API"]
    JOB["定时任务"] --> BAK["数据库备份"]
    NOTIFY["站内信"] --> BAK
    NOTIFY --> NOTICE["通知公告"]
    LOG --> MON["系统监控"]
```

| 期 | 内容 |
|---|---|
| 第 0 期 | 现存问题修复（`dev` 后门、`SECRET_KEY` / CORS / DEBUG 默认值、写死的 `123456`、超管自我保护、过时文档） |
| 第 1 期 | 横切规范（审计字段、软删除、`status` / `sort` 统一、`trace_id`）+ 数据字典 + 参数配置 |
| 第 2 期 | 文件管理 + 站点配置 + 个人中心头像 |
| 第 3 期 | 认证与安全（会话、登出、验证码、锁定、密码策略）+ 登录日志 + 异常日志 |
| 第 4 期 | 组织与权限增强（岗位、角色数据权限、按钮绑定 API）+ 业务操作日志 |
| 第 5 期 | 站内信 + 通知公告 + 定时任务 + 数据库备份 |
| 第 6 期 | 系统监控、导入导出、前端体验项、工作台真实数据 |

> 每一期单独走「设计 → 实施计划 → 编码」流程。

---

## 6. 待决问题

1. **横切规范**：现有表一次性迁移到新规范（`is_active` → `status`、`order` → `sort`、补审计字段），还是只要求新表遵守？
2. **站点配置存储**：复用参数配置表（`category='site'` + `is_public` 标记），还是单独建一张表？
3. **数据权限的生效方式**：在 `CRUDBase` 查询层自动注入过滤条件，还是由业务代码显式调用？
4. **按钮绑定 API 之后**，现有的 `role_api` 是废弃，还是保留作为高级入口？
