---
name: Fase 1 Agentes
overview: Implementar la capa de agentes (`BaseChannelAgent`, registry y Email/SMS/Push) migrando la lógica existente de `services/channels/`, con tests unitarios async aislados. Sin grafo LangGraph ni cambios en `notification_sender` todavía.
todos:
  - id: agents-base
    content: Crear agents/base.py con AgentContext, AgentRunResult y BaseChannelAgent (template method run async)
    status: completed
  - id: agents-registry
    content: Crear agents/registry.py con CHANNEL_AGENTS y get_agent()
    status: completed
  - id: migrate-email
    content: Implementar EmailAgent migrando lógica de channels/email.py
    status: completed
  - id: migrate-sms-push
    content: Implementar SMSAgent y PushAgent migrando lógica de channels/sms.py y push.py
    status: completed
  - id: agents-init
    content: Crear agents/__init__.py exportando API pública
    status: completed
  - id: test-fixtures
    content: Crear tests/test_agents/conftest.py con fixtures Notification + AgentContext sin BD
    status: completed
  - id: test-agents
    content: Escribir tests unitarios async para Email/SMS/Push y registry (paridad con test_notification_sender)
    status: completed
  - id: verify-pytest
    content: Ejecutar pytest test_agents/ y suite completa; añadir pytest-asyncio a requirements-dev si hace falta
    status: completed
isProject: false
---

# Fase 1: Agentes sin grafo

## Alcance

Solo la capa de agentes. **No se toca** el grafo LangGraph, [`notification_sender.py`](backend/app/services/notification_sender.py) ni la ruta API. [`services/channels/`](backend/app/services/channels/) sigue activo hasta la Fase 5.

```mermaid
flowchart LR
    subgraph fase1 [Fase 1 - nuevo]
        Base[BaseChannelAgent]
        Reg[registry.py]
        EA[EmailAgent]
        SA[SMSAgent]
        PA[PushAgent]
        Reg --> EA
        Reg --> SA
        Reg --> PA
        Base --> EA
        Base --> SA
        Base --> PA
    end

    subgraph sin_cambios [Sin cambios]
        NS[notification_sender.py]
        CH[channels/]
        NS --> CH
    end
```

## Estructura de archivos a crear

```
backend/app/services/agents/
├── __init__.py          # exporta get_agent, BaseChannelAgent
├── base.py              # AgentContext, AgentRunResult, BaseChannelAgent
├── registry.py          # CHANNEL_AGENTS + get_agent()
├── email_agent.py
├── sms_agent.py
└── push_agent.py

backend/app/tests/test_agents/
├── conftest.py          # fixtures: notification ORM sin BD, AgentContext
├── test_email_agent.py
├── test_sms_agent.py
├── test_push_agent.py
└── test_registry.py
```

## 1. Tipos base — [`agents/base.py`](backend/app/services/agents/base.py)

Definir contratos independientes del grafo y de SQLAlchemy session:

```python
@dataclass(frozen=True)
class AgentContext:
    notification: Notification
    recipient: str
    user_id: uuid.UUID

@dataclass(frozen=True)
class AgentRunResult:
    status: DeliveryStatus
    details: dict[str, Any]
    error: str | None = None
    steps: list[str] = field(default_factory=list)
```

`BaseChannelAgent` con **template method** `run()` que orquesta los 3 pasos abstractos:

| Método | Responsabilidad |
|--------|-----------------|
| `validate(ctx)` | Reglas del canal; retorna `str` error o `None` |
| `send(ctx)` | Simulación de envío; retorna `AgentRunResult` parcial con `steps` propios |
| `log(ctx, send_result, steps)` | Arma el dict `details` final (sin escribir BD) |
| `run(ctx)` | `validate → send → log`; no override salvo casos especiales |

Todos los métodos serán **async** (`async def`) para alinear con el diseño objetivo y la Fase 2.

## 2. Registry — [`agents/registry.py`](backend/app/services/agents/registry.py)

```python
CHANNEL_AGENTS: dict[ChannelType, BaseChannelAgent] = {
    ChannelType.email: EmailAgent(),
    ChannelType.sms: SMSAgent(),
    ChannelType.push: PushAgent(),
}

def get_agent(channel: ChannelType) -> BaseChannelAgent: ...
```

Punto de extensión futuro: agregar canal = 1 entrada aquí + 1 archivo agente.

## 3. Migración de lógica canal por canal

Mover helpers y reglas desde [`channels/*.py`](backend/app/services/channels/) sin cambiar comportamiento observable:

### [`email_agent.py`](backend/app/services/agents/email_agent.py)
- De [`email.py`](backend/app/services/channels/email.py): `_EMAIL_RE`, `_validate_email`, `_build_email_template`
- `validate`: formato email
- `send`: generar template + step `generate_template`, `register_send`
- `log`: `{steps, recipient, template_preview, registered_at}`

### [`sms_agent.py`](backend/app/services/agents/sms_agent.py)
- De [`sms.py`](backend/app/services/channels/sms.py): `_PHONE_RE`, `_SMS_MAX_LENGTH`
- `validate`: formato teléfono
- `send`: validar longitud ≤160; step `validate_content_length` si pasa
- `log`: `{steps, phone_number, content_length, registered_at}` o error con `"160"`

### [`push_agent.py`](backend/app/services/agents/push_agent.py)
- De [`push.py`](backend/app/services/channels/push.py): `_MIN_DEVICE_TOKEN_LENGTH`
- `validate`: longitud token ≥16
- `send`: armar payload, `format_payload`, `register_send`
- `log`: `{steps, device_token, payload, delivery_state, registered_at}`

**Paridad con el código actual:** los `steps` en `details` deben coincidir con lo que esperan [`test_notification_sender.py`](backend/app/tests/test_notification_sender.py) (p. ej. `"generate_template"`, `"delivered_simulated"`, claves `phone_number`, `payload`, etc.).

## 4. Tests unitarios — [`tests/test_agents/`](backend/app/tests/test_agents/)

Fixtures en `conftest.py` que instancian `Notification` ORM **sin persistir** (solo campos requeridos + `uuid.uuid4()` para `id`/`user_id`).

Usar `pytest.mark.asyncio` (ya disponible vía pytest estándar o añadir `pytest-asyncio` a [`requirements-dev.txt`](backend/app/requirements-dev.txt) si falta).

### Casos por agente (vía `agent.run(ctx)`)

| Test | Agente | Esperado |
|------|--------|----------|
| Email válido | EmailAgent | `status=success`, `"generate_template" in details["steps"]` |
| SMS 161 chars | SMSAgent | `status=failed`, `"160" in error` |
| SMS teléfono válido | SMSAgent | `status=success`, `phone_number` en details |
| Push token corto | PushAgent | `status=failed`, error `"Invalid device token"` |
| Push token válido | PushAgent | `status=success`, `payload.title`, `delivery_state` |

### Tests de registry — [`test_registry.py`](backend/app/tests/test_agents/test_registry.py)

- `get_agent(ChannelType.email)` retorna `EmailAgent`
- `get_agent` con canal inexistente lanza `ValueError`
- Test OCP: registrar un `FakeAgent` en el dict del test y verificar que `get_agent` lo devuelve (sin modificar código de producción)

### Tests aislados de métodos (opcional pero recomendado)

- `test_email_agent_validate_rejects_invalid_email` — solo `validate()`
- `test_sms_agent_send_fails_on_long_content` — solo `send()` tras validate OK

## 5. Verificación

Ejecutar desde `backend/app`:

```powershell
$env:PYTHONPATH="c:\Desarrollos\notification-system\backend"
.\.venv\Scripts\python.exe -m pytest backend/app/tests/test_agents/ -q
.\.venv\Scripts\python.exe -m pytest -q
```

**Criterio de aceptación Fase 1:**
- Todos los tests nuevos en `test_agents/` pasan
- Suite completa existente sigue verde (no hay cambios en producción de envío)
- Agregar canal futuro requiere solo enum + agente + línea en registry

## Fuera de alcance (Fase 2+)

- Nodos del grafo LangGraph
- Refactor de [`notification_sender.py`](backend/app/services/notification_sender.py) para usar agentes
- Eliminar [`services/channels/`](backend/app/services/channels/)
- Cambios en README o frontend
