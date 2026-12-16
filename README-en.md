<p align="center">
  <a href="https://github.com/mizhexiaoxiao/vue-fastapi-admin">
    <img alt="Vue FastAPI Admin Logo" width="200" src="https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/logo.svg">
  </a>
</p>

<h1 align="center">vue-fastapi-admin</h1>

English | [简体中文](./README.md)

vue-fastapi-admin is a modern front-end and back-end separation development platform built with FastAPI, Vue 3.5, TypeScript, Element Plus, and Tailwind CSS v4. It incorporates RBAC (Role-Based Access Control) management, dynamic routing, and dual-token silent refresh authentication.

### Features
- **Modern Tech Stack**: The backend uses Python 3.11 and FastAPI; the frontend adopts Vue 3.5, TypeScript 6, Vite 8 (Rolldown), Element Plus 2.14, Tailwind CSS v4, Pinia 4, Vue Router 5, Vue I18n 11, and Vitest 5, managed with pnpm.
- **Design Token Gate**: All colors and typography sizes are centralized in `web/src/styles/tokens.css`, enforced by Tailwind `@theme` restrictions and the `check:tokens` static scanner for consistent light/dark theming.
- **100% Bilingual i18n Hot-Switching**: Full Chinese and English translations synchronized with Element Plus locales without page reloads.
- **Dynamic Routing**: Backend dynamic routing combined with the RBAC model allows for fine-grained control of menus and routing.
- **JWT Authentication**: User identity verification and authorization are handled through JWT, enhancing the application's security.
- **Granular Permission Control**: Implements detailed permission management including button and interface level controls, ensuring different roles and users have appropriate permissions.

### Live Demo
- URL: http://139.9.100.77:9999
- Username: admin
- Password: 123456

### Screenshots

#### Login Page
![Login Page](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/login.jpg)

#### Workbench
![Workbench](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/workbench.jpg)

#### User Management
![User Management](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/user.jpg)

#### Role Management
![Role Management](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/role.jpg)

#### Menu Management
![Menu Management](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/menu.jpg)

#### API Management
![API Management](https://github.com/mizhexiaoxiao/vue-fastapi-admin/blob/main/deploy/sample-picture/api.jpg)

### Quick Start
Please follow the instructions below for installation and configuration:

#### Method 1：dockerhub pull image

```sh
docker pull mizhexiaoxiao/vue-fastapi-admin:latest 
docker run -d --restart=always --name=vue-fastapi-admin -p 9999:80 mizhexiaoxiao/vue-fastapi-admin
```

#### Method 2: Build Image Using Dockerfile
##### Install Docker

```sh
yum install -y docker-ce
systemctl start docker
```

##### Build the Image

```sh
git clone https://github.com/mizhexiaoxiao/vue-fastapi-admin.git
cd vue-fastapi-admin
docker build --no-cache . -t vue-fastapi-admin
```

##### Start the Container

```sh
docker run -d --restart=always --name=vue-fastapi-admin -p 9999:80 vue-fastapi-admin
```

##### Access the Service

http://localhost:9999

username：admin

password：123456

### Local Setup
#### Backend
The backend service requires the following environment:
- Python 3.11

#### Method 1 (Recommended): Install Dependencies with uv
1. Install uv
```sh
pip install uv
```

2. Create and activate virtual environment
```sh
uv venv
source .venv/bin/activate  # Linux/Mac
# or
.\.venv\Scripts\activate  # Windows
```

3. Install dependencies
```sh
uv add pyproject.toml
```

4. Run database migrations and initialize default seed data
```sh
uv run alembic upgrade head
uv run python -m app.seeds.bootstrap
```

5. Start the backend service
```sh
python run.py
```

#### Method 2: Install Dependencies with Pip
1. Create a Python virtual environment:
```sh
python3 -m venv venv
source venv/bin/activate  # Linux/Mac
# or
.\venv\Scripts\activate  # Windows
```

2. Install project dependencies:
```sh
pip install -r requirements.txt
```

3. Run database migrations and initialize default seed data:
```sh
alembic upgrade head
python -m app.seeds.bootstrap
```

4. Start the backend service:
```sh
python run.py
```
The backend service is now running, and you can visit http://localhost:9999/docs to view the API documentation.

#### Frontend
The frontend project requires:
- Node.js `>= 22.12.0`
- pnpm `>= 10.0.0`

1. Navigate to the frontend project directory:
```sh
cd web
```

2. Install project dependencies:
```sh
corepack enable # or npm i -g pnpm
pnpm install
```

3. Start the frontend development server:
```sh
pnpm dev
```

4. Quality checks and production build:
```sh
pnpm check:tokens  # Design Token gate check (blocks hardcoded colors/font-sizes)
pnpm typecheck     # vue-tsc strict template type check
pnpm lint          # ESLint 10 + Design Token gate
pnpm test          # Vitest 5 unit tests
pnpm build         # Token gate + typecheck + Vite 8 production build
```

### Directory Structure Explanation

```
├── app                   // Application directory
│   ├── api               // API interface directory
│   │   └── v1            // Version 1 of the API interfaces
│   │       ├── apis      // API-related interfaces
│   │       ├── base      // Base information interfaces
│   │       ├── menus     // Menu related interfaces
│   │       ├── roles     // Role related interfaces
│   │       └── users     // User related interfaces
│   ├── controllers       // Controllers directory
│   ├── core              // Core functionality module
│   ├── log               // Log directory
│   ├── models            // Data models directory
│   ├── schemas           // Data schema/structure definitions
│   ├── settings          // Configuration settings directory
│   └── utils             // Utilities directory
├── deploy                // Deployment related directory
│   └── sample-picture    // Sample picture directory
└── web                   // Front-end web directory
    ├── public            // Public resources directory
    │   └── resource      // Public resource files
    ├── scripts           // Engineering check scripts (Design Token gate)
    ├── tests             // Vitest unit tests
    └── src               // TypeScript + Vue source directory
        ├── api           // Domain-split typed APIs & 401 single-flight refresh interceptor
        ├── assets        // Static assets (images, SVGs, preset icon list)
        ├── components    // Reusable components (crud / form / icon / page)
        ├── composables   // Composables (useCrud / usePermission)
        ├── directives    // Custom directives (v-permission)
        ├── i18n          // Vue I18n 11 locales & Element Plus locale mapping
        ├── layout        // Responsive app shell (sidebar, header, tags, KeepAlive)
        ├── router        // Vue Router 5 dynamic routes & guards
        ├── stores        // Pinia 4 Setup Stores
        ├── styles        // Design Token SSOT (tokens.css / main.css)
        ├── types         // Global and domain TypeScript definitions
        ├── utils         // Utilities (storage / auth / feedback / format)
        └── views         // Page views (login / workbench / profile / system / error-page)
```

### Visitors Count
