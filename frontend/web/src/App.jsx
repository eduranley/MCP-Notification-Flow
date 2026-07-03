import { useCallback, useEffect, useState } from "react";
import "./App.css";
import { AUTH_FAILURE_EVENT } from "./lib/api.js";
import AuthPage from "./routes/auth.jsx";
import NotificationsPage from "./pages/NotificationsPage.jsx";
function getPath() {
  return window.location.pathname.replace(/\/$/, "") || "/";
}

function navigate(to) {
  const path = to.startsWith("/") ? to : `/${to}`;
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export default function App() {
  const [path, setPath] = useState(getPath);

  useEffect(() => {
    const onPopState = () => setPath(getPath());
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  useEffect(() => {
    const onSessionExpired = () => navigate("/auth");
    window.addEventListener(AUTH_FAILURE_EVENT, onSessionExpired);
    return () => window.removeEventListener(AUTH_FAILURE_EVENT, onSessionExpired);
  }, []);

  const goToNotifications = useCallback(() => navigate("/notifications"), []);
  const goToAuth = useCallback(() => navigate("/auth"), []);

  if (path === "/notifications") {
    return <NotificationsPage onLoggedOut={goToAuth} />;
  }

  return <AuthPage onAuthenticated={goToNotifications} />;
}
