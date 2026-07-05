---
name: Fase 3 MCP + RAG
overview: Integrar MCP Server con 4 herramientas de contexto consumidas por agentes y grafo LangGraph, más pipeline RAG con LangChain (pgvector + LLM) para templates dinámicos cuando título/contenido es genérico.
todos:
  - id: mcp-tools
    content: Crear services/mcp/ con server, client in-process y 4 tools (get_user_profile, validate_channel_config, log_notification, get_channel_history)
    status: completed
  - id: mcp-channel-config
    content: Modelo user_channel_configs + migración Alembic para validate_channel_config
    status: completed
  - id: mcp-tests
    content: Tests unitarios en tests/test_mcp/ para cada tool y cliente in-process
    status: completed
  - id: wire-mcp-agents
    content: Extender AgentContext con MCP client; agentes usan tools en validate/send
    status: completed
  - id: wire-mcp-graph
    content: route_channel y persist_log consumen MCP; state con mcp_client y channel_history
    status: completed
  - id: pgvector-setup
    content: Docker pgvector/pgvector:pg16, deps pgvector + langchain-postgres, tabla notification_embeddings
    status: completed
  - id: rag-indexer
    content: Servicio rag/indexer.py para embeddear notificaciones exitosas post-envío
    status: completed
  - id: rag-chain
    content: Pipeline RAG (is_generic, retriever, prompts por canal, LCEL chain) + nodo rag_enrich_content
    status: completed
  - id: rag-tests
    content: Tests en tests/test_rag/ con mocks; marker opcional @pytest.mark.openai
    status: completed
  - id: rate-limit-retry
    content: Rate limiting / retry vía get_channel_history en route_channel
    status: completed
  - id: docs-verify
    content: Actualizar README; pytest suite completa verde con Postgres+pgvector
    status: completed
isProject: false
---

# Fase 3: MCP Server + RAG

## Visión general

Integrar dos capacidades sobre la base existente (agentes + grafo LangGraph de 4 nodos):

1. **MCP Server** — expone herramientas de contexto que agentes y nodos consumen.
2. **RAG con LangChain** — embeddings de notificaciones previas en pgvector, recuperación del template más relevante por canal, y generación del contenido final por LLM si título/contenido es genérico.

```mermaid
flowchart TB
    subgraph api [API]
        POST["POST /notifications/"]
    end

    subgraph graph [LangGraph — pipeline extendido]
        RC[route_channel]
        RAG[rag_enrich_content]
        EX[execute_channel_agent]
        PL[persist_log]
        RR[return_result]
        RC --> RAG --> EX --> PL --> RR
    end

    subgraph mcp [MCP Server — herramientas de contexto]
        T1[get_user_profile]
        T2[validate_channel_config]
        T3[log_notification]
        T4[get_channel_history]
    end

    subgraph rag [RAG — LangChain]
        EMB[(pgvector embeddings)]
        RET[retriever por canal]
        LLM[ChatOpenAI]
        RET --> EMB
        RET --> LLM
    end

    POST --> graph
    RC --> T1
    RC --> T2
    RAG --> T4
    RAG --> RET
    EX --> mcp
    PL --> T3
```

**Principio de diseño:** el grafo orquesta; los agentes consumen herramientas MCP (no acceden a BD directamente); RAG enriquece título/contenido **antes** del envío cuando el input es genérico.

## Estado actual vs. objetivo

| Componente | Hoy | Objetivo |
|------------|-----|----------|
| Contexto del agente | `AgentContext(notification, recipient, user_id)` | + perfil usuario, historial, config canal vía MCP |
| Templates | Hardcoded (`_build_email_template`) | RAG + LLM si contenido genérico |
| Persistencia | `persist_log` → `crud.create_delivery_log` | `log_notification` (MCP) como única vía de escritura de logs |
| Rate limiting / retry | No existe | `get_channel_history` alimenta política en `route_channel` |
| Vector store | `chromadb` en deps, sin uso | **pgvector** en PostgreSQL |

---

## Fase 3A — MCP Server y herramientas de contexto

### Alcance

Servidor MCP (stdio o in-process) que expone 4 tools consumibles por agentes y nodos del grafo.

### Estructura de archivos

```
backend/app/services/mcp/
├── __init__.py
├── server.py              # FastMCP / mcp.server — registro de tools
├── client.py              # MCPClient in-process (dev/test) + opcional stdio
├── schemas.py             # UserProfile, ChannelConfig, ChannelLogEntry
└── tools/
    ├── get_user_profile.py
    ├── validate_channel_config.py
    ├── log_notification.py
    └── get_channel_history.py
```

### Contratos de las tools

| Tool | Input | Output | Implementación base |
|------|-------|--------|---------------------|
| `get_user_profile` | `user_id: UUID` | `{email, full_name, preferences?}` | `crud.user` + campos de `User` |
| `validate_channel_config` | `user_id, channel` | `{valid: bool, errors: list[str]}` | Tabla `user_channel_configs` o config por env |
| `log_notification` | `notification_id, channel, status, details` | `{delivery_id, sent_at}` | Delega a `crud.create_delivery_log` |
| `get_channel_history` | `user_id, channel, window_minutes?, limit?` | `list[ChannelLogEntry]` | Query sobre `notification_deliveries` JOIN `notifications` |

### Modelo para `validate_channel_config`

```python
# models/channel_config.py
class UserChannelConfig(Base):
    __tablename__ = "user_channel_configs"
    user_id: Mapped[uuid.UUID]
    channel: Mapped[ChannelType]
    is_enabled: Mapped[bool] = True
    config: Mapped[dict] = mapped_column(JSON)  # ej. smtp_host, twilio_sid (simulado)
```

Migración Alembic + seed en dev con configs por defecto.

### Cliente MCP para agentes

```python
@dataclass(frozen=True)
class MCPContext:
    user_id: uuid.UUID
    session: Session  # solo dentro del server; agentes no ven session

class NotificationMCPClient(Protocol):
    async def get_user_profile(self, user_id: UUID) -> UserProfile: ...
    async def validate_channel_config(self, user_id: UUID, channel: ChannelType) -> ConfigValidation: ...
    async def log_notification(self, ...) -> ChannelLogEntry: ...
    async def get_channel_history(self, ...) -> list[ChannelLogEntry]: ...
```

**Modo in-process (recomendado para monolito):** `InProcessMCPClient` invoca handlers directamente sin stdio — mismo contrato, tests más simples.

**Modo stdio (opcional):** proceso separado `python -m app.services.mcp.server` para integración con Cursor u otros hosts MCP.

### Tests — [`tests/test_mcp/`](backend/app/tests/test_mcp/)

- Cada tool con BD SQLite/Postgres de test
- `validate_channel_config` con canal deshabilitado → `valid=False`
- `get_channel_history` respeta `limit` y ventana temporal
- Cliente in-process paridad con handlers del server

**Criterio de aceptación:** tools invocables de forma aislada; sin cambios en el grafo todavía.

---

## Fase 3B — Integrar MCP en agentes y grafo

### Cambios en [`agents/base.py`](backend/app/services/agents/base.py)

```python
@dataclass(frozen=True)
class AgentContext:
    notification: Notification
    recipient: str
    user_id: uuid.UUID
    mcp: NotificationMCPClient          # nuevo
    enriched_content: EnrichedContent | None = None  # de RAG (Fase 3D)
```

### Refactor por fase del agente

| Fase agente | Uso MCP |
|-------------|---------|
| `validate()` | `validate_channel_config` + reglas locales (regex email, etc.) |
| `send()` | `get_user_profile` para personalizar; contenido de `enriched_content` si existe |
| `log()` | Solo arma `details` (sin BD); persistencia la hace el grafo vía MCP |

### Cambios en nodos del grafo

1. **[`route_channel`](backend/app/services/graph/nodes/route_channel.py)** — tras resolver recipient:
   - `validate_channel_config` → si `valid=False`, set `routing_error`
   - `get_channel_history` → si supera umbral (ej. 10 SMS / 60 min), set `routing_error: "rate_limit_exceeded"`

2. **[`persist_log`](backend/app/services/graph/nodes/persist_log.py)** — reemplazar llamada directa a `crud.create_delivery_log` por `mcp.log_notification`

3. **[`execute_channel_agent`](backend/app/services/graph/nodes/execute_channel_agent.py)** — inyectar `mcp` en `AgentContext` desde state

### Extensión de [`state.py`](backend/app/services/graph/state.py)

```python
class NotificationGraphState(TypedDict, total=False):
    # ... existente ...
    mcp_client: NotificationMCPClient
    channel_history: list[ChannelLogEntry] | None
    enriched_content: EnrichedContent | None
```

### Compatibilidad con tests de aceptación

[`test_langgraph_criteria.py`](backend/app/tests/test_acceptance/test_langgraph_criteria.py) exige **cero branching por canal** en nodos genéricos. Las tools MCP reciben `channel` como parámetro — el branching vive en handlers MCP o en agentes, no en `persist_log` / `execute_channel_agent`.

**Criterio de aceptación:** suite `test_agents/` + `test_graph/` verde; `persist_log` no importa `crud` directamente.

---

## Fase 3C — pgvector y embeddings de notificaciones

### Requisitos de infra

- PostgreSQL 16 + extensión `pgvector` — actualizar [`docker-compose.yml`](backend/app/docker-compose.yml):

```yaml
auth-db:
  image: pgvector/pgvector:pg16
```

- SQLite en local: **fallback sin RAG real** (retriever devuelve vacío o templates estáticos) — documentar que RAG completo requiere Postgres.

### Dependencias nuevas

```
pgvector>=0.3.6
langchain-postgres>=0.0.12
```

### Modelo y migración

```python
class NotificationEmbedding(Base):
    __tablename__ = "notification_embeddings"
    id: Mapped[uuid.UUID]
    notification_id: Mapped[uuid.UUID]  # FK notifications
    user_id: Mapped[uuid.UUID]
    channel: Mapped[ChannelType]
    title: Mapped[str]
    content: Mapped[str]
    embedding: Mapped[list[float]]      # Vector(1536) con pgvector
    created_at: Mapped[datetime]
```

Índice HNSW o IVFFlat en `embedding` filtrado por `channel`.

### Indexación

| Evento | Acción |
|--------|--------|
| Envío exitoso (`persist_log`) | Hook: embed `title + content` y upsert en `notification_embeddings` |
| Migración inicial | Script one-shot: embed notificaciones históricas con `status=sent` |

Servicio: [`services/rag/indexer.py`](backend/app/services/rag/indexer.py) — `index_notification(session, notification)`.

---

## Fase 3D — RAG con LangChain (templates dinámicos)

### Detección de contenido genérico

```python
GENERIC_PATTERNS = ("notificación", "mensaje", "test", "hola", "notification")

def is_generic(title: str, content: str) -> bool:
    text = f"{title} {content}".lower()
    return len(content.strip()) < 40 or any(p in text for p in GENERIC_PATTERNS)
```

Configurable vía `settings.RAG_GENERIC_THRESHOLD`.

### Pipeline RAG

```mermaid
sequenceDiagram
    participant Node as rag_enrich_content
    participant Hist as get_channel_history
    participant Ret as PGVector retriever
    participant LLM as ChatOpenAI

    Node->>Node: is_generic(title, content)?
    alt genérico
        Node->>Hist: últimos envíos mismo canal
        Node->>Ret: similarity_search(channel filter, query=title+content, k=3)
        Ret-->>Node: top templates previos
        Node->>LLM: prompt con perfil + ejemplos + constraints canal
        LLM-->>Node: EnrichedContent(title, content, source="rag")
    else específico
        Node-->>Node: passthrough sin LLM
    end
```

### Estructura

```
backend/app/services/rag/
├── __init__.py
├── config.py           # OPENAI_API_KEY, model, k, dimensiones
├── generic.py          # is_generic()
├── retriever.py        # PGVector + filtro channel + user opcional
├── chain.py            # LCEL: retriever | prompt | llm | parser
├── prompts.py          # system prompt por canal (email HTML, SMS 160 chars, push JSON)
└── types.py            # EnrichedContent
```

### Prompt por canal (constraints)

| Canal | Constraint en prompt |
|-------|---------------------|
| Email | HTML válido, asunto ≤255 |
| SMS | ≤160 caracteres, sin HTML |
| Push | title ≤50, body ≤200, payload JSON |

### Nuevo nodo del grafo: `rag_enrich_content`

Insertar **entre** `route_channel` y `execute_channel_agent`:

```
route_channel → rag_enrich_content → execute_channel_agent → persist_log → return_result
```

- Si no genérico: `enriched_content = None`, agente usa `notification.title/content`
- Si genérico: LLM genera; agente prioriza `ctx.enriched_content`
- Step en `details`: `"rag_enrich"` o `"passthrough_content"`

### Configuración — [`core/config.py`](backend/app/core/config.py)

```env
OPENAI_API_KEY=sk-...
RAG_ENABLED=true
RAG_EMBEDDING_MODEL=text-embedding-3-small
RAG_LLM_MODEL=gpt-4o-mini
RAG_SIMILARITY_K=3
```

Sin API key: modo degradado (template estático actual).

### Tests — [`tests/test_rag/`](backend/app/tests/test_rag/)

- `is_generic` casos límite
- Retriever con embeddings mockeados (sin OpenAI)
- Chain con `FakeListLLM` de LangChain
- Nodo `rag_enrich_content`: genérico → enriquece; específico → no llama LLM
- SMS enriquecido respeta 160 chars

---

## Fase 3E — Observabilidad, retry y cierre

### Retry logic (basado en historial)

En `route_channel`:

```python
history = await mcp.get_channel_history(user_id, channel, window_minutes=60)
recent_failures = [h for h in history if h.status == "failed"]
if len(recent_failures) >= MAX_RETRIES:
    routing_error = "max_retries_exceeded"
```

### Steps unificados en `details`

Ejemplo email exitoso con RAG:

```json
{
  "steps": ["validate_recipient", "rag_enrich", "generate_template", "register_send"],
  "rag_source": "notification_embeddings",
  "template_preview": "..."
}
```

### Actualizar README

Sección nueva: MCP tools, RAG, requisito PostgreSQL+pgvector, variables `OPENAI_*`.

### Tests de aceptación extendidos

- [`test_langgraph_criteria.py`](backend/app/tests/test_acceptance/test_langgraph_criteria.py): registrar nodo `rag_enrich_content`
- Test E2E: notificación genérica → `details` contiene `rag_enrich`
- Test rate limit: historial mockeado bloquea envío

---

## Orden de implementación

| Fase | Dependencias | Entregable |
|------|--------------|------------|
| **3A** | — | MCP server + 4 tools + tests |
| **3B** | 3A | Agentes y grafo consumen MCP |
| **3C** | Postgres + pgvector | Tabla embeddings + indexer |
| **3D** | 3B + 3C | Nodo RAG + templates dinámicos |
| **3E** | 3D | Rate limit, README, E2E |

---

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|--------|------------|
| RAG requiere Postgres; dev usa SQLite | Fallback explícito; CI job con Postgres para tests RAG |
| Costo/latencia OpenAI | Solo invocar LLM si `is_generic()`; cache de embeddings |
| Duplicar persistencia (MCP + crud) | `persist_log` **solo** vía `log_notification` |
| SMS >160 tras enriquecimiento LLM | Validación post-LLM + truncado o re-prompt en chain |
| Tests frágiles con API real | `@pytest.mark.openai` opcional; mocks por defecto |

---

## Fuera de alcance

- MCP stdio en producción (Kubernetes sidecar)
- Kafka para indexación async de embeddings
- Fine-tuning de embeddings por tenant
- Eliminar [`services/channels/`](backend/app/services/channels/) (Fase 5)
- Integración real SMTP/Twilio/FCM

---

## Verificación final

```powershell
cd backend\app
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
docker compose up -d
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m pytest tests/test_mcp/ tests/test_rag/ tests/test_graph/ tests/test_agents/ -q
.\.venv\Scripts\python.exe -m pytest -q
```

**Criterio global:** envío genérico produce contenido personalizado vía RAG; envío específico no llama LLM; agentes obtienen contexto solo vía MCP; logs persistidos exclusivamente por `log_notification`.
