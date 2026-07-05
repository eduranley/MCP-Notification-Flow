# Demo paso a paso — Notification System

Guía para presentar el sistema a un evaluador en **30–45 minutos**. Cubre la pila completa: FastAPI, LangGraph, MCP, RAG, Kafka (Redpanda), worker y n8n.

---

## Resumen de lo que vas a demostrar

| # | Escenario | Qué demuestra |
|---|-----------|---------------|
| 1 | Infra + servicios | Docker, Postgres+pgvector, Redpanda, worker, n8n |
| 2 | Login + UI | Auth con cookies + CSRF |
| 3 | Envío síncrono (opcional) | LangGraph inline sin Kafka |
| 4 | Envío Kafka 202 | Event-driven dispatch, consumer group |
| 5 | Topics en Redpanda Console | Observabilidad del broker |
| 6 | Webhook n8n | Orquestación externa |
| 7 | Notificación programada | `scheduled_at` + cron n8n |
| 8 | Retry Kafka + DLQ | `failed` → n8n → `retry` / `dlq` |
| 9 | Patrones de diseño | Strategy, Registry, Chain, Repository, event-driven |

---

## Antes de la demo (15 min)

### Requisitos en la máquina

- Python 3.11+, Node 18+, Docker Desktop
- Puertos libres: `5433`, `5678`, `8000`, `8080`, `5173`, `19092`

### 1. Infraestructura Docker

```powershell
cd backend\app
docker compose up -d
docker compose ps
```

Debes ver **healthy** en `auth-db`, `redpanda` y contenedores activos en `notification-worker`, `n8n`, `redpanda-console`.

| Servicio | URL |
|----------|-----|
| PostgreSQL | `127.0.0.1:5433` |
| Redpanda (Kafka) | `localhost:19092` |
| Redpanda Console | http://127.0.0.1:8080 |
| n8n | http://127.0.0.1:5678 |

### 2. Migraciones

```powershell
cd backend\app
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
$env:DATABASE_URL="postgresql://auth:auth@127.0.0.1:5433/auth"
.\.venv\Scripts\alembic.exe upgrade head
```

### 3. Backend con Kafka

Terminal 1:

```powershell
cd backend\app
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
$env:DATABASE_URL="postgresql://auth:auth@127.0.0.1:5433/auth"
$env:KAFKA_ENABLED="true"
$env:KAFKA_BOOTSTRAP_SERVERS="localhost:19092"
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

Comprobar: http://127.0.0.1:8000/health → `{"status":"ok"}`

### 4. Frontend

Terminal 2:

```powershell
cd frontend\web
npm install
# .env con VITE_API_URL=http://127.0.0.1:8000/api/v1
npm run dev
```

UI: http://127.0.0.1:5173

### 5. Usuario demo

En la UI → **Sign up** (o login si ya existe):

- Email: `test@example.com`
- Password: `secret123`

> Las credenciales deben coincidir con `docker-compose.yml` (variables `NOTIFICATION_API_*` de n8n).

### 6. Importar workflows n8n

1. Abre http://127.0.0.1:5678
2. **Workflows → Import from File** (en este orden):
   - `n8n/workflows/dispatch_notification.json`
   - `n8n/workflows/retry_exponential_backoff.json`
   - `n8n/workflows/kafka_retry_exponential_backoff.json`
   - `n8n/workflows/scheduled_dispatcher.json`
   - `n8n/workflows/delivery_monitor.json`
3. Enlaza nodos **Execute Workflow**:
   - `Dispatch Notification` → **Retry On Failure** → `Retry Exponential Backoff`
   - `Scheduled Dispatcher` → **Trigger Retry** → `Retry Exponential Backoff`
   - `Retry Exponential Backoff` → **Retry Again** → él mismo
4. **Activa** (toggle verde):
   - `Dispatch Notification`
   - `Kafka Retry Exponential Backoff`
   - `Scheduled Dispatcher`
   - `Delivery Monitor`

---

## Guión de la demo (en vivo)

### Paso 1 — Contexto arquitectónico (2 min)

Explica el flujo principal con Kafka activo:

```
POST /notifications → BD (pending) → notifications.created
                                          ↓
                                    worker (Docker)
                                          ↓
                              LangGraph: route → RAG → agent → MCP log
                                          ↓
                        notifications.sent | notifications.failed
```

**Frase clave:** *El API solo persiste y publica; el worker ejecuta el mismo grafo LangGraph que en modo síncrono.*

---

### Paso 2 — Envío exitoso vía Kafka (5 min)

**En la UI:** crea una notificación Email con título y contenido específicos (no genéricos).

**Qué decir mientras tanto:**

1. La respuesta es **202 Accepted** con `status: pending` (no `sent` inmediato).
2. El worker consume el evento y ejecuta el grafo.

**Verificaciones en paralelo:**

```powershell
# Logs del worker
cd backend\app
docker compose logs -f notification-worker
```

Busca líneas como:

```
Consumed notification.created notification_id=...
Dispatched notification_id=... channel=email delivery_id=...
```

**En la UI:** refresca la notificación → debe pasar a `sent` con `latest_delivery.status = success`.

**Redpanda Console** (http://127.0.0.1:8080):

- Topic `notifications.created` → 1 mensaje
- Topic `notifications.sent` → 1 mensaje

---

### Paso 3 — Pipeline LangGraph + MCP (3 min)

Abre el detalle de la notificación enviada y muestra `latest_delivery.details`:

- `steps`: p. ej. `validate_recipient`, `generate_template`, `register_send`
- `template_preview`: HTML generado por el agente Email
- `recipient_name`: viene de MCP `get_user_profile`

**Frase clave:** *Los agentes no acceden a la BD directamente; consumen herramientas MCP (`get_user_profile`, `validate_channel_config`, `get_channel_history`, `log_notification`).*

Opcional — **RAG** (si tienes `OPENAI_API_KEY`):

```powershell
$env:RAG_ENABLED="true"
$env:OPENAI_API_KEY="sk-..."
```

Crea una notificación con título `"Hola"` y contenido `"Mensaje genérico"`. En `details` debe aparecer el step `rag_enrich` y `rag_source: notification_embeddings`.

---

### Paso 4 — Webhook n8n (5 min)

Copia la URL de producción del webhook `dispatch-notification` en n8n.

```powershell
curl -X POST "http://127.0.0.1:5678/webhook/dispatch-notification" `
  -H "Content-Type: application/json" `
  -d '{"title":"Demo n8n","content":"Orquestado por webhook","channel":"email","recipient":"evaluador@example.com"}'
```

**Verificar:**

1. n8n → **Executions** → ejecución exitosa
2. UI o API → notificación creada → con Kafka, `pending` → luego `sent`

**Frase clave:** *n8n orquesta scheduling, retry y dispatch externo sin acoplar lógica de negocio en el workflow.*

---

### Paso 5 — Notificación programada (5 min)

**Opción A — UI:** crea notificación con `scheduled_at` = ahora + 2 minutos.

**Opción B — API** (tras login en Swagger http://127.0.0.1:8000/docs):

```json
{
  "channel": "email",
  "title": "Recordatorio programado",
  "content": "Se enviará en 2 minutos",
  "recipient": "user@example.com",
  "scheduled_at": "2026-07-04T22:05:00+00:00"
}
```

(Ajusta la fecha ISO al momento actual + 2 min.)

**Comportamiento esperado:**

1. Al crear: `status: pending`, **sin** publicar en Kafka
2. Tras ~1 min: workflow `Scheduled Dispatcher` hace `GET /due` → `POST /dispatch`
3. Con Kafka: publica en `notifications.retry` → worker procesa → `sent`

Muestra la ejecución en n8n **Executions** del cron.

---

### Paso 6 — Retry y DLQ vía Kafka (8 min)

Este es el escenario más impactante de la Fase 4.

#### 6.1 Forzar un fallo

Crea SMS con contenido **> 160 caracteres**:

```powershell
# Ejemplo vía curl al webhook (o UI)
curl -X POST "http://127.0.0.1:5678/webhook/dispatch-notification" `
  -H "Content-Type: application/json" `
  -d "{\"title\":\"SMS largo\",\"content\":\"$(('x' * 161))\",\"channel\":\"sms\",\"recipient\":\"+5491112345678\"}"
```

**Resultado esperado:**

- Notificación → `status: failed`
- Topic `notifications.failed` en Redpanda Console
- Worker bridge → POST a n8n webhook `kafka-failed`

#### 6.2 Orquestación n8n

En n8n → workflow **Kafka Retry Exponential Backoff** → **Executions**:

1. Recibe evento `failed` con `attempt: 1`
2. Espera backoff `2^attempt` minutos (2 min en el primer retry)
3. Llama `POST /api/v1/internal/kafka/retry`
4. Worker reintenta desde topic `notifications.retry`

> **Atajo para demo:** si no quieres esperar minutos, en Redpanda Console o con un POST manual al endpoint interno puedes simular el retry:

```powershell
# Sustituye UUIDs reales de la notificación y usuario
curl -X POST "http://127.0.0.1:8000/api/v1/internal/kafka/retry" `
  -H "Content-Type: application/json" `
  -d '{"notification_id":"<UUID>","user_id":"<UUID>","attempt":1,"previous_error":"SMS exceeds 160 chars"}'
```

#### 6.3 DLQ tras max intentos

Tras `KAFKA_MAX_DISPATCH_RETRIES=3` fallos, n8n publica en DLQ:

```powershell
curl -X POST "http://127.0.0.1:8000/api/v1/internal/kafka/dlq" `
  -H "Content-Type: application/json" `
  -d '{"notification_id":"<UUID>","user_id":"<UUID>","error":"max_retries_exceeded","attempt":3}'
```

Verifica topic `notifications.dlq` en Redpanda Console.

**Frase clave:** *El worker es idempotente (`status=sent` → skip). Los reintentos son eventos separados en `notifications.retry`; los fallos definitivos van a DLQ.*

---

### Paso 7 — Monitor de entregas (2 min)

El workflow `Delivery Monitor` (cron cada 5 min) consulta `GET /notifications/?status=failed`.

- Si `ALERT_WEBHOOK_URL` está vacío: revisa el nodo de log en la ejecución
- Si configuraste Slack/Discord: llega la alerta

---

### Paso 8 — Patrones de diseño (3 min)

Cierra nombrando explícitamente:

| Patrón | Dónde |
|--------|--------|
| **Strategy** | `BaseChannelAgent` + implementaciones Email/SMS/Push |
| **Registry** | `CHANNEL_AGENTS` / `get_agent(channel)` |
| **Chain of Responsibility** | Nodos LangGraph: `route_channel` → `rag_enrich_content` → `execute_channel_agent` → `persist_log` |
| **Repository** | Capa `crud/` — rutas y MCP no hacen SQL directo |
| **Event-driven** | Kafka topics + consumer group `notification-workers` |
| **MCP** | Herramientas de contexto desacopladas del agente |
| **RAG** | Enriquecimiento condicional con pgvector + LLM |

---

## Checklist rápido pre-presentación

- [ ] `docker compose ps` — todos los servicios up
- [ ] http://127.0.0.1:8000/health OK
- [ ] http://127.0.0.1:5173 — login con `test@example.com`
- [ ] Worker logs sin errores: `docker compose logs notification-worker --tail 20`
- [ ] n8n — 4 workflows activos (dispatch, kafka retry, scheduled, monitor)
- [ ] Redpanda Console accesible
- [ ] Terminal con logs del worker abierta para la demo Kafka

---

## Modo sin Kafka (plan B)

Si Redpanda o el worker fallan, demuestra el flujo síncrono:

```powershell
# Sin KAFKA_ENABLED (o =false)
.\.venv\Scripts\uvicorn.exe app.main:app --reload --host 127.0.0.1 --port 8000
```

- `POST /notifications` → **200** con `status: sent` inmediato
- Retry HTTP vía n8n `Retry Exponential Backoff` (sin topics)
- Mismo grafo LangGraph y MCP

---

## Solución de problemas en vivo

| Síntoma | Qué hacer |
|---------|-----------|
| 202 + `pending` eterno | `docker compose ps notification-worker` — ¿está running? `docker compose logs notification-worker` |
| n8n 403 al llamar API | Usuario `test@example.com` debe existir; revisar password en compose |
| n8n no alcanza API | `NOTIFICATION_API_BASE_URL=http://host.docker.internal:8000/api/v1` |
| Topics vacíos en Console | ¿`KAFKA_ENABLED=true` en uvicorn? ¿Bootstrap `localhost:19092`? |
| Bridge no llega a n8n | Worker necesita `N8N_FAILED_WEBHOOK_URL` (ya en compose: `http://n8n:5678/webhook/kafka-failed`) |
| Webhook kafka-failed 404 | Activa workflow `Kafka Retry Exponential Backoff` en n8n |
| Tablas inexistentes | `alembic upgrade head` con `DATABASE_URL` de Postgres |

---

## Tests automatizados (opcional)

Si el evaluador pide evidencia automatizada:

```powershell
cd backend\app
python -m pytest tests/test_kafka/ tests/test_acceptance/test_kafka_orchestration.py tests/test_acceptance/test_kafka_mcp_rag.py tests/test_acceptance/test_kafka_retry_orchestration.py -v
```

33 tests cubren producer, worker, E2E 202→polling, MCP+RAG y retry/DLQ.

---

## Referencias

- Arquitectura general: [`README.md`](README.md)
- Workflows n8n: [`n8n/README.md`](n8n/README.md)
- Plan Kafka: [`.cursor/plans/integracion_kafka.plan.md`](.cursor/plans/integracion_kafka.plan.md)
