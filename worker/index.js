// Insurab Social Automation - Cloudflare Worker (free tier)
// Telegram intake -> GitHub Action creates design -> preview -> Yes -> queue
// Queue slots Asia/Dubai: 09:00 12:00 15:00 18:00 21:00 (UTC 05,08,11,14,17)
// Secrets (wrangler secret put): TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
// TELEGRAM_CHANNEL, GITHUB_TOKEN, GITHUB_REPO (owner/repo), CALLBACK_SECRET,
// META_PAGE_TOKEN, META_PAGE_ID, IG_USER_ID
// KV binding: QUEUE

const STYLES = {
  "/carousel": "carousel",   // Style 1 blue grid carousel v4
  "/carousel2": "carousel2", // Style 2 type-led carousel designer v1
  "/table": "table",         // Style 3 table poster v2
  "/poster": "poster",       // Style 4 photo poster yellow highlight
};
const SLOT_UTC_HOURS = [5, 8, 11, 14, 17];

export function nextSlot(from = new Date()) {
  const d = new Date(from);
  for (let add = 0; add < 3; add++) {
    for (const h of SLOT_UTC_HOURS) {
      const slot = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate() + add, h, 0, 0));
      if (slot > from) return slot;
    }
  }
}

async function tg(env, method, body) {
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_BOT_TOKEN}/${method}`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
  return r.json();
}

async function dispatchCreate(env, job) {
  // GitHub Actions workflow_dispatch: create-post.yml does the design work
  const r = await fetch(`https://api.github.com/repos/${env.GITHUB_REPO}/actions/workflows/create-post.yml/dispatches`, {
    method: "POST",
    headers: { authorization: `Bearer ${env.GITHUB_TOKEN}`, accept: "application/vnd.github+json", "user-agent": "insurab-social" },
    body: JSON.stringify({ ref: "main", inputs: { url: job.url, style: job.style, job_id: job.id } }),
  });
  if (!r.ok) throw new Error(`GitHub dispatch failed ${r.status}`);
}

export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    // Serve design images stored in KV (no WordPress upload needed)
    if (url.pathname.startsWith("/img/")) {
      const key = "img:" + url.pathname.slice(5);
      const data = await env.QUEUE.get(key, "arrayBuffer");
      if (!data) return new Response("not found", { status: 404 });
      return new Response(data, { headers: { "content-type": "image/jpeg", "cache-control": "public, max-age=604800" } });
    }
    if (url.pathname === "/setup-webhook") {
      const me = await tg(env, "getMe", {});
      const set = await tg(env, "setWebhook", { url: url.origin + "/telegram" });
      const info = await tg(env, "getWebhookInfo", {});
      return Response.json({ bot: me.result?.username, set_ok: set.ok, webhook: info.result?.url, pending: info.result?.pending_update_count, last_error: info.result?.last_error_message || null });
    }
    // GitHub Action calls back with finished preview
    if (url.pathname === "/preview-ready" && req.method === "POST") {
      if (req.headers.get("x-callback-secret") !== env.CALLBACK_SECRET)
        return new Response("no", { status: 401 });
      const { job_id, images_b64, caption } = await req.json();
      const image_urls = [];
      for (let i = 0; i < images_b64.length; i++) {
        const bin = atob(images_b64[i]);
        const bytes = new Uint8Array(bin.length);
        for (let j = 0; j < bin.length; j++) bytes[j] = bin.charCodeAt(j);
        await env.QUEUE.put(`img:${job_id}/${i}.jpg`, bytes.buffer, { expirationTtl: 60*60*24*30 });
        image_urls.push(`${url.origin}/img/${job_id}/${i}.jpg`);
      }
      const job = JSON.parse(await env.QUEUE.get(`job:${job_id}`) || "null");
      if (!job) return new Response("no job", { status: 404 });
      job.status = "preview"; job.image_urls = image_urls; job.caption = caption;
      await env.QUEUE.put(`job:${job_id}`, JSON.stringify(job));
      const media = image_urls.map((u, i) => ({ type: "photo", media: u, ...(i === 0 ? { caption } : {}) }));
      if (media.length === 1) await tg(env, "sendPhoto", { chat_id: env.TELEGRAM_CHAT_ID, photo: image_urls[0], caption });
      else await tg(env, "sendMediaGroup", { chat_id: env.TELEGRAM_CHAT_ID, media });
      await tg(env, "sendMessage", {
        chat_id: env.TELEGRAM_CHAT_ID, text: "Queue this post?",
        reply_markup: { inline_keyboard: [[
          { text: "Yes, queue it", callback_data: `yes:${job_id}` },
          { text: "Skip", callback_data: `skip:${job_id}` },
        ]] },
      });
      return new Response("ok");
    }

    if (url.pathname !== "/telegram") return new Response("Insurab social automation");
    const update = await req.json();

    if (update.callback_query) {
      const [action, jobId] = update.callback_query.data.split(":");
      const job = JSON.parse(await env.QUEUE.get(`job:${jobId}`) || "null");
      if (job && action === "yes") {
        const queued = JSON.parse(await env.QUEUE.get("queue") || "[]");
        const last = queued.length ? new Date(queued[queued.length - 1].slot) : new Date();
        job.slot = nextSlot(new Date(Math.max(Date.now(), last.getTime()))).toISOString();
        job.status = "queued"; queued.push(job);
        await env.QUEUE.put("queue", JSON.stringify(queued));
        await tg(env, "sendMessage", { chat_id: env.TELEGRAM_CHAT_ID,
          text: `Queued. Posts ${new Date(job.slot).toLocaleString("en-GB", { timeZone: "Asia/Dubai" })} Dubai time. Queue size ${queued.length}.` });
      } else if (job) {
        await tg(env, "sendMessage", { chat_id: env.TELEGRAM_CHAT_ID, text: "Skipped. Nothing will post." });
      }
      await env.QUEUE.delete(`job:${jobId}`);
      return new Response("ok");
    }

    const msg = update.message;
    if (!msg || String(msg.chat.id) !== String(env.TELEGRAM_CHAT_ID)) return new Response("ok");
    const text = (msg.text || "").trim();
    if (text === "/queue") {
      const q = JSON.parse(await env.QUEUE.get("queue") || "[]");
      await tg(env, "sendMessage", { chat_id: msg.chat.id,
        text: q.length ? q.map((j, i) => `${i + 1}. ${j.style} ${j.url} -> ${j.slot}`).join("\n") : "Queue is empty." });
      return new Response("ok");
    }
    const m = text.match(/^(\/\w+)\s+(https:\/\/insurab\.com\/\S+)/);
    if (!m || !STYLES[m[1]]) {
      await tg(env, "sendMessage", { chat_id: msg.chat.id,
        text: "Send: /carousel URL, /carousel2 URL, /table URL or /poster URL. /queue shows waiting posts." });
      return new Response("ok");
    }
    const job = { id: crypto.randomUUID(), style: STYLES[m[1]], url: m[2], status: "creating", created: new Date().toISOString() };
    await env.QUEUE.put(`job:${job.id}`, JSON.stringify(job));
    await dispatchCreate(env, job);
    await tg(env, "sendMessage", { chat_id: msg.chat.id, text: `Creating ${job.style} post. Preview will come here for your Yes.` });
    return new Response("ok");
  },

  // Cron: 0 5,8,11,14,17 * * *  (9am-9pm Dubai)
  async scheduled(event, env) {
    const q = JSON.parse(await env.QUEUE.get("queue") || "[]");
    if (!q.length) return;
    const job = q[0];
    if (new Date(job.slot) > new Date()) return;
    const results = [];
    // Telegram channel
    try {
      const media = job.image_urls.map((u, i) => ({ type: "photo", media: u, ...(i === 0 ? { caption: job.caption } : {}) }));
      if (media.length === 1) await tg(env, "sendPhoto", { chat_id: env.TELEGRAM_CHANNEL, photo: job.image_urls[0], caption: job.caption });
      else await tg(env, "sendMediaGroup", { chat_id: env.TELEGRAM_CHANNEL, media });
      results.push("Telegram ok");
    } catch (e) { results.push("Telegram failed"); }
    // Facebook Page + Instagram via Meta Graph (tokens in secrets)
    if (env.META_PAGE_TOKEN && env.META_PAGE_ID) {
      try {
        await fetch(`https://graph.facebook.com/v21.0/${env.META_PAGE_ID}/photos`, {
          method: "POST", headers: { "content-type": "application/json" },
          body: JSON.stringify({ url: job.image_urls[0], caption: job.caption, access_token: env.META_PAGE_TOKEN }),
        });
        results.push("Facebook sent");
      } catch { results.push("Facebook failed"); }
    }
    if (env.META_PAGE_TOKEN && env.IG_USER_ID) {
      try {
        let containerId;
        if (job.image_urls.length === 1) {
          const c = await (await fetch(`https://graph.facebook.com/v21.0/${env.IG_USER_ID}/media`, {
            method: "POST", headers: { "content-type": "application/json" },
            body: JSON.stringify({ image_url: job.image_urls[0], caption: job.caption, access_token: env.META_PAGE_TOKEN }),
          })).json();
          containerId = c.id;
        } else {
          const children = [];
          for (const u of job.image_urls.slice(0, 10)) {
            const c = await (await fetch(`https://graph.facebook.com/v21.0/${env.IG_USER_ID}/media`, {
              method: "POST", headers: { "content-type": "application/json" },
              body: JSON.stringify({ image_url: u, is_carousel_item: true, access_token: env.META_PAGE_TOKEN }),
            })).json();
            children.push(c.id);
          }
          const c = await (await fetch(`https://graph.facebook.com/v21.0/${env.IG_USER_ID}/media`, {
            method: "POST", headers: { "content-type": "application/json" },
            body: JSON.stringify({ media_type: "CAROUSEL", children: children.join(","), caption: job.caption, access_token: env.META_PAGE_TOKEN }),
          })).json();
          containerId = c.id;
        }
        await fetch(`https://graph.facebook.com/v21.0/${env.IG_USER_ID}/media_publish`, {
          method: "POST", headers: { "content-type": "application/json" },
          body: JSON.stringify({ creation_id: containerId, access_token: env.META_PAGE_TOKEN }),
        });
        results.push("Instagram sent");
      } catch { results.push("Instagram failed"); }
    }
    q.shift();
    await env.QUEUE.put("queue", JSON.stringify(q));
    await tg(env, "sendMessage", { chat_id: env.TELEGRAM_CHAT_ID,
      text: `Posted ${job.style}: ${job.url}\n${results.join(", ")}. Queue left ${q.length}.` });
  },
};
