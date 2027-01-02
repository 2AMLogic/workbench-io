// A single write-only endpoint. Never include an address or provider error in a response or log.
const headers = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
};
const fail = (status, message, extra = {}) =>
  Response.json({ ok: false, message }, { status, headers: { ...headers, ...extra } });

function address(value) {
  if (typeof value !== "string") return null;
  const email = value.trim().toLowerCase();
  const [local, domain, extra] = email.split("@");
  if (email.length > 254 || extra !== undefined || !local || local.length > 64 || !domain) return null;
  if (!/^[a-z0-9.!#$%&'*+/=?^_`{|}~-]+$/.test(local) || local.startsWith(".") ||
      local.endsWith(".") || local.includes("..")) return null;
  const labels = domain.split(".");
  if (labels.length < 2 || labels.some(s => !/^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/.test(s))) return null;
  return email;
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/api/signup") return fail(404, "Page not found.");
    if (request.method !== "POST") return fail(405, "Use the signup form.", { Allow: "POST" });
    if (request.headers.get("origin") !== url.origin || url.search) {
      return fail(403, "Please submit the form on the product page.");
    }
    if (request.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== "application/json") {
      return fail(415, "Please use the signup form.");
    }
    const size = Number(request.headers.get("content-length"));
    if (!Number.isInteger(size) || size <= 0 || size > 1024) return fail(413, "Check the length of your email.");
    let data;
    try {
      data = await request.json();
    } catch {
      return fail(400, "Please submit the form again.");
    }
    const email = data && Object.keys(data).length === 1 && address(data.email);
    if (!email) return fail(400, "Enter a valid email address.");
    try {
      const limit = await env.SIGNUPS.limit({ key: request.headers.get("CF-Connecting-IP") || "local" });
      if (!limit.success) return fail(429, "Too many attempts. Try again in a minute.", { "Retry-After": "60" });
      const result = await env.DB.prepare(
        "INSERT INTO launch_signups(email, notice_version) VALUES (?, 1) ON CONFLICT(email) DO NOTHING"
      ).bind(email).run();
      if (!result.success) throw new Error("Write failed");
      return Response.json({ ok: true }, { headers });
    } catch {
      return fail(503, "We couldn’t save your email. Please try again later.");
    }
  },
};
