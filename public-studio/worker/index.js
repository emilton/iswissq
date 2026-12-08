// A fixed origin and explicit routes keep this from becoming an open proxy.
const routes = [
  ["GET", /^\/(?:index\.html|login|app\.(?:js|css)|login\.js|upload\.js|surface-preview\.js|favicon\.svg|share\.css|workflow\.(?:html|css))?$/],
  ["GET", /^\/api\/(?:meta|projects)$/],
  ["GET", /^\/api\/projects\/[a-f0-9]{32}(?:\/image)?$/],
  ["GET", /^\/api\/jobs\/[a-f0-9]{32}(?:\/files\/[A-Za-z0-9_.-]+)?$/],
  ["GET", /^\/d\/[A-Za-z0-9_-]{22}(?:\/(?:preview|download))?$/],
  ["POST", /^\/api\/(?:login|logout|projects|upload-events|examples\/(?:landscape|portrait|square|styled))$/],
  ["POST", /^\/api\/projects\/[a-f0-9]{32}\/jobs$/],
  ["POST", /^\/api\/jobs\/[a-f0-9]{32}\/(?:cancel|download-link)$/],
  ["PUT", /^\/api\/projects\/[a-f0-9]{32}$/],
  ["DELETE", /^\/api\/projects\/[a-f0-9]{32}$/],
];

function reply(message, status, extra = {}) {
  return new Response(message, {status, headers: {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", ...extra}});
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (!env.STUDIO_ORIGIN || !env.STUDIO_GATEWAY_TOKEN || url.hostname !== env.STUDIO_PUBLIC_HOST)
      return reply("The studio is temporarily unavailable.", 503);
    const origin = new URL(env.STUDIO_ORIGIN);
    if (origin.protocol !== "https:" || !origin.hostname.endsWith(".ts.net") || origin.username || origin.password || origin.search || origin.hash)
      return reply("The studio is temporarily unavailable.", 503);
    const method = request.method === "HEAD" ? "GET" : request.method;
    if (!routes.some(([verb, pattern]) => verb === method && pattern.test(url.pathname)))
      return reply("Page not found", 404);
    if (!["GET", "HEAD"].includes(request.method) &&
        (request.headers.get("Origin") !== url.origin || request.headers.get("Sec-Fetch-Site") === "cross-site"))
      return reply("Open iSwissQ directly to make changes.", 403);
    if (Number(request.headers.get("Content-Length") || 0) > 42 * 1024 * 1024)
      return reply("This upload is too large. Choose an image under 40 MB.", 413);
    const headers = new Headers({"X-iSwissQ-Gateway": env.STUDIO_GATEWAY_TOKEN, "Cache-Control": "no-cache"});
    for (const name of ["Content-Type", "Content-Length", "Accept", "Range", "If-Range", "If-None-Match", "If-Modified-Since", "Origin", "Sec-Fetch-Site"])
      if (request.headers.has(name)) headers.set(name, request.headers.get(name));
    const cookies = (request.headers.get("Cookie") || "").split(";").map(c => c.trim())
      .filter(c => /^(?:iswissq_session|iswissq_return)=/.test(c));
    if (cookies.length) headers.set("Cookie", cookies.join("; "));
    try {
      const upstream = await fetch(env.STUDIO_ORIGIN.replace(/\/$/, "") + url.pathname + url.search, {
        method: request.method, headers,
        body: ["GET", "HEAD"].includes(request.method) ? undefined : request.body,
        redirect: "manual", cf: {cacheTtl: 0, cacheEverything: false},
      });
      const response = new Response(request.method === "HEAD" ? null : upstream.body, upstream);
      const location = response.headers.get("Location");
      if (location && (!location.startsWith("/") || location.startsWith("//") || location.includes("\\")))
        return reply("The studio is temporarily unavailable.", 502);
      response.headers.set("Cache-Control", "private, no-store");
      response.headers.set("CDN-Cache-Control", "no-store");
      response.headers.set("Cloudflare-CDN-Cache-Control", "no-store");
      response.headers.set("Strict-Transport-Security", "max-age=31536000");
      response.headers.set("X-Robots-Tag", "noindex, nofollow, noarchive, noimageindex");
      response.headers.set("Referrer-Policy", "no-referrer");
      response.headers.delete("Server");
      return response;
    } catch {
      return reply("The studio is temporarily unavailable. Please try again shortly.", 502);
    }
  },
};
