# Script de presentación — 5 minutos

Slides: [`DEMO_PRESENTACION_5MIN.slides.md`](DEMO_PRESENTACION_5MIN.slides.md) (compatible con [Marp](https://marp.app/) — VS Code extension o `marp-cli`).

Guía demo completa: [`DEMO_EVALUADOR.md`](DEMO_EVALUADOR.md)

---

## Timing

| Bloque | Duración | Slide |
|--------|----------|-------|
| Apertura | 0:00–0:30 | 1 |
| Problema | 0:30–1:00 | 2 |
| Arquitectura | 1:00–1:45 | 3 |
| Kafka happy path | 1:45–2:30 | 4 |
| LangGraph + MCP + RAG | 2:30–3:15 | 5 |
| n8n | 3:15–3:45 | 6 |
| Retry + DLQ | 3:45–4:15 | 7 |
| Patrones + cierre | 4:15–5:00 | 8–10 |

---

## Guión palabra por palabra

### [0:00] Slide 1 — Apertura (30 s)

> "Buenas. En los próximos cinco minutos les muestro un sistema de notificaciones multicanal — email, SMS y push — con backend FastAPI, orquestación LangGraph, herramientas MCP, RAG opcional, y dispatch asíncrono con Kafka y n8n."

*No abras aún la terminal; mantén la slide de título.*

---

### [0:30] Slide 2 — El problema (30 s)

> "El usuario autenticado crea notificaciones desde una SPA React. El reto no es solo enviar: necesitamos no bloquear el API en envíos largos, reintentar con backoff cuando falla un canal — por ejemplo SMS mayor a 160 caracteres —, enriquecer contenido genérico con RAG, y dejar scheduling y alertas a un orquestador externo."

---

### [1:00] Slide 3 — Arquitectura (45 s)

> "El flujo con Kafka activo es event-driven. El API persiste la notificación en pending, publica en `notifications.created` y responde 202 Accepted. Un worker en Docker consume ese topic y ejecuta el mismo grafo LangGraph que usaríamos en modo síncrono: enrutamiento, enriquecimiento RAG si el contenido es genérico, agente por canal, y persistencia del log vía MCP. El resultado va a topics `sent` o `failed`. n8n se engancha para reintentos, envíos programados y monitoreo."

*Señala el diagrama de arriba a abajo con el cursor o láser.*

---

### [1:45] Slide 4 — Kafka happy path (45 s)

> "Demostración rápida: creo un email desde la UI. Con Kafka activo la respuesta es 202, no 200 — el estado queda pending. En segundos el worker procesa el evento; lo ven en los logs del contenedor `notification-worker`. Refresco el detalle en la UI: sent, con delivery success. En Redpanda Console, puerto 8080, aparecen mensajes en `notifications.created` y `notifications.sent`."

**Acción en vivo (20 s):** crear email → refrescar UI → opcional: `docker compose logs notification-worker --tail 3`

---

### [2:30] Slide 5 — LangGraph + MCP + RAG (45 s)

> "El grafo tiene cuatro nodos genéricos — sin branching por canal en el orquestador. `route_channel` consulta MCP para validar configuración del canal y aplicar rate limit por historial. Si el título o contenido es genérico y RAG está habilitado, `rag_enrich_content` busca templates similares en pgvector y puede llamar al LLM. El agente concreto — Strategy pattern — genera el template; `persist_log` escribe exclusivamente vía la tool MCP `log_notification`."

**Acción (10 s):** abrir detalle de notificación → mostrar `details.steps` y `template_preview`.

---

### [3:15] Slide 6 — n8n (30 s)

> "n8n no duplica lógica de negocio. Cuatro workflows: webhook de dispatch para integraciones externas; cron que lista notificaciones vencidas con GET /due y las despacha; workflow Kafka que escucha fallos vía webhook y reencola en el topic retry con backoff exponencial; y un monitor cada cinco minutos para alertar acumulación de fallos."

**Acción (10 s):** mostrar n8n Executions con una corrida verde (si no hay, mencionar que está activo).

---

### [3:45] Slide 7 — Retry + DLQ (30 s)

> "Cuando el worker falla — caso típico: SMS de más de 160 caracteres — publica en `notifications.failed`. El worker tiene un bridge HTTP hacia n8n. El workflow aplica espera de dos elevado a la n potencia de attempt minutos y llama a nuestra API interna para publicar en `notifications.retry`. Tras tres intentos, el evento va a `notifications.dlq`. Todo es observable en Redpanda Console."

**Acción opcional (15 s):** mostrar topic `failed` si ya tienes un fallo preparado; si no, solo Console abierta.

---

### [4:15] Slide 8 — Patrones (30 s)

> "A nivel de diseño: Strategy en los agentes de canal, Registry para resolver el agente, Chain of Responsibility en los nodos del grafo, Repository en crud, y event-driven con Kafka y consumer group. Los tests — treinta y tres en la suite Kafka — cubren producer, worker, E2E con polling, MCP más RAG, y retry con DLQ."

---

### [4:45] Slide 9–10 — Cierre (15 s)

> "Si Kafka no está disponible, con `KAFKA_ENABLED=false` el mismo grafo corre síncrono en la request — plan B para demo. La guía paso a paso está en DEMO_EVALUADOR.md. ¿Alguna pregunta?"

---

## Checklist 2 minutos antes

- [ ] UI abierta en http://127.0.0.1:5173 (logueado)
- [ ] Redpanda Console en pestaña http://127.0.0.1:8080
- [ ] Terminal con `docker compose logs -f notification-worker` (minimizada)
- [ ] n8n Executions abierto
- [ ] (Opcional) SMS fallido ya creado para mostrar topic `failed`

---

## Exportar slides a PDF

Con [Marp CLI](https://github.com/marp-team/marp-cli):

```powershell
npx @marp-team/marp-cli DEMO_PRESENTACION_5MIN.slides.md -o DEMO_PRESENTACION_5MIN.pdf
```

O en VS Code: extensión **Marp for VS Code** → Export Slide Deck.

---

## Versión ultra-corta (elevator pitch — 90 s)

> "Sistema de notificaciones multicanal. FastAPI persiste y publica a Kafka; un worker ejecuta LangGraph con MCP y RAG. El API devuelve 202; el worker confirma en topics sent o failed. n8n orquesta webhooks, cron de programados y retry con DLQ. Patrones: Strategy, Registry, Chain, Repository, event-driven. Treinta y tres tests automatizados. Demo completa en DEMO_EVALUADOR.md."
