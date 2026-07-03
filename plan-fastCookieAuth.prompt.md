## Plan: Usar cookies HttpOnly para auth (access + refresh) — versión ampliada

TL;DR - Migrar de `localStorage` a cookies HttpOnly (`access_token` corto y `refresh_token` largo). El backend emitirá cookies con `Set-Cookie` y un CSRF token no-HttpOnly; el frontend usará `fetch(..., { credentials: 'include' })` y enviará el CSRF en un header `X-CSRF-Token`. Incluir revocación server-side de refresh tokens y un interceptor frontend para refresh automático y manejo de concurrencia.

**Objetivos clave**
- Evitar almacenar tokens JWT en JS (evitar XSS exfiltration).
- Protegerse contra CSRF con doble submit cookie.
- Permitir revocación y rotación de refresh tokens para mitigar robo.
- Manejar renovación automática del access token en el frontend con control de concurrencia.
- Soportar orígenes distintos con configuración de CORS y cookies (`SameSite=None; Secure`) en producción y ajustes para dev en `localhost`.

**Implementación (orden prioridad)**
1. Backend: modelo de `RefreshToken` (tabla) con campos: `id`, `user_id`, `token_hash`, `created_at`, `expires_at`, `revoked_at` (nullable), `last_used_at`. Esto permite revocar y detectar reutilización. (*base para pasos siguientes*)
2. Backend: `POST /login/access-token`:
   - Autentica credenciales.
   - Crea JWT `access_token` (p. ej. 15 min) y `refresh_token` (random string o JWT con larga expiración).
   - Guarda hash del `refresh_token` en DB con `id`.
   - Responde con `200` y setea cookies:
     - `Set-Cookie: access_token=<jwt>; HttpOnly; Path=/; Max-Age=900; SameSite=None; Secure` (producción)
     - `Set-Cookie: refresh_token=<token>; HttpOnly; Path=/refresh; Max-Age=<días>; SameSite=None; Secure`
     - `Set-Cookie: csrf_token=<csrf>; Path=/; Max-Age=<días>; SameSite=None; Secure` **(NO HttpOnly)** — para doble-submit
   - No devolver tokens en el body (puedes devolver `user` info opcionalmente).
3. Backend: `POST /login/refresh`:
   - Lee `refresh_token` desde cookie, verifica hash en DB, que no esté revocado y que no haya expirado.
   - Si válido, emitir nuevo `access_token` cookie (y opcionalmente nuevo `refresh_token` rotado: guardar nuevo hash y marcar el anterior como `revoked_at`).
   - Si se detecta reutilización de un refresh token revocado, revocar toda la sesión del usuario (revoke all tokens) y forzar logout.
4. Backend: `POST /login/logout`:
   - Lee `refresh_token` cookie, marca el registro como `revoked_at` en DB.
   - Envía `Set-Cookie` con cookies vaciadas/expiradas para `access_token`, `refresh_token` y `csrf_token`.
5. Backend: CSRF validation middleware / dependencia:
   - Para requests que modifican estado (POST/PUT/DELETE), extraer `csrf_token` cookie y comparar con header `X-CSRF-Token` enviado por frontend.
   - Rechazar si no coinciden.
6. Backend: adaptar `get_current_user` en `app.api.deps`:
   - Intentar leer `Authorization` header como antes.
   - Si no existe, intentar leer `access_token` desde cookie y validar JWT.
   - Mantener comportamiento actual para clientes que usan `Authorization` header.
7. Backend: CORS y cookies:
   - Configurar `allow_credentials=True`.
   - `allow_origins` con el dominio frontend específico (no `*`).
   - En producción usar `SameSite=None; Secure`; en desarrollo (`localhost`) permitir `SameSite=Lax` o `Secure=false` con un flag de entorno.
8. Frontend: cliente API centralizado
   - Todas las llamadas usarán `credentials: 'include'`.
   - Incluir el CSRF header para solicitudes mutantes: `X-CSRF-Token` con el valor leído de la cookie `csrf_token`.
   - Implementar un interceptor/utility que en caso de 401 lance un flujo de refresh automático:
     - Si no hay refresh en curso, llamar `POST /login/refresh` (credentials include) y aguardar.
     - Reintentar la request original después de refresh.
     - Si hay refresh en curso, esperar esa promesa (compartida) y luego reintentar.
9. Frontend: `auth.tsx` cambios concretos
   - Eliminar `supabase` import.
   - `useEffect`: llamar a `POST /login/test-token` o `GET /auth/me` con `credentials: 'include'` y `X-CSRF-Token` si aplica; si 200, navegar a `/notifications`.
   - `handleLogin`: POST a `/login/access-token` con `credentials: 'include'` (enviar username/password como form data); no guardar tokens en `localStorage`.
   - `handleLogout`: llamar `/login/logout` con `credentials: 'include'` y redirigir.
10. Frontend: manejo de concurrencia y reintentos — evitar múltiples refresh simultáneos.
11. Tests y verificación (ver más abajo).

**Detalles operativos y parámetros**
- Access token: 10–20 minutos (recomendado 15 min).
- Refresh token: 7–30 días según política; usar rotación si optas por mayor seguridad.
- Cookies en producción: `HttpOnly; Secure; SameSite=None; Path=/` para accesos cross-site.
- Cookies en dev (`localhost`): permitir `SameSite=Lax` y `Secure=false` mediante `ENV=development`.

**Relevant files (con acciones concretas)**
- `backend/app/api/routes/login.py` — implementar login, refresh, logout; usar `Response.set_cookie` y almacenar hash de refresh tokens.
- `backend/app/models/` — añadir modelo `RefreshToken` y migración Alembic.
- `backend/app/api/deps.py` — adaptar `get_current_user` para lectura desde cookie.
- `backend/app/middleware/csrf.py` — nuevo middleware o dependencia para validar `X-CSRF-Token` vs cookie.
- `frontend/web/src/lib/api.ts` — nuevo cliente fetch centralizado con interceptor de refresh y utilidad para leer `csrf_token` cookie.
- `frontend/web/src/routes/auth.tsx` — actualizar `useEffect`, `handleLogin`, `handleLogout`.

**Verification / pruebas**
1. Unit tests backend para:
   - Emisión y almacenamiento de refresh tokens.
   - Endpoint `/login/refresh` valida, rota y revoca correctamente.
   - CSRF middleware rechaza requests sin header o con token incorrecto.
2. End-to-end manual:
   - Levantar backend y frontend en dev, login, comprobar cookies en DevTools (notar `HttpOnly` en access/refresh; `csrf_token` accesible por JS).
   - Simular 401 en peticiones, verificar que el interceptor llama `/login/refresh` y reintenta.
   - Verificar logout revoca refresh token en DB y expira cookies.
3. Security tests:
   - Probar que un request cross-site sin `X-CSRF-Token` es rechazado.
   - Probar reutilización de refresh token (usar el mismo token dos veces) y comprobar revocación global.

**Decisiones / Asunciones**
- Cookie names: `access_token`, `refresh_token`, `csrf_token`.
- Orígenes distintos: se usará `SameSite=None` + `Secure` en producción; en desarrollo ajustes `ENV`.
- Se implementa revocación server-side de refresh tokens y rotación básica.

**Further Considerations (opcionales pero recomendadas)**
1. Usar refresh token rotation con `rotation_counter` y detección de robo para invalidar sesión completa.
2. Limitar número de dispositivos activos por usuario si el producto lo requiere.
3. Integrar monitoreo/alertas si se detecta abuso de refresh tokens.
