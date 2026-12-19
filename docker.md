# Vue FastAPI Admin 傻瓜式 Docker 部署与运维手册

> **先回答最关键的问题**：之前这里那 5 行命令**不足以独立完成生产部署**——它只是日常速查便签，缺少前置环境安装、随机强密钥自动生成、防火墙与 HTTPS 域名配置、发版更新、备份恢复和故障排查。
>
> 本文是一份**从零到上线、照着复制粘贴即可完成**的完整操作手册。所有命令与路径均已与仓库当前文件（`compose.yaml`、`.env.docker.example`、`deploy/*.sh`、`Makefile`）严格对齐。

---

## 一、一眼看懂架构与 2 条铁律

本项目采用标准 **3 容器解耦编排**，只需对外暴露 1 个 Web 端口：

```text
浏览器 / 域名 HTTPS
        │
        ▼
┌────────────────────────────────────────────────────────┐
│  web (nginx:1.27-alpine)  —— 唯一对外端口: WEB_PORT    │
│  托管前端静态文件，反代 /api/、/health、/ready         │
└──────────────────────────┬─────────────────────────────┘
                           │ 内网 app_net
                           ▼
┌────────────────────────────────────────────────────────┐
│  backend (FastAPI + uvicorn --workers 1, 非 root 用户) │
│  挂载命名卷 app_data → /opt/vue-fastapi-admin/data     │
│  （保存上传文件 data/uploads 与备份 data/backups）      │
└──────────────────────────┬─────────────────────────────┘
                           │ 内网 app_net
                           ▼
┌────────────────────────────────────────────────────────┐
│  db (postgres:16-alpine)                               │
│  挂载命名卷 pg_data → /var/lib/postgresql/data         │
└────────────────────────────────────────────────────────┘
```

### ⚠️ 两条铁律红线（千万记住）

1. **严禁在 Docker Desktop 的 Images 页面单独点 `▶` 启动镜像**：前后端与数据库必须通过 `deploy.sh` 或 `docker compose` 整体拉起，单独点镜像启动会缺少环境变量与内网 DNS，必然报错退出。
2. **生产环境严禁误敲 `docker compose down -v`**：加了 `-v` 参数会**永久删除** `pg_data`（数据库）和 `app_data`（上传文件与备份）两个数据卷！日常停服只用不带 `-v` 的 `down`。

---

## 二、从零部署（照着做 5 步搞定）

### 第 1 步：准备环境

#### 场景 A：全新 Ubuntu / Debian 云服务器（直接复制执行）

```bash
# 安装基础工具（不强依赖 make，精简系统直接用 ./deploy/deploy.sh 即可）
sudo apt-get update && sudo apt-get install -y git curl openssl ca-certificates

# 安装官方 Docker Engine 与 Docker Compose v2 插件
curl -fsSL https://get.docker.com | sudo sh

# 将当前用户加入 docker 组（执行后建议重新 SSH 登录一次生效）
sudo usermod -aG docker "$USER"
```

#### 场景 B：本机 macOS

打开 **Docker Desktop** 应用，等左下角状态变为绿色 **Running** 即可。

#### 自检（看到版本号且无报错即通过）

```bash
docker --version && docker compose version && docker info --format 'OK: {{.ServerVersion}} ({{.OSType}}/{{.Architecture}})'
```

> 若提示 `permission denied while trying to connect to the Docker daemon socket`，说明刚加完 `docker` 组还没重新登录终端，退出重连 SSH 即可（或临时加 `sudo`）。

---

### 第 2 步：拉取项目代码

```bash
git clone git@github.com:dayney/vue-fastapi-admin.git
cd vue-fastapi-admin
```

> 如果服务器上没有配置 GitHub SSH Key，请改用 HTTPS 地址或提前上传项目压缩包后解压并 `cd vue-fastapi-admin`。

---

### 第 3 步：一键生成 `.env.docker` 生产配置

直接复制整段命令执行，会自动复制模板并写入**随机强数据库密码**与**64 位随机应用密钥**：

```bash
cp .env.docker.example .env.docker
PG_PWD="$(openssl rand -hex 16)"
APP_SEC="$(openssl rand -hex 32)"
python3 - .env.docker "$PG_PWD" "$APP_SEC" <<'PY'
import sys
path, pg_pwd, app_sec = sys.argv[1:4]
lines = []
with open(path, "r", encoding="utf-8") as f:
    for line in f:
        if line.startswith("POSTGRES_PASSWORD="):
            lines.append(f"POSTGRES_PASSWORD={pg_pwd}\n")
        elif line.startswith("SECRET_KEY="):
            lines.append(f"SECRET_KEY={app_sec}\n")
        else:
            lines.append(line)
with open(path, "w", encoding="utf-8") as f:
    f.writelines(lines)
PY
chmod 600 .env.docker
```

> 如果服务器没装 `python3`，也可以手动执行 `openssl rand -hex 32` 后编辑 `.env.docker`（`nano .env.docker` 或 `vim .env.docker`）。

**强烈建议**顺手改一下 `.env.docker` 里的 `INITIAL_ADMIN_PASSWORD`（不要一直用模板示例密码 `Admin@2026!ChangeMe`），改完再进入下一步。

#### 核心环境变量速查表

| 变量名 | 是否必填 | 默认/示例 | 说明 |
| :--- | :--- | :--- | :--- |
| `WEB_PORT` | 否 | `8080` | 宿主机对外访问端口（若要直接走 80 或接 Caddy/Nginx 反代可按需调整） |
| `POSTGRES_PASSWORD` | **必填** | 随机生成 | PostgreSQL 16 数据库强密码（**不能**保留 `change-me-strong-pg-password`） |
| `SECRET_KEY` | **必填** | 随机生成 | JWT 签名密钥。生产模式（`DEBUG=false`）下长度 **必须 >= 32 位** 且不能是默认值/占位符，否则启动脚本 Fail-Fast 直接拒绝启动 |
| `INITIAL_ADMIN_PASSWORD` | 建议填写 | 示例值 | 首次建库初始化超管 `admin` 的密码。**若留空**，系统自动生成 12 位随机密码并打印到后端日志（不会再使用旧弱口令 `123456`） |
| `DEBUG` | 否 | `false` | 生产环境必须保持 `false` |
| `ENABLE_DOCS` | 否 | `false` | 生产环境建议 `false`（关闭 `/docs` 与 `/openapi.json`） |
| `RUN_MIGRATIONS` | 否 | `true` | 后端启动前自动执行 `alembic upgrade head` |
| `RUN_SEED` | 否 | `true` | 后端启动前自动执行幂等种子引导（仅空表写入，已有数据自动跳过） |
| `SEED_SYNC_SYSTEM` | 否 | `false` | 升级发版且新增了系统菜单/API/字典/内置任务时可临时设为 `true`，或发版后手动执行同步命令 |

> `.env.docker` 已被 `.gitignore` 忽略，**永远不要**把它提交到 Git 仓库。

---

### 第 4 步：一键构建并启动服务

```bash
chmod +x deploy/*.sh
./deploy/deploy.sh
```

> 若已安装 `make`，也等价于执行 `make docker-up`。

- **耗时说明**：首次运行需拉取基础镜像与依赖，约 **3–6 分钟**；后续代码改动重建通常只需 **10–30 秒**。
- **成功标志**：终端最后打印如下表格，且 `db`、`backend`、`web` 三个服务状态全部为 **`(healthy)`**：

```text
NAME                          IMAGE                       STATUS
vue-fastapi-admin-backend-1   vue-fastapi-admin-backend   Up ... (healthy)
vue-fastapi-admin-db-1        postgres:16-alpine          Up ... (healthy)
vue-fastapi-admin-web-1       vue-fastapi-admin-web       Up ... (healthy)
```

---

### 第 5 步：一键验收与登录访问

执行全链路自动化冒烟测试脚本（共 9 项校验）：

```bash
./deploy/smoke-test.sh
# 等价于 make docker-smoke
```

看到 **`==> 全部 9 项冒烟验收通过！`** 即说明前后端联通、鉴权透传、在线 `pg_dump` 备份、重启优雅停机与数据持久化**全部正常**。

> 注意：该脚本会使用 `.env.docker` 里的 `INITIAL_ADMIN_PASSWORD` 登录 `admin`，并实际触发一次在线数据库备份验证落盘，还会重启一次 `backend` 测试持久化。如果你后来改了 `admin` 密码，请同步更新测试或仅用浏览器访问检查 `/health`、`/ready`。

#### 访问地址与登录方式

- **管理后台**：`http://<服务器IP或localhost>:8080`
- **存活探针**：`http://<服务器IP或localhost>:8080/health`（应返回 `"status":"ok"`）
- **就绪探针**：`http://<服务器IP或localhost>:8080/ready`（应返回 `"status":"ready"`）
- **默认账号**：`admin`
- **初始密码**：`.env.docker` 中设置的 `INITIAL_ADMIN_PASSWORD`。如果你留空了，执行下面命令从日志查看随机生成的密码：

```bash
docker compose --env-file .env.docker logs backend | grep "随机初始密码"
```

> **安全提醒**：首次登录后台后请立刻修改 `admin` 密码。

---

## 三、云服务器正式上线必做（防火墙 + 域名 HTTPS）

1. **云厂商安全组 / 防火墙**：
   - 仅测试阶段：放行 TCP `8080`（或你的 `WEB_PORT`）。
   - 正式域名上线：仅放行 TCP `80` 和 `443`，**不需要**对公网暴露 `8080` 或 `5432`。
2. **绑定域名并自动开启 HTTPS（两种方式任选其一）**：

#### 方式 A：Caddy（最省心，自动申请与续期免费 SSL 证书）

将下面配置写入 `/etc/caddy/Caddyfile`（把 `admin.example.com` 换成你的真实域名，并确保 DNS A 记录已指向服务器 IP）：

```caddyfile
admin.example.com {
    request_body {
        max_size 50MB
    }
    reverse_proxy 127.0.0.1:8080
}
```

重载生效：`sudo systemctl reload caddy`

#### 方式 B：宿主机 Nginx 反代

```nginx
server {
    listen 80;
    server_name admin.example.com;
    # HTTPS 证书配置完成后可改为 301 跳转 https://$host$request_uri

    client_max_body_size 50m;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;
        proxy_set_header Host $http_host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

> 建议：正式接入反代后，可把 `compose.yaml` 中 `web` 服务的端口映射收紧为 `127.0.0.1:${WEB_PORT:-8080}:80`，避免绕过 HTTPS 直接访问 8080。

---

## 四、日常运维操作速查

> 如果没装 `make`，把下面的 `make ...` 换成对应 `docker compose --env-file .env.docker ...` 命令即可。

### 1. 代码更新发版

```bash
# 1) 建议先在后台【数据库备份】页面点一次手动备份，或命令行确认备份
# 2) 拉取最新代码
git pull

# 3) 一键重建、迁移并滚动更新（自动等待 healthy）
./deploy/deploy.sh

# 4)（可选）如果本次版本新增了系统菜单、API 权限、字典、参数或内置任务，执行一次增量同步：
docker compose --env-file .env.docker exec backend python -m app.seeds.bootstrap --sync-system
```

### 2. 局部更新 / 启停 / 看日志

```bash
# 仅重新构建并更新前端 web 容器（改了 web/ 代码时最常用，仅需十几秒）
docker compose --env-file .env.docker up -d --build --wait web

# 仅重启后端（优雅停机并触发 lifespan 清理）
docker compose --env-file .env.docker restart backend

# 查看全部容器状态
docker compose --env-file .env.docker ps

# 实时跟踪日志（加 backend / web / db 可只看某个服务）
docker compose --env-file .env.docker logs -f --tail=100
# 等价于 make docker-logs

# 停止并移除容器（安全！数据库 pg_data 和上传/备份 app_data 卷会完整保留）
docker compose --env-file .env.docker down
# 等价于 make docker-down

# 不重新构建直接恢复启动
docker compose --env-file .env.docker up -d --wait
```

### 3. 备份导出到宿主机 & 灾难恢复

在后台「数据库备份」点击备份（或定时任务触发）后，文件保存在容器内 `/opt/vue-fastapi-admin/data/backups/`（对应命名卷 `app_data`）。

```bash
# 列出容器内已生成的备份文件
docker compose --env-file .env.docker exec backend ls -lh data/backups/

# 把指定备份文件拷出到宿主机当前目录（异地留存更安全）
docker compose --env-file .env.docker cp backend:/opt/vue-fastapi-admin/data/backups/<文件名>.dump ./
```

**从 `.dump` 备份恢复数据库**（请务必先确认目标数据库名与备份文件，操作前建议再备份一次当前库）：

```bash
# 1) 将宿主机上的 .dump 文件放回 db 容器临时目录
docker compose --env-file .env.docker cp ./<文件名>.dump db:/tmp/restore.dump

# 2) 读取 .env.docker 中的库名和用户并执行恢复（--clean 会先清理旧对象）
docker compose --env-file .env.docker exec db sh -c \
  'pg_restore --clean --if-exists --no-owner -U "$POSTGRES_USER" -d "$POSTGRES_DB" /tmp/restore.dump && rm -f /tmp/restore.dump'

# 3) 重启后端使缓存刷新
docker compose --env-file .env.docker restart backend
```

> 若备份包含上传目录（`.tar.gz` 归档），解压后将里面的 `uploads/` 目录内容拷回 `backend:/opt/vue-fastapi-admin/data/uploads/` 即可。

---

## 五、常见报错排查表

| 现象 / 报错 | 原因 | 解决方法 |
| :--- | :--- | :--- |
| `Docker 守护进程未运行` | Docker Desktop 未打开或 Linux `dockerd` 未启动 | macOS 打开 Docker Desktop；Linux 执行 `sudo systemctl start docker` |
| `检测到默认或示例占位符 SECRET_KEY，拒绝启动` | `.env.docker` 里的 `SECRET_KEY` 没改或长度 `< 32` | 用 `openssl rand -hex 32` 重新生成并填入 `.env.docker` 后重跑 `./deploy/deploy.sh` |
| `POSTGRES_PASSWORD 未设置或仍为示例占位符` | `.env.docker` 没填数据库强密码 | 重新执行「第 3 步」的自动生成命令或手动修改 `POSTGRES_PASSWORD` |
| `port is already allocated` / 绑定 `8080` 失败 | 宿主机 `8080` 端口已被其他程序占用 | 编辑 `.env.docker` 把 `WEB_PORT=8080` 改为 `8090` 等空闲端口后重跑 `./deploy/deploy.sh` |
| 云服务器本地 `curl 127.0.0.1:8080` 正常，外网打不开 | 云厂商安全组或系统 `ufw` 未放行对应端口 | 在云控制台安全组放行 `8080`（或正式上线放行 `80`/`443` 接 HTTPS 反代） |
| 忘记 `admin` 密码 | 初次部署时未指定或改完忘了 | 查看首次日志 `logs backend \| grep 随机初始密码`；或进 `backend` 容器通过 `python` 脚本重置对应用户密码 |
| 修改了 `.env.docker` 但不生效 | `restart` 不会重新注入环境变量 | 必须执行 `docker compose --env-file .env.docker up -d --wait` 重建受影响容器 |
| 出现 `server version mismatch` 备份报错 | 客户端 `pg_dump` 主版本低于 PG 服务端 | 本项目镜像已锁定 `postgresql-client-16` 与 `postgres:16-alpine` 对齐；如外接更高版本云 PG，需同步升级 [Dockerfile](Dockerfile) 中客户端主版本 |

---

## 六、相关文件索引

- 编排定义：[compose.yaml](compose.yaml)
- 环境变量模板：[.env.docker.example](.env.docker.example)
- 后端镜像 / 启动脚本：[Dockerfile](Dockerfile)、[deploy/entrypoint.sh](deploy/entrypoint.sh)
- 前端镜像 / Nginx 配置：[deploy/Dockerfile.web](deploy/Dockerfile.web)、[deploy/web.conf](deploy/web.conf)
- 一键部署 / 验收脚本：[deploy/deploy.sh](deploy/deploy.sh)、[deploy/smoke-test.sh](deploy/smoke-test.sh)
- 快捷命令封装：[Makefile](Makefile)
