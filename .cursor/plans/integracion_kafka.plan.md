---
name: Integración Kafka
overview: "Desacoplar el dispatch síncrono de POST /notifications mediante Kafka: el API persiste y publica en `notifications.created` (202 Accepted), un worker asyncio consume y ejecuta el LangGraph existente, y en fases posteriores se añaden topics de resultado, retry y orquestación n8n."
todos:
  - id: infra-redpanda
    content: Añadir Redpanda (+ opcional console) y variables KAFKA_* en docker-compose.yml
    status: completed
  - id: kafka-config-schemas
    content: Extender config.py + crear services/kafka/ (schemas, producer, consumer, InMemoryBackend)
    status: completed
  - id: api-producer-202
    content: Lifespan en main.py + publicar en POST /notifications y /dispatch con 202 Accepted
    status: completed
  - id: worker-base
    content: Crear app/worker.py con consumer base (log + ack) y reemplazar kafka-python por aiokafka
    status: completed
  - id: worker-langgraph
    content: "Fase 2: handler dispatch_notification + publicar notifications.sent/failed + servicio worker en compose"
    status: completed
  - id: fase-2-e2e
    content: "Fase 2: tests E2E 202→worker→polling + acceptance test_kafka_orchestration"
    status: completed
  - id: tests-kafka
    content: Tests con InMemoryBackend; actualizar test_notifications para 202/polling; worker integration test
    status: completed
  - id: worker-compose-readme
    content: Servicio notification-worker en docker-compose + documentación Kafka en README
    status: completed
  - id: fase-3-mcp-rag-kafka
    content: "Fase 3: verificar MCP+RAG en pipeline Kafka worker + tests test_kafka_mcp_rag"
    status: completed
  - id: n8n-dlq-retry
    content: "Fase 4: workflow n8n consume notifications.failed, produce notifications.retry, DLQ tras max intentos"
    status: completed
isProject: false
---

# Plan de integración Kafka

## Estado actual (corrección importante)

El sistema **no usa `BackgroundTasks`**. Hoy el flujo es **síncrono en la misma request HTTP**:

```116:136:backend/app/api/routes/notifications.py
@router.post("/", response_model=NotificationPublic)
async def create_notification(...) -> Any:
    notification = crud.create_notification(...)
    if not _should_defer_dispatch(notification):
        await send_notification_async(...)  # bloquea hasta sent/failed
        notification = _reload_notification(...)
    return _to_public(notification)
```

- [`dispatch_notification()`](backend/app/services/graph/notification_graph.py) y el grafo LangGraph **no necesitan reescritura** — solo cambia *quién* los invoca y con qué sesión DB.
- `kafka-python` está en [`backend/requirements.txt`](backend/requirements.txt) pero **no se usa**.
- [`docker-compose.yml`](backend/app/docker-compose.yml) solo tiene Postgres + n8n; no hay broker ni worker.
- n8n orquesta scheduling/retry vía HTTP (`GET /due`, `POST /{id}/dispatch`).

## Arquitectura objetivo

```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI
    participant DB as PostgreSQL
    participant Kafka as KafkaBroker
    participant Worker as LangGraphWorker
    participant Graph as NotificationGraph

    Client->>API: POST /notifications
    API->>DB: INSERT status=pending
    API->>Kafka: publish notifications.created
    API-->>Client: 202 Accepted pending

    Worker->>Kafka: consume notifications.created
    Worker->>DB: load notification + user
    Worker->>Graph: dispatch_notification
    Graph->>DB: ChannelLog + status sent/failed
    Worker->>Kafka: publish sent or failed
```

## Recomendación de librería: **aiokafka**

| Criterio | aiokafka | confluent-kafka |
|----------|----------|-----------------|
| Integración FastAPI | Nativa async + lifespan | Sync; requiere thread pool |
| Worker asyncio | Mismo loop que LangGraph `ainvoke` | Wrapper manual |
| Complejidad Fase 1.5 | Baja | Media |
| Enterprise ops | Suficiente para challenge | Mejor para prod masivo |

**Acción:** reemplazar `kafka-python` por `aiokafka` en [`backend/requirements.txt`](backend/requirements.txt).

**Broker local:** [Redpanda](https://docs.redpanda.com/) (compatible Kafka API, sin Zookeeper) en compose — más simple que Kafka clásico para dev/demo.

---

## Fase 1.5 — Producer + consumer base

### 1. Infraestructura Docker

Añadir a [`backend/app/docker-compose.yml`](backend/app/docker-compose.yml):

- `redpanda` — puerto `9092` (PLAINTEXT), healthcheck
- (opcional) `redpanda-console` — UI en `:8080` para demo/evaluador

Variables compartidas: `KAFKA_BOOTSTRAP_SERVERS=redpanda:9092` (desde worker en compose) / `localhost:9092` (API en host).

### 2. Configuración

Extender [`backend/app/core/config.py`](backend/app/core/config.py):

```python
KAFKA_ENABLED: bool = False
KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
KAFKA_TOPIC_CREATED: str = "notifications.created"
KAFKA_TOPIC_SENT: str = "notifications.sent"
KAFKA_TOPIC_FAILED: str = "notifications.failed"
KAFKA_TOPIC_RETRY: str = "notifications.retry"
KAFKA_CONSUMER_GROUP: str = "notification-workers"
```

`KAFKA_ENABLED=false` por defecto para que pytest/local sigan funcionando sin broker.

### 3. Capa Kafka (nuevos archivos)

```
backend/app/services/kafka/
  __init__.py
  schemas.py      # Pydantic events
  producer.py     # AIOKafkaProducer singleton
  consumer.py     # Base consume loop
  backend.py      # Protocol + InMemoryBackend (tests)
```

**Schema de evento** (`schemas.py`):

```python
class NotificationCreatedEvent(BaseModel):
    event_id: UUID
    event_type: Literal["notification.created"] = "notification.created"
    notification_id: UUID
    user_id: UUID
    created_at: datetime
    correlation_id: UUID | None = None
```

- **Partition key:** `str(notification_id)` — orden por notificación
- **Headers:** `event_type`, `correlation_id`

### 4. Producer en FastAPI lifespan

En [`backend/app/main.py`](backend/app/main.py), añadir `lifespan`:

- `startup`: si `KAFKA_ENABLED`, iniciar `AIOKafkaProducer`, crear topics si no existen (admin client o script init)
- `shutdown`: flush + stop producer

### 5. Cambios en el endpoint

En [`backend/app/api/routes/notifications.py`](backend/app/api/routes/notifications.py):

| Caso | Comportamiento nuevo |
|------|---------------------|
| `scheduled_at` futuro | Sin cambio: 201/200 con `pending`, sin publicar |
| Envío inmediato + `KAFKA_ENABLED=true` | Publicar evento → **202 Accepted** con `status=pending` |
| `KAFKA_ENABLED=false` | Mantener dispatch síncrono actual (compat tests/local) |

También actualizar `POST /{id}/dispatch` para publicar a `notifications.created` (o `notifications.retry` en Fase 4) en lugar de `await send_notification_async`.

**Nuevo response model** (opcional): `NotificationAccepted` con `status=pending` y header `Location: /notifications/{id}`.

### 6. Consumer base (sin LangGraph aún)

Nuevo entrypoint: [`backend/app/worker.py`](backend/app/worker.py) (patrón de [`services/rag/backfill.py`](backend/app/services/rag/backfill.py)):

```python
async def main():
    async for event in consumer.consume_created():
        logger.info("received %s", event.notification_id)
        # Fase 1.5: solo log + ack
        # Fase 2: dispatch_notification(...)
```

- Consumer group: `notification-workers`
- `enable_auto_commit=False` — commit manual tras procesar
- Graceful shutdown con `SIGTERM`

### 7. Tests Fase 1.5

| Test | Estrategia |
|------|------------|
| Producer unitario | `InMemoryBackend` en conftest — verifica payload sin broker |
| POST → 202 | `KAFKA_ENABLED=true` + backend in-memory |
| POST → sent (sync) | `KAFKA_ENABLED=false` — tests existentes en [`test_notifications.py`](backend/app/tests/test_notifications.py) siguen pasando |
| Consumer smoke | fixture que procesa 1 evento del InMemoryBackend |

No requiere Kafka real en CI para Fase 1.5.

---

## Fase 2 — LangGraph como worker Kafka

### 1. Handler de dispatch en consumer

En `consumer.py` / `handlers/dispatch.py`:

```python
async def handle_notification_created(event: NotificationCreatedEvent):
    with SessionLocal() as session:
        notification = crud.get_notification(session, event.notification_id, event.user_id)
        user = crud.get_user_by_id(session, user_id=event.user_id)
        if notification is None or user is None:
            return  # ack + log orphan event

        if notification.status == NotificationStatus.sent:
            return  # idempotencia: ya procesada

        if _should_defer_dispatch(notification):
            return  # no ack? o requeue — ver nota abajo

        await dispatch_notification(session=session, notification=notification, user=user)
```

**Idempotencia:** si `status == sent`, ack sin reprocesar.

**Scheduling:** mantener estrategia actual — `scheduled_at` futuro **no se publica** desde el API; n8n sigue usando `GET /due` + `POST /dispatch` (que en Fase 2 también publica a Kafka).

### 2. Topics de resultado

Tras `dispatch_notification`, el worker publica:

- `notifications.sent` — `{notification_id, user_id, channel, sent_at, delivery_id}`
- `notifications.failed` — `{notification_id, user_id, error, attempt, failed_at}`

El grafo y `persist_log` **no cambian**; el worker lee el resultado del `NotificationDelivery` retornado.

### 3. Worker en Docker

Nuevo servicio en compose:

```yaml
notification-worker:
  build: .  # o command con volumen montado
  command: python -m app.worker
  environment:
    DATABASE_URL: postgresql://auth:auth@auth-db:5432/auth
    KAFKA_BOOTSTRAP_SERVERS: redpanda:9092
    KAFKA_ENABLED: "true"
  depends_on: [auth-db, redpanda]
```

### 4. Tests Fase 2

- Reutilizar tests de grafo existentes (`test_graph_pipeline.py`, `test_notification_graph.py`) — sin Kafka
- Nuevo `test_kafka_worker.py`: InMemoryBackend + consumer handler → verifica `status=sent` en DB
- Actualizar tests HTTP que esperan `status=sent` en create: o bien `KAFKA_ENABLED=false`, o bien polling `GET /{id}` tras procesar evento en fixture

---

## Fase 3 — MCP + RAG

**Ya implementado en el grafo LangGraph.** El nodo [`rag_enrich_content`](backend/app/services/graph/nodes/rag_enrich_content.py) y las tools MCP corren dentro del worker sin cambios adicionales — Kafka solo mueve el trigger del dispatch fuera del API.

### Verificación

| Criterio | Test |
|----------|------|
| Contenido genérico → `rag_enrich` en `details` vía Kafka | `test_phase3_kafka_generic_notification_runs_rag_enrich` |
| Rate limit MCP en `route_channel` vía worker | `test_phase3_kafka_rate_limit_blocks_via_mcp_history` |
| Grafo directo (sin Kafka) | `tests/test_graph/test_rag_e2e.py` |

```powershell
python -m pytest tests/test_acceptance/test_kafka_mcp_rag.py -v
```

---

## Fase 4 — n8n + retry / DLQ vía Kafka

### Flujo retry

```mermaid
flowchart LR
    Worker -->|failure| FailedTopic[notifications.failed]
    FailedTopic --> N8N[n8n workflow]
    N8N -->|backoff| RetryTopic[notifications.retry]
    RetryTopic --> Worker
    FailedTopic -->|max attempts| DLQ[notifications.dlq]
```

### Cambios

1. **Worker** consume también `notifications.retry` (mismo handler, header `attempt` incrementado)
2. **n8n** — nuevo workflow o adaptar [`retry_exponential_backoff.json`](n8n/workflows/retry_exponential_backoff.json):
   - Trigger: Kafka consumer node (o webhook bridge) en `notifications.failed`
   - Lógica backoff: `Wait` node con `2^attempt` minutos
   - Produce a `notifications.retry` en lugar de `POST /dispatch`
3. **DLQ:** tras `RATE_LIMIT_MAX_RETRIES` o N intentos, publicar en `notifications.dlq` (topic separado o partition dedicada)
4. **delivery_monitor.json** — puede suscribirse a `notifications.failed` para alertas

### API `/dispatch` en Fase 4

Publica a `notifications.retry` con `attempt=0` para retries manuales; el worker unifica el procesamiento.

### Verificación

| Componente | Archivo |
|------------|---------|
| Topic `notifications.retry` + consumer worker | `services/kafka/producer.py`, `worker.py` |
| Topic `notifications.dlq` | `services/kafka/schemas.py`, `internal_kafka.py` |
| Bridge failed → n8n webhook | `services/kafka/bridge.py` |
| Endpoints internos n8n | `api/routes/internal_kafka.py` |
| Workflow n8n | `n8n/workflows/kafka_retry_exponential_backoff.json` |

```powershell
python -m pytest tests/test_kafka/test_retry.py tests/test_kafka/test_internal_kafka.py tests/test_acceptance/test_kafka_retry_orchestration.py -v
```

---

## Archivos a tocar (resumen)

| Archivo | Fase | Cambio |
|---------|------|--------|
| [`backend/app/docker-compose.yml`](backend/app/docker-compose.yml) | 1.5 | Redpanda + worker |
| [`backend/app/core/config.py`](backend/app/core/config.py) | 1.5 | `KAFKA_*` settings |
| [`backend/app/main.py`](backend/app/main.py) | 1.5 | Lifespan producer |
| [`backend/app/api/routes/notifications.py`](backend/app/api/routes/notifications.py) | 1.5/2 | Publish + 202 |
| `backend/app/services/kafka/*` | 1.5 | Producer, consumer, schemas |
| `backend/app/worker.py` | 1.5/2 | Entrypoint worker |
| [`backend/requirements.txt`](backend/requirements.txt) | 1.5 | `aiokafka` |
| [`backend/app/tests/test_notifications.py`](backend/app/tests/test_notifications.py) | 1.5/2 | 202 + polling / KAFKA_ENABLED |
| [`n8n/workflows/*.json`](n8n/workflows/) | 4 | Retry vía Kafka |
| [`README.md`](README.md) | 1.5 | Diagrama + env vars |

**Sin tocar:** [`notification_graph.py`](backend/app/services/graph/notification_graph.py), agents, MCP tools, RAG — reutilización directa.

---

## Orden de implementación recomendado

1. Config + schemas + `InMemoryBackend` (tests primero)
2. Producer + lifespan
3. Endpoint 202 + flag `KAFKA_ENABLED`
4. Consumer base (log only) + `worker.py`
5. Redpanda en compose
6. Handler → `dispatch_notification` + topics sent/failed
7. Worker container + README
8. (Fase 4) n8n retry + DLQ

---

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|--------|------------|
| Tests rotos por 202 async | `KAFKA_ENABLED=false` por defecto en pytest; tests de integración Kafka explícitos |
| Duplicados en consumer | Idempotencia por `notification.status`; key = `notification_id` |
| Sesión DB en request scope | Worker abre `SessionLocal()` propio — nunca pasar `Session` por Kafka |
| Orphan events (notificación borrada) | Log + ack; métrica de eventos huérfanos |
| n8n sin Kafka nativo | Bridge HTTP interno o Kafka trigger node; Fase 4 puede mantener HTTP como fallback |
