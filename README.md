# Notification System

Aplicación web con backend en FastAPI y frontend en React + Vite.

## Requisitos previos

- Python 3.11+
- Node.js 18 o 20+
- Docker Desktop
- Git

## Instalación local

### 1. Clonar el proyecto

```bash
git clone <url-del-repositorio>
cd notification-system
```

### 2. Backend

#### 2.1 Crear y activar el entorno virtual

En PowerShell:

```powershell
cd backend\app
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

#### 2.2 Instalar dependencias

```powershell
pip install --upgrade pip
pip install -r requirements.txt
```

Si el entorno no tiene algunas librerías adicionales, puedes instalar también:

```powershell
pip install fastapi uvicorn sqlalchemy pydantic pydantic-settings python-multipart PyJWT pwdlib bcrypt argon2-cffi psycopg2-binary alembic
```

#### 2.3 Levantar la base de datos

```powershell
docker compose up -d
```

#### 2.4 Aplicar migraciones

```powershell
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
.\.venv\Scripts\alembic.exe upgrade head
```

#### 2.5 Iniciar el backend

```powershell
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

El backend quedará disponible en:

- http://127.0.0.1:8000/docs

### 3. Frontend

#### 3.1 Instalar dependencias

```powershell
cd ..\..\frontend\web
npm install
```

#### 3.2 Iniciar el frontend

```powershell
npm run dev
```

El frontend quedará disponible en:

- http://127.0.0.1:5173

## Variables de entorno

Si necesitas usar PostgreSQL explícitamente, crea un archivo `.env` dentro de `backend/app` con algo como:

```env
DATABASE_URL=postgresql://auth:auth@127.0.0.1:5433/auth
```

## Detener servicios

```powershell
docker compose down
```

Para detener el backend o el frontend, usa `Ctrl+C` en las terminales donde estén corriendo.

## Solución de problemas

- Si Docker no inicia los contenedores, verifica que Docker Desktop esté ejecutándose.
- Si el backend falla al arrancar, revisa que la base de datos esté levantada y que la variable `DATABASE_URL` sea correcta.
- Si el frontend no carga, confirma que Vite esté corriendo en el puerto 5173.
