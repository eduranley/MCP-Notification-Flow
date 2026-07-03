import { useEffect, useState } from "react";
import { apiFetch, apiJson } from "../lib/api.js";

export async function handleLogout() {
  await apiJson("/login/logout", { method: "POST" });
}

export default function AuthPage({ onAuthenticated }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function checkSession() {
      try {
        const response = await apiFetch("/login/test-token", { method: "POST" });
        if (!cancelled && response.ok) {
          onAuthenticated?.();
        }
      } catch {
        // sin sesión activa
      } finally {
        if (!cancelled) {
          setCheckingSession(false);
        }
      }
    }

    checkSession();
    return () => {
      cancelled = true;
    };
  }, [onAuthenticated]);

  async function handleLogin(event) {
    event.preventDefault();
    setLoading(true);
    setError("");

    try {
      const body = new URLSearchParams();
      body.set("username", email);
      body.set("password", password);

      const response = await apiFetch("/login/access-token", {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body,
      });

      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        const detail = data.detail ?? "Credenciales incorrectas";
        throw new Error(
          typeof detail === "string" ? detail : "Credenciales incorrectas"
        );
      }

      onAuthenticated?.();
    } catch (err) {
      setError(err.message ?? "Error al iniciar sesión");
    } finally {
      setLoading(false);
    }
  }

  if (checkingSession) {
    return (
      <main className="auth-page">
        <p>Verificando sesión…</p>
      </main>
    );
  }

  return (
    <main className="auth-page">
      <h1>Acceso Centro de Notificaciones</h1>
      <p>Inicia sesión para gestionar tus notificaciones.</p>

      <form className="auth-form" onSubmit={handleLogin}>
        <label htmlFor="email">Correo</label>
        <input
          id="email"
          type="email"
          autoComplete="username"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />

        <label htmlFor="password">Contraseña</label>
        <input
          id="password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />

        {error ? <p className="auth-error">{error}</p> : null}

        <button type="submit" disabled={loading}>
          {loading ? "Iniciando sesión…" : "Iniciar sesión"}
        </button>
      </form>
    </main>
  );
}
