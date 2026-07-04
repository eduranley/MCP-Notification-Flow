import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiJson, hasActiveSession } from "../lib/api.js";

export default function SignupPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [loading, setLoading] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let cancelled = false;

    async function checkSession() {
      try {
        if (!cancelled && (await hasActiveSession())) {
          navigate("/notifications", { replace: true });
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
  }, [navigate]);

  function parseSignupError(err) {
    const message = err.message ?? "";
    if (
      err.status === 400 &&
      message.toLowerCase().includes("already exists")
    ) {
      return "El correo ya está registrado";
    }
    return message || "No se pudo crear la cuenta";
  }

  async function handleSignup(event) {
    event.preventDefault();
    setLoading(true);
    setError("");

    try {
      await apiJson("/users/signup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email,
          password,
          full_name: fullName.trim() || undefined,
        }),
      });

      navigate("/auth", {
        replace: true,
        state: { message: "Cuenta creada correctamente. Inicia sesión." },
      });
    } catch (err) {
      setError(parseSignupError(err));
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
      <h1>Crear cuenta</h1>
      <p>Regístrate para gestionar tus notificaciones.</p>

      <form className="auth-form" onSubmit={handleSignup}>
        <label htmlFor="fullName">Nombre completo (opcional)</label>
        <input
          id="fullName"
          type="text"
          autoComplete="name"
          value={fullName}
          onChange={(e) => setFullName(e.target.value)}
        />

        <label htmlFor="signupEmail">Correo</label>
        <input
          id="signupEmail"
          type="email"
          autoComplete="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          required
        />

        <label htmlFor="signupPassword">Contraseña</label>
        <input
          id="signupPassword"
          type="password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={8}
        />

        {error ? <p className="auth-error">{error}</p> : null}

        <button type="submit" disabled={loading}>
          {loading ? "Creando cuenta…" : "Registrarse"}
        </button>
      </form>

      <p className="auth-link">
        ¿Ya tienes cuenta? <Link to="/auth">Inicia sesión</Link>
      </p>
    </main>
  );
}
