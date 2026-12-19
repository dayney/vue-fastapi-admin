<p align="center">
  <a href="https://github.com/mizhexiaoxiao/vue-fastapi-admin">
    <img alt="Vue FastAPI Admin Logo" width="200" src="https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/logo.svg">
  </a>
</p>

<h1 align="center">vue-fastapi-admin</h1>

[English](./README-en.md) | 简体中文

基于 FastAPI + Vue 3.5 + TypeScript + Element Plus + Tailwind CSS v4 的现代化前后端分离开发平台，融合了 RBAC 权限管理、动态路由和双 Token 无感刷新鉴权，助力中小型应用快速搭建，也可用于学习参考。

### 特性
- **最新现代技术栈**：后端基于 Python 3.11 + FastAPI 高性能异步框架；前端采用 Vue 3.5 + TypeScript 6 + Vite 8 (Rolldown) + Element Plus 2.14 + Tailwind CSS v4 + Pinia 4 + Vue Router 5 + Vue I18n 11 + Vitest 5，并使用 pnpm 管理依赖。
- **Design Token 三层硬门禁**：全站色彩与字号统一收口于 `web/src/styles/tokens.css`，通过 Tailwind `@theme` 禁用默认色板字号与 `check:tokens` 静态扫描卡口，强制浅/暗双模式与品牌主色一致性。
- **100% 中英文双语热切换**：覆盖全部菜单、组件与系统管理页面文案，与 Element Plus 语言包响应式联动，无需整页刷新即可热切换语言。
- **动态路由**：后端动态路由，结合 RBAC（Role-Based Access Control）权限模型，提供精细的菜单路由控制。
- **JWT鉴权**：使用 JSON Web Token（JWT）进行身份验证和授权，增强应用的安全性。
- **细粒度权限控制**：实现按钮和接口级别的权限控制，确保不同用户或角色在界面操作和接口访问时具有不同的权限限制。

### 在线预览
- [http://47.111.145.81:3000](http://47.111.145.81:3000)
- username: admin
- password: 123456

### 登录页

![image](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/login.jpg)
### 工作台

![image](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/workbench.jpg)

### 用户管理

![image](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/user.jpg)
### 角色管理

![image](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/role.jpg)

### 菜单管理

![image](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/menu.jpg)

### API管理

![image](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/api.jpg)

### 快速开始（Docker Compose 生产编排）

项目采用标准 **3 容器解耦编排**（`postgres:16-alpine` + 非 root `backend` + `nginx` 前端静态与反代），单容器单进程、支持优雅停机、在线 `pg_dump` 备份与数据卷持久化。

1. **准备环境变量文件**

```sh
cp .env.docker.example .env.docker
```

按需编辑 `.env.docker`，务必修改以下必填安全项（可通过 `openssl rand -hex 32` 生成强随机密钥）：
- `POSTGRES_PASSWORD`：PostgreSQL 数据库强密码
- `SECRET_KEY`：JWT 与应用签名密钥（生产模式 `DEBUG=false` 下长度至少 32 位，拒绝使用默认值或占位符）
- `INITIAL_ADMIN_PASSWORD`：首次建库初始化超级管理员 `admin` 的密码（若留空，系统会随机生成 12 位强密码并输出到后端启动日志，不再使用弱口令 `123456`）

2. **一键构建、启动与健康就绪**

```sh
./deploy/deploy.sh
# 或使用 Makefile：
make docker-up
```

3. **执行全链路冒烟验收**

```sh
./deploy/smoke-test.sh
# 或：
make docker-smoke
```

4. **访问入口**
- 前端页面：http://localhost:8080 （端口由 `.env.docker` 中 `WEB_PORT` 控制）
- 存活探针：http://localhost:8080/health
- 就绪探针：http://localhost:8080/ready
- 账号：`admin`（密码以 `.env.docker` 中 `INITIAL_ADMIN_PASSWORD` 为准；未配置时请查看 `docker compose --env-file .env.docker logs backend` 中的初始随机密码提示）

5. **常用运维命令**

```sh
make docker-logs   # 实时查看容器日志
make docker-down   # 停止并移除容器（保留数据库与上传/备份命名卷）
make docker-build  # 仅重新构建前后端镜像
```

### 本地启动
#### 后端
启动项目需要以下环境：
- Python 3.11

#### 方法一（推荐）：使用 uv 安装依赖
1. 安装 uv
```sh
pip install uv
```

2. 创建并激活虚拟环境
```sh
uv venv
source .venv/bin/activate  # Linux/Mac
# 或
.\.venv\Scripts\activate  # Windows
```

3. 安装依赖
```sh
uv add pyproject.toml
```

4. 初始化数据库结构与默认种子数据
```sh
uv run alembic upgrade head
uv run python -m app.seeds.bootstrap
```

5. 启动服务
```sh
python run.py
```

#### 方法二：使用 Pip 安装依赖
1. 创建虚拟环境
```sh
python3 -m venv venv
```

2. 激活虚拟环境
```sh
source venv/bin/activate  # Linux/Mac
# 或
.\venv\Scripts\activate  # Windows
```

3. 安装依赖
```sh
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

4. 初始化数据库结构与默认种子数据
```sh
alembic upgrade head
python -m app.seeds.bootstrap
```

5. 启动服务
```sh
python run.py
```

服务现在应该正在运行，访问 http://localhost:9999/docs 查看API文档

##### 种子数据初始化说明与 CLI 实测
应用启动（`lifespan`）保持数据库只读，不再自动写入初始数据；首次建库后需显式执行一次种子引导命令（也可使用 `make seed`）：

```sh
uv run python -m app.seeds.bootstrap
```

- **幂等与并发安全**：内部通过 PostgreSQL 事务级咨询锁（`pg_advisory_xact_lock`）串行化引导流程，并采用整表判空门禁——仅在 `user` / `menu` / `api` / `role` 表为空时写入默认超级管理员、系统菜单与按钮/页签控件、接口权限和默认角色；已有数据时自动跳过，避免并发启动竞态或已删除菜单在重启后被重新插回。
- **CLI 实测输出示例**（数据库已存在数据时重复执行）：

```sh
$ uv run python -m app.seeds.bootstrap
2026-12-16 17:06:37.714 | INFO     | __main__:_run_cli:121 - 种子数据引导完成 -> 超级管理员: 已存在，跳过，系统菜单与控件: 已存在，跳过，接口权限: 已存在，跳过，默认角色: 已存在，跳过
```

#### 前端
启动项目需要以下环境：
- Node.js `>= 22.12.0`
- pnpm `>= 10.0.0`

1. 进入前端目录
```sh
cd web
```

2. 安装依赖
```sh
corepack enable # 或 npm i -g pnpm
pnpm install
```

3. 启动开发服务器
```sh
pnpm dev
```

4. 质量门禁与构建校验
```sh
pnpm check:tokens  # Design Token 硬门禁扫描（禁止页面内硬编码色值与字号）
pnpm typecheck     # vue-tsc 严格模板类型检查
pnpm lint          # ESLint 10 + Design Token 门禁
pnpm test          # Vitest 5 单元测试
pnpm build         # 门禁 + 类型检查 + Vite 8 生产构建
```

### 目录说明

```
├── app                   // 应用程序目录
│   ├── api               // API接口目录
│   │   └── v1            // 版本1的API接口
│   │       ├── apis      // API相关接口
│   │       ├── base      // 基础信息接口
│   │       ├── menus     // 菜单相关接口
│   │       ├── roles     // 角色相关接口
│   │       └── users     // 用户相关接口
│   ├── controllers       // 控制器目录
│   ├── core              // 核心功能模块
│   ├── log               // 日志目录
│   ├── models            // 数据模型目录
│   ├── schemas           // 数据模式/结构定义
│   ├── settings          // 配置设置目录
│   └── utils             // 工具类目录
├── deploy                // 部署相关目录
│   └── sample-picture    // 示例图片目录
└── web                   // 前端网页目录
    ├── public            // 公共资源目录
    │   └── resource      // 公共资源文件
    ├── scripts           // 工程校验脚本（Design Token 门禁）
    ├── tests             // Vitest 单元测试
    └── src               // TypeScript + Vue 源代码目录
        ├── api           // 分领域强类型 API 与 401 单飞刷新拦截器
        ├── assets        // 静态资源目录（图片、SVG、预设图标）
        ├── components    // 公共组件（crud / form / icon / page）
        ├── composables   // 组合式逻辑（useCrud / usePermission）
        ├── directives    // 自定义指令（v-permission）
        ├── i18n          // Vue I18n 11 全量双语词条与 Element Plus Locale 映射
        ├── layout        // 响应式布局外壳（侧栏、顶栏、多页签、KeepAlive）
        ├── router        // Vue Router 5 动态路由与三段守卫
        ├── stores        // Pinia 4 Setup Stores
        ├── styles        // Design Token 单一真相源（tokens.css / main.css）
        ├── types         // 全局与业务领域 TS 类型声明
        ├── utils         // 工具集（storage / auth / feedback / format）
        └── views         // 视图/页面目录（login / workbench / profile / system / error-page）
```


