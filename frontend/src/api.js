export async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || data.message || data.error || msg;
    } catch {
      try {
        const text = await res.text();
        if (text) msg = text.slice(0, 200);
      } catch {
        /* ignore */
      }
    }
    const err = new Error(msg);
    err.status = res.status;
    throw err;
  }
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) return res.json();
  return res;
}

export function get(path) {
  return api(path);
}

export function post(path, body) {
  return api(path, { method: "POST", body: JSON.stringify(body) });
}

export function put(path, body) {
  return api(path, { method: "PUT", body: JSON.stringify(body) });
}

export function del(path) {
  return api(path, { method: "DELETE" });
}
