import { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { hasActiveSession } from "../lib/api.js";

export default function ProtectedRoute({ children }) {
  const [status, setStatus] = useState("loading");

  useEffect(() => {
    let cancelled = false;

    async function checkSession() {
      const active = await hasActiveSession();
      if (!cancelled) {
        setStatus(active ? "authenticated" : "unauthenticated");
      }
    }

    checkSession();
    return () => {
      cancelled = true;
    };
  }, []);

  if (status === "loading") {
    return (
      <main className="auth-page">
        <p>Verificando sesión…</p>
      </main>
    );
  }

  if (status === "unauthenticated") {
    return <Navigate to="/auth" replace />;
  }

  return children;
}
