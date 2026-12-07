// RDFX click counter - Cloudflare Worker (free plan). Counts button clicks per message, stores NO personal data.
// Link format: https://<worker>/go?t=<message id>&k=<kind>&r=<ref>&u=<destination>
// Bindings needed: KV namespace CLICKS. Secrets: BOT_TOKEN, ADMIN_CHAT_ID, STATS_KEY.
const ALLOWED = ["t.me", "tally.so", "instagram.com", "www.instagram.com", "youtube.com", "www.youtube.com", "youtu.be", "tiktok.com", "www.tiktok.com"];
const BOT_RE = /bot|crawler|spider|preview|facebookexternalhit|slurp/i;
const day = (d = new Date()) => d.toISOString().slice(0, 10);

export async function summarise(env) {
  const rows = {};
  const now = Date.now();
  let cursor;
  do {
    const page = await env.CLICKS.list({ prefix: "d:", cursor });
    for (const k of page.keys) {
      const [, date, ...rest] = k.name.split(":");
      const tag = rest.join(":");
      const n = parseInt(await env.CLICKS.get(k.name), 10) || 0;
      const age = (now - Date.parse(date)) / 864e5;
      const r = (rows[tag] ||= { d7: 0, d30: 0, total: 0 });
      r.total += n;
      if (age <= 30) r.d30 += n;
      if (age <= 7) r.d7 += n;
    }
    cursor = page.list_complete ? undefined : page.cursor;
  } while (cursor);
  return Object.entries(rows).sort((a, b) => b[1].d7 - a[1].d7 || b[1].total - a[1].total);
}

const esc = (s) => s.replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

export async function digest(env) {
  const rows = await summarise(env);
  const lines = rows.slice(0, 15).map(([t, r]) => `${esc(t)}: ${r.d7} (7d) | ${r.d30} (30d)`);
  const text = "<b>RDFX clicks - last 7 days</b>\n" + (lines.join("\n") || "No clicks yet.");
  await fetch(`https://api.telegram.org/bot${env.BOT_TOKEN}/sendMessage`, {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ chat_id: env.ADMIN_CHAT_ID, text, parse_mode: "HTML" }),
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname === "/stats") {
      if (!env.STATS_KEY || url.searchParams.get("key") !== env.STATS_KEY) return new Response("Not found", { status: 404 });
      const rows = await summarise(env);
      const body = "<table border=1 cellpadding=6><tr><th>Message</th><th>7d</th><th>30d</th><th>Total</th></tr>" +
        rows.map(([t, r]) => `<tr><td>${esc(t)}</td><td>${r.d7}</td><td>${r.d30}</td><td>${r.total}</td></tr>`).join("") + "</table>";
      return new Response(body, { headers: { "content-type": "text/html" } });
    }
    if (url.pathname !== "/go") return new Response("Not found", { status: 404 });
    let dest;
    try { dest = new URL(url.searchParams.get("u") || ""); } catch { return new Response("Bad link", { status: 400 }); }
    if (dest.protocol !== "https:" || !ALLOWED.includes(dest.hostname)) return new Response("Bad link", { status: 400 });
    const ua = request.headers.get("user-agent") || "";
    if (request.method === "GET" && !BOT_RE.test(ua)) {
      const tag = (url.searchParams.get("t") || "unknown").replace(/[^\w.-]/g, "").slice(0, 60) || "unknown";
      const key = `d:${day()}:${tag}`;
      const n = parseInt(await env.CLICKS.get(key), 10) || 0;
      await env.CLICKS.put(key, String(n + 1), { expirationTtl: 400 * 86400 });
    }
    return Response.redirect(dest.toString(), 302);
  },
  async scheduled(event, env) { await digest(env); },
};
