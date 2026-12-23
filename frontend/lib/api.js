// Small helper for calling the backend. All paths are relative to /api.
export async function api(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (res.status === 204) return null;
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    let message = "Something went wrong. Try again.";
    if (res.status === 422) {
      message = "Check your details: the username needs 3 to 30 lowercase letters, numbers or underscores, and the password at least 8 characters.";
    } else if (typeof body.detail === "string") {
      message = body.detail;
    }
    const error = new Error(message);
    error.status = res.status;
    throw error;
  }
  return body;
}

// Address of the live chat connection.
export function socketUrl() {
  const { protocol, hostname, port, host } = window.location;
  const scheme = protocol === "https:" ? "wss" : "ws";
  // Local development: the Next.js dev server on port 3000 cannot forward WebSockets,
  // so connect straight to the backend on port 8000.
  if (port === "3000") return `${scheme}://${hostname}:8000/api/ws`;
  return `${scheme}://${host}/api/ws`;
}
