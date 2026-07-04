const API_BASE = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000/api/v1").replace(
  /\/$/,
  ""
);

const CSRF_COOKIE = "csrf_token";
const CSRF_HEADER = "X-CSRF-Token";
const MUTATING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);
const AUTH_FAILURE_EVENT = "auth:session-expired";

const NO_REFRESH_PATHS = ["/login/refresh", "/login/access-token"];

/** @type {Promise<boolean> | null} */
let refreshPromise = null;

export function getCookie(name) {
  const match = document.cookie.match(
    new RegExp(`(?:^|; )${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}=([^;]*)`)
  );
  return match ? decodeURIComponent(match[1]) : null;
}

export function isRefreshInProgress() {
  return refreshPromise !== null;
}

function shouldAttachCsrf(method) {
  return MUTATING_METHODS.has(method.toUpperCase());
}

function shouldAttemptRefresh(path) {
  return !NO_REFRESH_PATHS.some((segment) => path.includes(segment));
}

function buildHeaders(options, method) {
  const headers = new Headers(options.headers ?? {});

  if (shouldAttachCsrf(method)) {
    const csrfToken = getCookie(CSRF_COOKIE);
    if (csrfToken) {
      headers.set(CSRF_HEADER, csrfToken);
    }
  }

  return headers;
}

function resolveUrl(path) {
  return path.startsWith("http") ? path : `${API_BASE}${path.startsWith("/") ? path : `/${path}`}`;
}

function notifyAuthFailure() {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(AUTH_FAILURE_EVENT));
  }
}

async function performRefresh() {
  const headers = new Headers();
  const csrfToken = getCookie(CSRF_COOKIE);
  if (csrfToken) {
    headers.set(CSRF_HEADER, csrfToken);
  }

  try {
    const response = await fetch(resolveUrl("/login/refresh"), {
      method: "POST",
      credentials: "include",
      headers,
    });
    return response.ok;
  } catch {
    return false;
  }
}

/**
 * Single shared refresh: concurrent 401s await the same promise, not parallel refreshes.
 */
function refreshAccessToken() {
  if (!refreshPromise) {
    refreshPromise = performRefresh().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

function createRequestConfig(options, method) {
  return {
    ...options,
    method,
    credentials: "include",
    headers: buildHeaders(options, method),
  };
}

/**
 * Fetch wrapper with credentials, CSRF for mutating requests, and 401 refresh retry.
 * @param {string} path
 * @param {RequestInit & { _authRetried?: boolean }} options
 */
export async function apiFetch(path, options = {}) {
  const { _authRetried = false, ...fetchOptions } = options;
  const method = (fetchOptions.method ?? "GET").toUpperCase();
  const url = resolveUrl(path);
  const requestConfig = createRequestConfig(fetchOptions, method);

  let response = await fetch(url, requestConfig);

  if (
    response.status === 401 &&
    shouldAttemptRefresh(path) &&
    !_authRetried
  ) {
    const refreshed = await refreshAccessToken();

    if (refreshed) {
      return apiFetch(path, { ...fetchOptions, _authRetried: true });
    }

    notifyAuthFailure();
  }

  return response;
}

export async function apiJson(path, options = {}) {
  const response = await apiFetch(path, options);

  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch {
      // ignore non-json error bodies
    }
    const error = new Error(
      typeof detail === "string" ? detail : JSON.stringify(detail)
    );
    error.status = response.status;
    throw error;
  }

  if (response.status === 204) {
    return null;
  }

  return response.json();
}

/** Returns true when the access cookie (or refresh flow) yields a valid session. */
export async function hasActiveSession() {
  try {
    const response = await apiFetch("/users/me");
    return response.ok;
  } catch {
    return false;
  }
}

export { API_BASE, AUTH_FAILURE_EVENT, CSRF_COOKIE, CSRF_HEADER };
