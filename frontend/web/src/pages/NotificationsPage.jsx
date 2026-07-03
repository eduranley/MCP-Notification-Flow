import { useState } from "react";
import { handleLogout } from "../routes/auth.jsx";

export default function NotificationsPage({ onLoggedOut }) {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function onLogoutClick() {
    setLoading(true);
    setError("");
    try {
      await handleLogout();
      onLoggedOut?.();
    } catch (err) {
      setError(err.message ?? "No se pudo cerrar sesión");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="app">
      <h1>Centro de Notificaciones</h1>
      <p>Sesión activa. Aquí irá el panel de notificaciones.</p>
      {error ? <p className="auth-error">{error}</p> : null}
      <button type="button" onClick={onLogoutClick} disabled={loading}>
        {loading ? "Cerrando sesión…" : "Cerrar sesión"}
      </button>
    </main>
  );
}
