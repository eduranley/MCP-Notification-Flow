import { useEffect } from "react";
import { Navigate, Route, Routes, useNavigate } from "react-router-dom";
import "./App.css";
import { AUTH_FAILURE_EVENT } from "./lib/api.js";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import AuthPage from "./routes/auth.jsx";
import NotificationsPage from "./pages/NotificationsPage.jsx";
import SignupPage from "./pages/SignupPage.jsx";

function SessionExpiryListener() {
  const navigate = useNavigate();

  useEffect(() => {
    const onSessionExpired = () => navigate("/auth", { replace: true });
    window.addEventListener(AUTH_FAILURE_EVENT, onSessionExpired);
    return () => window.removeEventListener(AUTH_FAILURE_EVENT, onSessionExpired);
  }, [navigate]);

  return null;
}

export default function App() {
  return (
    <>
      <SessionExpiryListener />
      <Routes>
        <Route path="/" element={<Navigate to="/notifications" replace />} />
        <Route path="/auth" element={<AuthPage />} />
        <Route path="/auth/registro" element={<SignupPage />} />
        <Route
          path="/notifications"
          element={
            <ProtectedRoute>
              <NotificationsPage />
            </ProtectedRoute>
          }
        />
        <Route path="*" element={<Navigate to="/auth" replace />} />
      </Routes>
    </>
  );
}
