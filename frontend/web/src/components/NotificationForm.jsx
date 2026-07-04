const CHANNEL_OPTIONS = [
  { value: "email", label: "Email" },
  { value: "sms", label: "SMS" },
  { value: "push", label: "Push Notification" },
];

const SMS_MAX_LENGTH = 160;

const EMPTY_FORM = {
  title: "",
  content: "",
  channel: "email",
  recipient: "",
};

export function emptyNotificationForm() {
  return { ...EMPTY_FORM };
}

export function notificationToForm(notification) {
  return {
    title: notification.title ?? "",
    content: notification.content ?? "",
    channel: notification.channel ?? "email",
    recipient: notification.recipient ?? "",
  };
}

export function validateNotificationForm(form, { isEdit = false } = {}) {
  if (!form.title.trim()) {
    return "El título es obligatorio";
  }
  if (!form.content.trim()) {
    return "El contenido es obligatorio";
  }
  if (!isEdit) {
    if (form.channel === "sms" && !form.recipient.trim()) {
      return "El teléfono es obligatorio para SMS";
    }
    if (form.channel === "push" && !form.recipient.trim()) {
      return "El token de dispositivo es obligatorio para Push";
    }
    if (form.channel === "sms" && form.content.length > SMS_MAX_LENGTH) {
      return `El contenido SMS no puede superar ${SMS_MAX_LENGTH} caracteres`;
    }
  }
  return "";
}

export default function NotificationForm({
  form,
  onChange,
  onSubmit,
  onCancel,
  loading = false,
  isEdit = false,
}) {
  const validationError = validateNotificationForm(form, { isEdit });
  const smsLength = form.content.length;

  return (
    <form className="notification-form auth-form" onSubmit={onSubmit}>
      <h2>{isEdit ? "Editar notificación" : "Nueva notificación"}</h2>

      <label htmlFor="notification-title">Título</label>
      <input
        id="notification-title"
        type="text"
        value={form.title}
        onChange={(e) => onChange({ ...form, title: e.target.value })}
        required
      />

      <label htmlFor="notification-content">Contenido</label>
      <textarea
        id="notification-content"
        rows={4}
        value={form.content}
        onChange={(e) => onChange({ ...form, content: e.target.value })}
        required
      />
      {form.channel === "sms" && !isEdit ? (
        <p className="form-hint">
          {smsLength}/{SMS_MAX_LENGTH} caracteres
        </p>
      ) : null}

      {!isEdit ? (
        <>
          <label htmlFor="notification-channel">Canal</label>
          <select
            id="notification-channel"
            value={form.channel}
            onChange={(e) =>
              onChange({ ...form, channel: e.target.value, recipient: "" })
            }
          >
            {CHANNEL_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>

          {form.channel === "email" ? (
            <p className="form-hint">
              Se enviará a tu correo registrado al crear la notificación.
            </p>
          ) : null}

          {form.channel === "sms" ? (
            <>
              <label htmlFor="notification-recipient">Teléfono</label>
              <input
                id="notification-recipient"
                type="tel"
                placeholder="+5491112345678"
                value={form.recipient}
                onChange={(e) =>
                  onChange({ ...form, recipient: e.target.value })
                }
                required
              />
            </>
          ) : null}

          {form.channel === "push" ? (
            <>
              <label htmlFor="notification-recipient">Token de dispositivo</label>
              <input
                id="notification-recipient"
                type="text"
                placeholder="Token FCM/APNs"
                value={form.recipient}
                onChange={(e) =>
                  onChange({ ...form, recipient: e.target.value })
                }
                required
              />
            </>
          ) : null}
        </>
      ) : (
        <p className="form-hint">
          Solo puedes editar título y contenido. El canal no se modifica tras el
          envío.
        </p>
      )}

      <div className="form-actions">
        <button type="submit" disabled={loading || Boolean(validationError)}>
          {loading ? "Guardando…" : isEdit ? "Guardar cambios" : "Crear y enviar"}
        </button>
        {onCancel ? (
          <button
            type="button"
            className="button-secondary"
            onClick={onCancel}
            disabled={loading}
          >
            Cancelar
          </button>
        ) : null}
      </div>
    </form>
  );
}
