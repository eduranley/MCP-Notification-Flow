# n8n Workflows — Notification System

Workflows exportables para orquestar el backend FastAPI + LangGraph.

## Requisitos

- Backend en `http://127.0.0.1:8000` (o `http://host.docker.internal:8000` desde Docker).
- Usuario demo (o el que registres en la app): `test@example.com` / `secret123`.
- n8n local: `docker compose up -d` desde `backend/app` → http://127.0.0.1:5678

## Variables de entorno en n8n

Configúralas en **Settings → Variables** (o en el contenedor `docker-compose.yml`):

| Variable | Default | Uso |
|----------|---------|-----|
| `NOTIFICATION_API_BASE_URL` | `http://host.docker.internal:8000/api/v1` | Base URL de la API |
| `NOTIFICATION_API_USER` | `test@example.com` | Login OAuth2 form |
| `NOTIFICATION_API_PASSWORD` | `secret123` | Contraseña del usuario |
| `ALERT_WEBHOOK_URL` | *(vacío)* | Webhook Slack/Discord para alertas de fallos |

## Importación

1. Abre n8n → **Workflows** → **Import from File**.
2. Importa en este orden:
   1. `workflows/auth_login.json` (plantilla de autenticación; opcional para pruebas manuales)
   2. `workflows/dispatch_notification.json`
   3. `workflows/retry_exponential_backoff.json` (HTTP dispatch retry)
   4. `workflows/kafka_retry_exponential_backoff.json` (Kafka failed → retry/DLQ)
   5. `workflows/scheduled_dispatcher.json`
   6. `workflows/delivery_monitor.json`
3. En `dispatch_notification`, abre el nodo **Retry On Failure** y selecciona el workflow `Retry Exponential Backoff` importado.
4. Activa los workflows con Cron (`scheduled_dispatcher`, `delivery_monitor`), el Webhook (`dispatch_notification`) y **Kafka Retry** (`kafka_retry_exponential_backoff`).

## Workflows

| Archivo | Trigger | Función |
|---------|---------|---------|
| `auth_login.json` | Manual / Execute Workflow | Login + cookies + CSRF |
| `dispatch_notification.json` | Webhook `POST /dispatch-notification` | Crea notificación → LangGraph |
| `retry_exponential_backoff.json` | Execute Workflow | Reintenta vía HTTP `POST /dispatch` con backoff 1m → 2m → 4m |
| `kafka_retry_exponential_backoff.json` | Webhook `POST /kafka-failed` | Consume eventos failed (bridge worker) → retry/DLQ vía API interna Kafka |
| `scheduled_dispatcher.json` | Cron cada 1 min | `GET /due` → `POST /dispatch` |
| `delivery_monitor.json` | Cron cada 5 min | `GET ?status=failed` → alerta |

## Probar dispatch (Webhook)

Tras activar `dispatch_notification`, copia la URL de producción del Webhook y ejecuta:

```powershell
curl -X POST "http://127.0.0.1:5678/webhook/dispatch-notification" `
  -H "Content-Type: application/json" `
  -d '{"title":"Hola n8n","content":"Mensaje de prueba","channel":"email"}'
```

Para SMS/Push incluye `recipient`.

## Nota sobre auth (CSRF)

Cada workflow hace login al inicio y reenvía:

- Header `Cookie` con `access_token`, `refresh_token`, `csrf_token`
- Header `X-CSRF-Token` con el valor de `csrf_token`

No se requiere API key adicional (auth mínima acordada para demo).

## Checklist de demo (evaluador)

Guía detallada: [`../DEMO_EVALUADOR.md`](../DEMO_EVALUADOR.md)

1. `docker compose up -d` en `backend/app` (Postgres + Redpanda + worker + n8n).
2. Backend (`uvicorn`) y frontend (`npm run dev`) en marcha.
3. Registrar usuario `test@example.com` / `secret123` (o ajustar variables en `docker-compose.yml`).
4. Importar los 5 workflows JSON y enlazar nodos **Execute Workflow** → `Retry Exponential Backoff`.
5. Activar `scheduled_dispatcher`, `delivery_monitor` y `dispatch_notification`.
6. Probar webhook de dispatch (curl arriba) → verificar `sent` en la UI.
7. Forzar fallo (SMS con contenido >160 chars) → revisar reintentos en n8n **Executions**.
8. Crear notificación con `scheduled_at` +2 min vía API/UI → `scheduled_dispatcher` la envía al vencer.

## Enlace de workflows tras importar

Los nodos **Execute Workflow** no conservan el ID del workflow entre instancias. Tras importar:

| Workflow padre | Nodo | Workflow hijo |
|----------------|------|---------------|
| `Dispatch Notification` | Retry On Failure | `Retry Exponential Backoff` |
| `Scheduled Dispatcher` | Trigger Retry | `Retry Exponential Backoff` |
| `Retry Exponential Backoff` | Retry Again | `Retry Exponential Backoff` (auto-referencia) |

## Linux sin `host.docker.internal`

Si n8n no alcanza el backend, cambia `NOTIFICATION_API_BASE_URL` a `http://172.17.0.1:8000/api/v1` o la IP del host en tu red Docker.
