# Notification System

Aplicación web para que usuarios autenticados gestionen y envíen notificaciones por **Email**, **SMS** y **Push Notification**. El backend expone una API REST en FastAPI; el frontend es una SPA en React + Vite.

---

## Requisitos previos

| Herramienta | Versión |
|-------------|---------|
| Python | 3.11+ |
| Node.js | 18 o 20+ |
| Git | cualquier versión reciente |
| Docker Desktop | opcional (solo si usas PostgreSQL) |

---

## Instalación

### 1. Clonar el repositorio

```bash
git clone <url-del-repositorio>
cd notification-system
```

### 2. Backend

```powershell
cd backend\app

# Entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Dependencias
pip install --upgrade pip
pip install -r ..\requirements.txt
pip install -r requirements-dev.txt

# Variables de entorno
copy .env.example .env
```

Contenido mínimo de `backend/app/.env`:

```env
DATABASE_URL=sqlite:///./app.db
ENVIRONMENT=local
FRONTEND_HOST=http://127.0.0.1:5173
SECRET_KEY=local-dev-secret-key-32-bytes-min!!
```

**PostgreSQL + n8n + Kafka (opcional):**

```powershell
docker compose up -d
```

| Servicio | URL / puerto |
|----------|----------------|
| PostgreSQL | `127.0.0.1:5433` |
| Redpanda (Kafka) | `127.0.0.1:19092` (desde el host) |
| Redpanda Console | http://127.0.0.1:8080 |
| n8n | http://127.0.0.1:5678 |
| notification-worker | contenedor (consume `notifications.created`) |

Para levantar solo la pila Kafka + worker:

```powershell
docker compose up -d auth-db redpanda redpanda-console notification-worker
```

Workflows exportables en [`n8n/workflows/`](../n8n/workflows/) — ver [`n8n/README.md`](../n8n/README.md).

Desde contenedores n8n, el backend en el host se alcanza como `http://host.docker.internal:8000`.

Y en `.env`:

```env
DATABASE_URL=postgresql://auth:auth@127.0.0.1:5433/auth
```

**Migraciones de base de datos:**

```powershell
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
.\.venv\Scripts\alembic.exe upgrade head
```

### 3. Frontend

```powershell
cd ..\..\frontend\web

npm install
copy .env.example .env
```

Contenido de `frontend/web/.env`:

```env
VITE_API_URL=http://127.0.0.1:8000/api/v1
```

---

## Ejecución

Abre **dos terminales** (backend y frontend).

### Terminal 1 — Backend

```powershell
cd backend\app
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

| Recurso | URL |
|---------|-----|
| API (OpenAPI) | http://127.0.0.1:8000/docs |
| Health check | http://127.0.0.1:8000/health |

**Modo Kafka (dispatch asíncrono):** con Redpanda y el worker en Docker, arranca el API publicando eventos en lugar de despachar en la misma request:

```powershell
$env:KAFKA_ENABLED="true"
$env:KAFKA_BOOTSTRAP_SERVERS="localhost:19092"
$env:DATABASE_URL="postgresql://auth:auth@127.0.0.1:5433/auth"
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

`POST /notifications` devuelve **202 Accepted** con `status=pending`; el worker procesa el evento y actualiza a `sent`/`failed`. Consulta el estado con `GET /notifications/{id}`.

Sin `KAFKA_ENABLED` (default), el dispatch sigue siendo **síncrono** (200 + estado final en la respuesta).

### Terminal 2 — Frontend

```powershell
cd frontend\web
npm run dev
```

| Recurso | URL |
|---------|-----|
| Aplicación web | http://127.0.0.1:5173 |

### Flujo manual en el navegador

1. Ir a http://127.0.0.1:5173/auth/registro y crear una cuenta.
2. Iniciar sesión en http://127.0.0.1:5173/auth.
3. En el panel de notificaciones, crear una notificación eligiendo canal (Email / SMS / Push).
4. Verificar estado de envío (`Enviada` / `Fallida`) en la lista.
5. Editar o eliminar notificaciones propias; cerrar sesión cuando termines.

### Tests automatizados (backend)

```powershell
cd backend\app
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
.\.venv\Scripts\python.exe -m pytest -q
```

### Build de producción (frontend)

```powershell
cd frontend\web
npm run build
npm run preview
```

### Detener servicios

- Backend y frontend: `Ctrl+C` en cada terminal.
- PostgreSQL y n8n (si aplica): `docker compose down` desde `backend/app`.

---

## Decisiones técnicas

### Arquitectura general

- **Monorepo** con backend (`backend/app`) y frontend (`frontend/web`) desacoplados.
- Comunicación vía API REST JSON en `/api/v1`.
- El frontend no almacena tokens en `localStorage`; la sesión vive en cookies del navegador.

```mermaid
flowchart TB
    subgraph frontend [Frontend React]
        UI[NotificationsPage]
    end

    subgraph n8nLayer [n8n Operacional]
        WH[dispatch_notification]
        CRON1[scheduled_dispatcher]
        CRON2[delivery_monitor]
        RETRY[retry_exponential_backoff]
    end

    subgraph backend [FastAPI Backend]
        API["REST /api/v1"]
        CRUD[crud Repository]
        SENDER[notification_sender]
        GRAPH[LangGraph ChainOfResponsibility]
        REGISTRY[CHANNEL_AGENTS Registry]
        AGENTS[Strategy Email SMS Push]
        MCP[MCP Tools]
    end

    subgraph storage [Persistencia]
        DB[(PostgreSQL SQLite)]
    end

    UI --> API
    WH --> API
    CRON1 --> API
    CRON2 --> API
    RETRY --> API
    API --> CRUD
    API --> SENDER
    SENDER --> GRAPH
    GRAPH --> REGISTRY
    REGISTRY --> AGENTS
    GRAPH --> MCP
    MCP --> CRUD
    CRUD --> DB
```

| Capa | Rol |
|------|-----|
| **Frontend** | UI de usuario; crea y consulta notificaciones vía API |
| **n8n** | Orquestación operacional: webhooks, cron, retry con backoff, alertas |
| **FastAPI + LangGraph** | Lógica de negocio y pipeline de envío por canal |
| **crud + BD** | Repository funcional; persistencia de notificaciones y deliveries |

### Justificación arquitectónica (evaluador)

Decisiones que sustentan el diseño del sistema:

| Componente | Justificación |
|------------|---------------|
| **LangGraph como orquestador** | Permite trazar el flujo completo de cada notificación como un **grafo de estado**, con nodos reutilizables (`route_channel`, `rag_enrich_content`, `execute_channel_agent`, `persist_log`, `return_result`) y extensión sin reescribir el pipeline. |
| **Agentes independientes por canal** | Cumple el **Open/Closed Principle**: abierto a extensión (nuevo agente + entrada en `CHANNEL_AGENTS`), cerrado a modificación (el grafo y los nodos no ramifican por `ChannelType`). |
| **MCP Server** | Separa las **herramientas de contexto** (`get_user_profile`, `validate_channel_config`, `log_notification`, `get_channel_history`) del agente ejecutor; facilita testing con cliente in-process y reutilización entre nodos y agentes. |
| **RAG** | Añade inteligencia en la **generación de templates** (embeddings + LLM) sin hardcodear contenido por canal; solo enriquece inputs genéricos cuando `RAG_ENABLED=true`. |
| **n8n** | Externaliza la lógica de **retry con backoff**, **scheduling** (`scheduled_dispatcher`) y **monitoreo de fallos** fuera del dominio de negocio; el backend expone API (`/due`, `/dispatch`, filtro `status`) y LangGraph se mantiene enfocado en el envío. |

### Backend

| Decisión | Motivo |
|----------|--------|
| **FastAPI** | Tipado, validación con Pydantic, documentación OpenAPI automática. |
| **SQLAlchemy 2.0** (ORM declarativo) | Modelos tipados con `Mapped`, migraciones con Alembic, compatible con SQLite y PostgreSQL. |
| **SQLite por defecto** | Arranque rápido en desarrollo sin Docker; PostgreSQL disponible para entornos más cercanos a producción. |
| **Autenticación con cookies HttpOnly** | Evita exponer JWT en JavaScript (mitiga robo por XSS). Se emiten `access_token` (corto) y `refresh_token` (largo). |
| **Rotación de refresh tokens** | Cada refresh invalida el token anterior; reutilización de un token revocado revoca toda la sesión del usuario. |
| **CSRF doble-submit** | Cookie `csrf_token` legible por JS + header `X-CSRF-Token` en POST/PATCH/DELETE; rutas públicas (`signup`, `login`) exentas. |
| **Agentes + LangGraph para canales** | Pipeline de 5 nodos (`route_channel → rag_enrich_content → execute_channel_agent → persist_log → return_result`); cada canal es un agente (`EmailAgent`, `SMSAgent`, `PushAgent`) registrado en `CHANNEL_AGENTS`. Agregar un canal nuevo no modifica el grafo ni la lógica existente. |
| **MCP Server (contexto)** | Herramientas `get_user_profile`, `validate_channel_config`, `log_notification`, `get_channel_history` consumidas por nodos y agentes vía `InProcessMCPClient`. |
| **RAG (templates dinámicos)** | Contenido genérico se enriquece con embeddings en pgvector + LLM; requiere PostgreSQL + `OPENAI_API_KEY` para búsqueda vectorial completa. |
| **Rate limiting por canal** | `route_channel` consulta historial MCP y bloquea envíos tras superar `RATE_LIMIT_MAX_RETRIES` fallos en la ventana configurada. |
| **Envío simulado + log** | No hay integración real con SMTP/Twilio/FCM; cada envío persiste un registro en `notification_deliveries` con pasos y errores. |
| **Schemas Pydantic junto a modelos ORM** | Convención del proyecto: DTOs (`NotificationCreate`, `UserPublic`, etc.) en `models/`, no en capa separada. |

#### Envío de notificaciones (Agent + LangGraph + MCP + RAG)

```
POST /notifications/
  → notification_sender.send_notification_async()
  → NotificationGraph (LangGraph)
      route_channel → rag_enrich_content → execute_channel_agent → persist_log → return_result
  → MCP tools (perfil, config, historial, log)
  → registry[channel].run()  (validate → send → log)
  → indexación RAG post-envío (si RAG_ENABLED)
```

#### MCP Server — herramientas de contexto

| Tool | Uso |
|------|-----|
| `get_user_profile` | Personalización del contenido |
| `validate_channel_config` | Verifica canal habilitado para el usuario |
| `log_notification` | Persiste resultado en `notification_deliveries` |
| `get_channel_history` | Historial para rate limiting y retry |

Cliente in-process: `services/mcp/client.py` (`create_mcp_client`). Servidor stdio opcional: `python -m app.services.mcp.server`.

#### RAG — templates dinámicos

- Detecta título/contenido genérico (`services/rag/generic.py`).
- Recupera templates similares desde `notification_embeddings` (pgvector en PostgreSQL).
- Genera contenido final con LLM si el input es genérico y `RAG_ENABLED=true`.
- SQLite en dev: indexación y tests unitarios; búsqueda vectorial completa requiere Postgres.

Backfill de notificaciones históricas:

```powershell
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
python -m app.services.rag.backfill
```

Para agregar un canal nuevo:

1. Añadir valor a `ChannelType` en `models/notification.py` (+ migración Alembic si aplica).
2. Crear `services/agents/<canal>_agent.py` heredando de `BaseChannelAgent`.
3. Registrar en `services/agents/registry.py`: `ChannelType.nuevo: NuevoAgent()`.

No es necesario modificar nodos del grafo, `notification_sender.py` ni la ruta API.

#### Notificaciones diferidas y orquestación (API)

| Endpoint | Comportamiento |
|----------|----------------|
| `POST /notifications/` con `scheduled_at` futuro | Crea en `pending` sin ejecutar LangGraph |
| `GET /notifications/due` | Lista pendientes con `scheduled_at <= now` |
| `POST /notifications/{id}/dispatch` | Despacha o reintenta (`pending` / `failed`) |
| `GET /notifications/?status=failed` | Filtra por estado para monitoreo |

#### Orquestación n8n (capa operacional)

n8n no reemplaza LangGraph: decide **cuándo** invocar el grafo, reintentar envíos fallidos, despachar diferidos y alertar sobre fallos.

```
Webhook / Cron (n8n)
  → login + CSRF
  → POST /notifications/  |  GET /due  |  GET ?status=failed
  → POST /notifications/{id}/dispatch  (retry / scheduled)
  → LangGraph (backend)
```

| Workflow n8n | Rol |
|--------------|-----|
| `dispatch_notification` | Entrada webhook → crea y despacha |
| `retry_exponential_backoff` | Reintento con backoff si el canal falla |
| `scheduled_dispatcher` | Cron → notificaciones `due` |
| `delivery_monitor` | Cron → alerta si hay `status=failed` |

Ver [`n8n/README.md`](../n8n/README.md) para importación y demo.

#### Patrones de diseño

| Patrón | Implementación | Archivo clave |
|--------|----------------|---------------|
| **Strategy** | Cada canal intercambia `validate` / `send` / `log`; el grafo usa `get_agent(channel).run()` sin ramas por canal | `services/agents/base.py`, `graph/nodes/execute_channel_agent.py` |
| **Registry** | `CHANNEL_AGENTS` mapea `ChannelType → agente`; `get_agent()` resuelve en runtime. Equivalente al `CHANNEL_REGISTRY` del enunciado | `services/agents/registry.py` |
| **Chain of Responsibility** | Nodos LangGraph en secuencia; `route_channel` puede saltar a `persist_log` si hay `routing_error` | `services/graph/notification_graph.py` |
| **Repository** | Capa `crud/` abstrae SQLAlchemy; rutas y MCP consumen `crud.*` | `crud/notification.py` |

##### Repository (detalle)

La capa `crud/` actúa como **repositorio funcional**: abstrae el acceso a SQLAlchemy sin exponer queries en rutas ni servicios.

| Módulo | Responsabilidad |
|--------|-----------------|
| `crud/notification.py` | `create_notification`, `list_notifications`, `list_due_notifications`, `create_delivery_log`, … |
| `crud/user.py` | Usuarios y autenticación |
| `crud/channel_config.py` | Configuración de canales por usuario |

Convenciones:

- Funciones por agregado; primer argumento siempre `session: Session`.
- Import unificado: `from app import crud` (re-export en `crud/__init__.py`).
- Las rutas API y las herramientas MCP consumen `crud.*`; los nodos del grafo escriben logs vía MCP (`log_notification`), no llaman `create_delivery_log` directamente.

No hay interfaces/clases `Repository` — el patrón se aplica con funciones tipadas, alineado al estilo del proyecto.

### Frontend

| Decisión | Motivo |
|----------|--------|
| **React 18 + Vite** | Desarrollo rápido, HMR, build ligero. |
| **React Router 6** | Rutas declarativas (`/auth`, `/auth/registro`, `/notifications`) y `ProtectedRoute` para rutas autenticadas. |
| **Cliente API centralizado (`api.js`)** | `credentials: 'include'`, CSRF automático, refresh en 401 con promesa compartida (evita condiciones de carrera). |
| **Verificación de sesión con `GET /users/me`** | No requiere CSRF; más simple y robusto que `POST /login/test-token` para comprobar si hay sesión activa. |
| **CSS plano** | Sin librería de componentes; estilos globales en `App.css`, coherente con el alcance del proyecto. |

### Seguridad y entornos

- **CORS** con `allow_credentials=True` y orígenes explícitos (no `*`).
- **Cookies en local:** `SameSite=Lax`, `Secure=false`.
- **Cookies en producción:** `SameSite=None`, `Secure=true` (requiere HTTPS).
- **`SECRET_KEY`** debe tener ≥32 bytes cuando `ENVIRONMENT` no es `local`.

---

## Variables de entorno

### Backend (`backend/app/.env`)

| Variable | Descripción |
|----------|-------------|
| `DATABASE_URL` | Cadena de conexión SQLite o PostgreSQL |
| `ENVIRONMENT` | `local` o `production` |
| `FRONTEND_HOST` | Origen del frontend para CORS |
| `SECRET_KEY` | Clave para firmar JWT (≥32 bytes en producción) |
| `OPENAI_API_KEY` | API key de OpenAI (requerida para RAG/indexación) |
| `RAG_ENABLED` | `true` para enriquecer contenido genérico e indexar embeddings |
| `RAG_EMBEDDING_MODEL` | Modelo de embeddings (default `text-embedding-3-small`) |
| `RAG_LLM_MODEL` | Modelo LLM para enriquecimiento (default `gpt-4o-mini`) |
| `RAG_SIMILARITY_K` | Templates similares a recuperar (default `3`) |
| `RATE_LIMIT_MAX_RETRIES` | Máx. fallos recientes por canal antes de bloquear (default `5`) |
| `RATE_LIMIT_WINDOW_MINUTES` | Ventana del rate limit en minutos (default `60`) |
| `KAFKA_ENABLED` | `true` para publicar en Kafka y devolver 202; `false` = dispatch síncrono (default) |
| `KAFKA_BOOTSTRAP_SERVERS` | Broker Kafka; `localhost:19092` desde el host, `redpanda:9092` en compose |
| `KAFKA_TOPIC_CREATED` | Topic de creación (default `notifications.created`) |
| `KAFKA_TOPIC_SENT` | Topic de envío exitoso (default `notifications.sent`) |
| `KAFKA_TOPIC_FAILED` | Topic de fallos (default `notifications.failed`) |
| `KAFKA_TOPIC_RETRY` | Topic de reintentos (default `notifications.retry`) |
| `KAFKA_TOPIC_RETRY` | Reintentos con backoff |
| `KAFKA_TOPIC_DLQ` | Dead-letter tras max intentos |
| `KAFKA_MAX_DISPATCH_RETRIES` | Máximo de reintentos antes de DLQ (default `3`) |
| `N8N_FAILED_WEBHOOK_URL` | URL webhook n8n para bridge de `notifications.failed` |
| `KAFKA_INTERNAL_API_KEY` | Clave opcional para `/internal/kafka/*` |

### n8n (variables en `docker-compose.yml` o Settings → Variables)

| Variable | Descripción |
|----------|-------------|
| `NOTIFICATION_API_BASE_URL` | Base URL API para workflows (default `http://host.docker.internal:8000/api/v1`) |
| `NOTIFICATION_API_USER` | Email del usuario para login en workflows |
| `NOTIFICATION_API_PASSWORD` | Contraseña del usuario demo |
| `ALERT_WEBHOOK_URL` | Webhook opcional para alertas de `delivery_monitor` |

### Frontend (`frontend/web/.env`)

| Variable | Descripción |
|----------|-------------|
| `VITE_API_URL` | URL base de la API, p. ej. `http://127.0.0.1:8000/api/v1` |

---

## Estructura del proyecto

```
notification-system/
├── n8n/
│   ├── README.md                # guía de importación y variables
│   └── workflows/               # JSON exportables para n8n
├── backend/
│   ├── requirements.txt
│   ├── Dockerfile.worker         # imagen del consumer Kafka
│   └── app/
│       ├── main.py              # FastAPI app, CORS, CSRF, lifespan Kafka
│       ├── worker.py            # consumer: notifications.created → LangGraph
│       ├── api/routes/          # login, users, notifications
│       ├── models/              # ORM + schemas Pydantic
│       ├── crud/                # acceso a datos
│       ├── services/
│       │   ├── agents/          # agentes por canal (BaseChannelAgent + registry)
│       │   ├── graph/           # LangGraph: nodos, estado, notification_graph
│       │   ├── kafka/           # producer, consumer, handlers, topics
│       │   ├── mcp/             # MCP server + tools de contexto
│       │   ├── rag/             # RAG: indexer, retriever, chain
│       │   └── notification_sender.py
│       ├── docker-compose.yml   # Postgres, Redpanda, worker, n8n
│       ├── alembic/             # migraciones
│       └── tests/
└── frontend/web/
    └── src/
        ├── lib/api.js           # cliente HTTP
        ├── routes/auth.jsx      # login
        ├── pages/               # SignupPage, NotificationsPage
        └── components/          # ProtectedRoute, NotificationForm
```

---

## Kafka — arquitectura asíncrona

Con `KAFKA_ENABLED=true`, el dispatch sale del hilo HTTP y lo procesa un worker que ejecuta el **mismo grafo LangGraph** (MCP + RAG incluidos):

```
POST /notifications → BD (pending) → notifications.created → worker → LangGraph → sent/failed
                                                              (route → RAG → agent → MCP log)
                                      ↓
                              notifications.sent | notifications.failed
```

| Topic | Uso |
|-------|-----|
| `notifications.created` | API publica al crear o re-despachar |
| `notifications.sent` | Worker confirma envío exitoso |
| `notifications.failed` | Worker reporta error; bridge reenvía a n8n webhook |
| `notifications.retry` | Reintentos (manual `/dispatch`, n8n backoff) |
| `notifications.dlq` | Dead-letter tras `KAFKA_MAX_DISPATCH_RETRIES` |

**Retry / DLQ (Fase 4):**

```
worker → notifications.failed → bridge → n8n webhook
              ↓ (attempt < max)              backoff 2^attempt min
         notifications.retry ← internal API ← n8n
              ↓ (attempt >= max)
         notifications.dlq
```

Variables adicionales: `KAFKA_TOPIC_DLQ`, `KAFKA_MAX_DISPATCH_RETRIES`, `N8N_FAILED_WEBHOOK_URL`, `KAFKA_INTERNAL_API_KEY` (opcional).

Importar y activar `n8n/workflows/kafka_retry_exponential_backoff.json` (webhook `kafka-failed`).

**Logs del worker:**

```powershell
cd backend\app
docker compose logs -f notification-worker
```

**Tests Kafka** (sin broker real; usa `InMemoryBackend`):

```powershell
cd backend\app
python -m pytest tests/test_kafka/ tests/test_notifications_kafka.py tests/test_acceptance/test_kafka_orchestration.py tests/test_acceptance/test_kafka_mcp_rag.py tests/test_acceptance/test_kafka_retry_orchestration.py -v
```

---

## Demo para el evaluador (día 7)

**Guía completa paso a paso:** [`DEMO_EVALUADOR.md`](DEMO_EVALUADOR.md) (Kafka, n8n, LangGraph, retry/DLQ, checklist y plan B).

**Presentación 5 min:** guion [`DEMO_PRESENTACION_5MIN.md`](DEMO_PRESENTACION_5MIN.md) · slides [`DEMO_PRESENTACION_5MIN.slides.md`](DEMO_PRESENTACION_5MIN.slides.md) (Marp)

Checklist resumido:

1. **Infraestructura:** `docker compose up -d` en `backend/app` (Postgres + Redpanda + worker + n8n).
2. **Servicios:** backend con `KAFKA_ENABLED=true` (puerto 8000), frontend (`npm run dev` puerto 5173).
3. **Usuario demo:** registrar `test@example.com` / `secret123` (o ajustar variables n8n en `docker-compose.yml`).
4. **Kafka:** crear notificación → respuesta 202 → verificar en Redpanda Console (http://127.0.0.1:8080) y logs del worker → `GET /notifications/{id}` con `sent`.
5. **n8n:** importar workflows desde [`n8n/workflows/`](n8n/workflows/) y enlazar nodos **Execute Workflow** → `Retry Exponential Backoff` (ver [`n8n/README.md`](n8n/README.md)).
6. **Activar:** `dispatch_notification`, `kafka_retry_exponential_backoff`, `scheduled_dispatcher` y `delivery_monitor`.
7. **Webhook dispatch:** `POST` al webhook `dispatch-notification` con `{"title","content","channel"}` → verificar `sent` en la UI (o `pending` + polling si Kafka está activo).
8. **Retry:** forzar fallo (SMS >160 caracteres) → revisar reintentos en n8n **Executions**.
9. **Diferidos:** crear notificación con `scheduled_at` +2 min → `scheduled_dispatcher` la despacha al vencer.
10. **Monitor:** acumular fallos → `delivery_monitor` alerta (webhook o log local).

**Patrones a señalar al evaluador:** Strategy (`BaseChannelAgent`), Registry (`CHANNEL_AGENTS`), Chain of Responsibility (nodos LangGraph), Repository (`crud/`), **event-driven dispatch (Kafka + consumer group)**.

---

## Solución de problemas

| Síntoma | Solución |
|---------|----------|
| Tablas inexistentes | `alembic upgrade head` |
| CORS o cookies no funcionan | Revisa `FRONTEND_HOST` y `VITE_API_URL`; usa `127.0.0.1` de forma consistente |
| 403 al crear/editar/borrar | Inicia sesión primero; el cliente añade CSRF automáticamente tras el login |
| Warning de `SECRET_KEY` | Usa una clave de al menos 32 caracteres en `.env` |
| Docker no arranca | Opcional con SQLite; Postgres+pgvector solo para RAG completo |
| RAG no enriquece contenido | Verifica `RAG_ENABLED=true`, `OPENAI_API_KEY` y Postgres con `alembic upgrade head` |
| n8n no alcanza el backend | Usa `NOTIFICATION_API_BASE_URL=http://host.docker.internal:8000/api/v1`; en Linux prueba `172.17.0.1` |
| Webhook n8n devuelve 403 | El usuario demo debe existir; revisa credenciales en variables n8n |
| Workflows n8n sin retry | Tras importar, enlaza manualmente **Execute Workflow** al workflow `Retry Exponential Backoff` |
| Notificación diferida no se envía | Confirma que `scheduled_dispatcher` está activo y que `scheduled_at` ya venció (`GET /notifications/due`) |
| `POST /notifications` devuelve 202 y queda `pending` | Normal con Kafka: el worker debe estar arriba (`docker compose ps notification-worker`) |
| Worker no consume eventos | Revisa `KAFKA_BOOTSTRAP_SERVERS`: host `localhost:19092`, compose `redpanda:9092` |
| API no publica en Kafka | `KAFKA_ENABLED=true` en el proceso uvicorn (no solo en compose) |
| Redpanda Console vacía | Crea un topic al publicar el primer evento, o revisa `notifications.created` en http://127.0.0.1:8080 |
