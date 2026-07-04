import { useCallback, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import NotificationForm, {
  emptyNotificationForm,
  notificationToForm,
  validateNotificationForm,
} from "../components/NotificationForm.jsx";
import { apiJson } from "../lib/api.js";
import { handleLogout } from "../routes/auth.jsx";

const CHANNEL_LABELS = {
  email: "Email",
  sms: "SMS",
  push: "Push",
};

const STATUS_LABELS = {
  pending: "Pendiente",
  sent: "Enviada",
  failed: "Fallida",
};

function formatDate(value) {
  if (!value) return "";
  return new Date(value).toLocaleString("es-ES", {
    dateStyle: "short",
    timeStyle: "short",
  });
}

function parseApiError(err) {
  return err.message ?? "Ocurrió un error";
}

export default function NotificationsPage() {
  const navigate = useNavigate();
  const [notifications, setNotifications] = useState([]);
  const [listLoading, setListLoading] = useState(true);
  const [actionLoading, setActionLoading] = useState(false);
  const [logoutLoading, setLogoutLoading] = useState(false);
  const [error, setError] = useState("");
  const [formMode, setFormMode] = useState(null);
  const [editingId, setEditingId] = useState(null);
  const [form, setForm] = useState(emptyNotificationForm());

  const loadNotifications = useCallback(async () => {
    setListLoading(true);
    setError("");
    try {
      const data = await apiJson("/notifications/");
      setNotifications(data.data ?? []);
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setListLoading(false);
    }
  }, []);

  useEffect(() => {
    loadNotifications();
  }, [loadNotifications]);

  function openCreateForm() {
    setFormMode("create");
    setEditingId(null);
    setForm(emptyNotificationForm());
    setError("");
  }

  function openEditForm(notification) {
    setFormMode("edit");
    setEditingId(notification.id);
    setForm(notificationToForm(notification));
    setError("");
  }

  function closeForm() {
    setFormMode(null);
    setEditingId(null);
    setForm(emptyNotificationForm());
  }

  async function handleCreate(event) {
    event.preventDefault();
    const validationError = validateNotificationForm(form);
    if (validationError) {
      setError(validationError);
      return;
    }

    setActionLoading(true);
    setError("");
    try {
      const payload = {
        title: form.title.trim(),
        content: form.content.trim(),
        channel: form.channel,
      };
      if (form.channel !== "email") {
        payload.recipient = form.recipient.trim();
      }

      await apiJson("/notifications/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });

      closeForm();
      await loadNotifications();
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setActionLoading(false);
    }
  }

  async function handleUpdate(event) {
    event.preventDefault();
    const validationError = validateNotificationForm(form, { isEdit: true });
    if (validationError) {
      setError(validationError);
      return;
    }

    setActionLoading(true);
    setError("");
    try {
      await apiJson(`/notifications/${editingId}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title: form.title.trim(),
          content: form.content.trim(),
        }),
      });

      closeForm();
      await loadNotifications();
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setActionLoading(false);
    }
  }

  async function handleDelete(notification) {
    const confirmed = window.confirm(
      `¿Eliminar la notificación "${notification.title}"?`
    );
    if (!confirmed) return;

    setActionLoading(true);
    setError("");
    try {
      await apiJson(`/notifications/${notification.id}`, { method: "DELETE" });
      if (editingId === notification.id) {
        closeForm();
      }
      await loadNotifications();
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setActionLoading(false);
    }
  }

  async function onLogoutClick() {
    setLogoutLoading(true);
    setError("");
    try {
      await handleLogout();
      navigate("/auth", { replace: true });
    } catch (err) {
      setError(parseApiError(err));
    } finally {
      setLogoutLoading(false);
    }
  }

  return (
    <div className="notifications-layout">
      <header className="notifications-header">
        <div>
          <h1>Centro de Notificaciones</h1>
          <p>Gestiona y envía tus notificaciones por distintos canales.</p>
        </div>
        <div className="notifications-header-actions">
          <button type="button" onClick={openCreateForm} disabled={actionLoading}>
            Nueva notificación
          </button>
          <button
            type="button"
            className="button-secondary"
            onClick={onLogoutClick}
            disabled={logoutLoading}
          >
            {logoutLoading ? "Cerrando sesión…" : "Cerrar sesión"}
          </button>
        </div>
      </header>

      {error ? <p className="auth-error page-error">{error}</p> : null}

      {formMode ? (
        <section className="notifications-panel">
          <NotificationForm
            form={form}
            onChange={setForm}
            onSubmit={formMode === "edit" ? handleUpdate : handleCreate}
            onCancel={closeForm}
            loading={actionLoading}
            isEdit={formMode === "edit"}
          />
        </section>
      ) : null}

      <section className="notifications-list-section">
        <h2>Mis notificaciones</h2>

        {listLoading ? <p className="list-message">Cargando notificaciones…</p> : null}

        {!listLoading && notifications.length === 0 ? (
          <p className="list-message">No hay notificaciones. Crea la primera.</p>
        ) : null}

        {!listLoading && notifications.length > 0 ? (
          <ul className="notifications-list">
            {notifications.map((notification) => (
              <li key={notification.id} className="notification-card">
                <div className="notification-card-header">
                  <h3>{notification.title}</h3>
                  <span className={`channel-badge channel-${notification.channel}`}>
                    {CHANNEL_LABELS[notification.channel] ?? notification.channel}
                  </span>
                </div>

                <p className="notification-content">{notification.content}</p>

                <div className="notification-meta">
                  <span className={`status-badge status-${notification.status}`}>
                    {STATUS_LABELS[notification.status] ?? notification.status}
                  </span>
                  <span>{formatDate(notification.created_at)}</span>
                  {notification.recipient ? (
                    <span>Destino: {notification.recipient}</span>
                  ) : null}
                </div>

                {notification.latest_delivery?.details?.error ? (
                  <p className="delivery-error">
                    {notification.latest_delivery.details.error}
                  </p>
                ) : null}

                <div className="notification-actions">
                  <button
                    type="button"
                    className="button-secondary"
                    onClick={() => openEditForm(notification)}
                    disabled={actionLoading}
                  >
                    Editar
                  </button>
                  <button
                    type="button"
                    className="button-danger"
                    onClick={() => handleDelete(notification)}
                    disabled={actionLoading}
                  >
                    Eliminar
                  </button>
                </div>
              </li>
            ))}
          </ul>
        ) : null}
      </section>
    </div>
  );
}
