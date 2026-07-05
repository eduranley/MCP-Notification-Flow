---
marp: true
theme: default
paginate: true
title: Notification System — Demo 5 min
description: Script de presentación para evaluador
---

# Notification System
## Demo en 5 minutos

**Stack:** FastAPI · LangGraph · MCP · RAG · Kafka · n8n

---

# El problema

Usuarios autenticados envían notificaciones por **Email, SMS y Push**.

**Retos:**
- Dispatch no debe bloquear el API HTTP
- Reintentos con backoff ante fallos
- Contenido inteligente sin hardcodear por canal
- Orquestación externa (scheduling, alertas)

---

# Arquitectura (vista general)

```
Cliente → FastAPI → BD (pending) → Kafka
                              ↓
                         Worker Docker
                              ↓
              LangGraph: route → RAG → agent → log (MCP)
                              ↓
                    sent / failed topics
                              ↓
                    n8n (retry, schedule, alertas)
```

**Clave:** el grafo LangGraph es el mismo; Kafka solo mueve el *trigger*.

---

# Flujo Kafka — happy path

1. `POST /notifications` → **202 Accepted** (`pending`)
2. Evento en `notifications.created`
3. Worker consume → ejecuta grafo
4. Éxito → `notifications.sent` + `status: sent`

**Mostrar:** Redpanda Console (:8080) + logs del worker

---

# LangGraph + MCP + RAG

| Nodo | Rol |
|------|-----|
| `route_channel` | Valida config, rate limit (MCP) |
| `rag_enrich_content` | Enriquece inputs genéricos (pgvector + LLM) |
| `execute_channel_agent` | Email / SMS / Push (Strategy) |
| `persist_log` | Escribe vía MCP `log_notification` |

**Mostrar:** `latest_delivery.details.steps` en la UI

---

# n8n — orquestación

| Workflow | Trigger | Función |
|----------|---------|---------|
| `dispatch_notification` | Webhook | Crea notificación |
| `scheduled_dispatcher` | Cron 1 min | `GET /due` → dispatch |
| `kafka_retry_exponential_backoff` | Webhook `kafka-failed` | Retry / DLQ |
| `delivery_monitor` | Cron 5 min | Alerta fallos |

**Mostrar:** una ejecución exitosa en n8n Executions

---

# Retry + DLQ (Fase 4)

```
failed topic → bridge worker → n8n webhook
         ↓ (attempt < 3)     backoff 2^n min
    retry topic ← API interna
         ↓ (attempt ≥ 3)
       dlq topic
```

**Demo rápida:** SMS con contenido > 160 caracteres → `failed` → topic en Console

---

# Patrones de diseño

| Patrón | Implementación |
|--------|----------------|
| **Strategy** | `BaseChannelAgent` por canal |
| **Registry** | `CHANNEL_AGENTS` |
| **Chain of Responsibility** | Nodos LangGraph |
| **Repository** | Capa `crud/` |
| **Event-driven** | Kafka + consumer group |

---

# Demo en 60 segundos (si hay tiempo)

1. Crear email en UI → **202** → refrescar → **sent**
2. `docker compose logs notification-worker --tail 5`
3. Abrir Redpanda Console → topic `notifications.created`
4. (Opcional) Webhook n8n con curl

---

# Cierre

- **33 tests** Kafka + acceptance en CI local
- **Plan B:** `KAFKA_ENABLED=false` → dispatch síncrono (mismo grafo)
- Guía completa: `DEMO_EVALUADOR.md`

### ¿Preguntas?

---

<!-- _class: lead -->

# Gracias

`test@example.com` / `secret123` · http://127.0.0.1:5173 · http://127.0.0.1:8000/docs
