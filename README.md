# Notification System

Aplicación web con backend en FastAPI y frontend en React + Vite para gestionar y enviar notificaciones por Email, SMS y Push.

## Requisitos previos

- Python 3.11+
- Node.js 18 o 20+
- Git
- Docker Desktop (opcional, solo si usas PostgreSQL)

## Instalación local

### 1. Clonar el proyecto

```bash
git clone <url-del-repositorio>
cd notification-system
```

### 2. Backend

#### 2.1 Entorno virtual

```powershell
cd backend\app
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

#### 2.2 Dependencias

```powershell
pip install --upgrade pip
pip install -r ..\requirements.txt
pip install -r requirements-dev.txt
```

#### 2.3 Variables de entorno

Copia el ejemplo y ajusta si hace falta:

```powershell
copy .env.example .env
```

Por defecto usa SQLite (`sqlite:///./app.db`). Para PostgreSQL con Docker:

```powershell
docker compose up -d
```

Y en `.env`:

```env
DATABASE_URL=postgresql://auth:auth@127.0.0.1:5433/auth
```

#### 2.4 Migraciones

Incluye tablas `users`, `refresh_tokens` y `notifications`:

```powershell
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
.\.venv\Scripts\alembic.exe upgrade head
```

#### 2.5 Iniciar el backend

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

- API: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

### 3. Frontend

#### 3.1 Dependencias

```powershell
cd ..\..\frontend\web
npm install
```

#### 3.2 Variables de entorno

```powershell
copy .env.example .env
```

#### 3.3 Iniciar el frontend

```powershell
npm run dev
```

- App: http://127.0.0.1:5173

## Flujo de la aplicación

1. **Registro** — `/auth/registro` → `POST /api/v1/users/signup`
2. **Login** — `/auth` → cookies HttpOnly (`access_token`, `refresh_token`, `csrf_token`)
3. **Panel** — `/notifications` → listar, crear, editar y eliminar notificaciones
4. **Envío** — al crear, se dispara el canal elegido (simulado) y se registra el estado
5. **Logout** — revoca refresh token y limpia cookies

## Tests

```powershell
cd backend\app
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
.\.venv\Scripts\python.exe -m pytest -q
```

## Variables de entorno

### Backend (`backend/app/.env`)

| Variable | Descripción |
|----------|-------------|
| `DATABASE_URL` | SQLite o PostgreSQL |
| `ENVIRONMENT` | `local` o `production` |
| `FRONTEND_HOST` | Origen CORS del frontend |
| `SECRET_KEY` | ≥32 bytes en producción |

### Frontend (`frontend/web/.env`)

| Variable | Descripción |
|----------|-------------|
| `VITE_API_URL` | Base de la API, p. ej. `http://127.0.0.1:8000/api/v1` |

## Detener servicios

```powershell
docker compose down
```

Usa `Ctrl+C` en las terminales del backend y frontend.

## Solución de problemas

- **Error de tablas inexistentes:** ejecuta `alembic upgrade head`.
- **CORS / cookies:** confirma `FRONTEND_HOST=http://127.0.0.1:5173` y que el frontend use la misma URL en `VITE_API_URL`.
- **403 al crear notificación:** debes estar logueado; las peticiones mutantes requieren cookie `csrf_token` + header `X-CSRF-Token` (el cliente `api.js` lo hace automáticamente).
- **Docker no arranca:** opcional si usas SQLite; verifica Docker Desktop solo para PostgreSQL.
