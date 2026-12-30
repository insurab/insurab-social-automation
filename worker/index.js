// Insurab Social Automation - Cloudflare Worker (free tier)
// Telegram intake -> GitHub Action creates design -> preview -> Yes -> queue
// Queue slots Asia/Dubai: 09:00 12:00 15:00 18:00 21:00 (UTC 05,08,11,14,17)
// Secrets (wrangler secret put): TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
// TELEGRAM_CHANNEL, GITHUB_TOKEN, GITHUB_REPO (owner/repo), CALLBACK_SECRET,
// META_PAGE_TOKEN, META_PAGE_ID, IG_USER_ID
// KV binding: QUEUE

const STYLES = {
  "/carousel": "carousel",   // Style 1 carousel v3 (send cover picture + /carousel + link)
  "/carousel2": "carousel2", // Style 2 type-led carousel designer v1
  "/table": "table",         // Style 3 table poster v2
  "/poster": "poster",       // Style 4 photo poster yellow highlight
  "/news": "news",           // Style 5 news-style single poster (Opportunities Arena)
  "/photo": "photo",         // Style 6 photo hook poster (send photo + /photo + link)
};
const SLOT_UTC_HOURS = [5, 8, 11, 14, 17];

// Who may use the bot: the main chat (TELEGRAM_CHAT_ID) plus the optional
// secret ALLOWED_CHAT_IDS: numbers and/or @usernames, comma separated.
// Usernames count only in a private chat with the bot. Everyone else is
// ignored, so strangers can never create or approve posts.
export function isAllowed(env, chat, from) {
  if (!chat) return false;
  if (String(chat.id) === String(env.TELEGRAM_CHAT_ID)) return true;
  const list = String(env.ALLOWED_CHAT_IDS || "").split(/[\s,]+/).filter(Boolean)
    .map((x) => x.toLowerCase().replace(/^@/, "@"));
  if (list.includes(String(chat.id))) return true;
  const un = String((from && from.username) || "").toLowerCase();
  return chat.type === "private" && !!un && (list.includes("@" + un) || list.includes(un));
}

// Parse a Telegram message forgivingly: the style command and the Insurab
// URL may appear anywhere, in any order, and the style may be repeated
// (e.g. "/carousel /carousel2 URL" from tapping a command suggestion then
// typing another). When several styles appear, the LAST one wins, because
// that is the one the user typed most recently on purpose.
export function parseCommand(text) {
  const raw = String(text || "");
  // Style commands, optionally with @botname suffix. The negative lookahead
  // stops "/carousel" matching the head of "/carousel2" (regex alternation
  // order also puts carousel2 first), and stops "/posterx" matching.
  const styleMatches = [...raw.matchAll(/\/(carousel2|carousel|table|poster|news|photo)(?:@\w+)?(?![\w])/gi)];
  const lastStyle = styleMatches.length
    ? "/" + styleMatches[styleMatches.length - 1][1].toLowerCase()
    : null;
  const style = lastStyle ? STYLES[lastStyle] : null;
  // First Insurab URL anywhere in the message; strip trailing punctuation
  // a sentence may add (")", ".", "," etc.) but keep the path intact.
  const urlMatch = raw.match(/https?:\/\/(?:www\.)?insurab\.com\/[^\s<>"']*/i);
  const url = urlMatch ? urlMatch[0].replace(/[)\].,;:!?]+$/, "") : null;
  const isQueue = !style && !url && /(?:^|\s)\/queue(?:@\w+)?(?![\w])/i.test(raw);
  return { style, styleCommand: lastStyle, url, isQueue };
}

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

// Telegram limits: photo/album caption 1024 characters, text message 4096.
// JS string length counts some emoji as 2, so this check is on the safe side.
export const CAPTION_LIMIT = 1024;
const TEXT_LIMIT = 4096;

// Split long text on line breaks so each part fits one Telegram message.
export function splitText(text, limit = TEXT_LIMIT) {
  const parts = [];
  let cur = "";
  for (const line of String(text || "").split("\n")) {
    const next = cur ? cur + "\n" + line : line;
    if (next.length <= limit) { cur = next; continue; }
    if (cur) parts.push(cur);
    let rest = line;
    while (rest.length > limit) { parts.push(rest.slice(0, limit)); rest = rest.slice(limit); }
    cur = rest;
  }
  if (cur) parts.push(cur);
  return parts;
}

// Send all slides plus the full caption, and CHECK that Telegram accepted
// every call. If the caption fits (1024), it rides on the first photo. If it
// is longer, the slides go without a caption and the full caption follows as
// its own message, with every line kept. Returns { ok, error }.
export async function sendPost(env, chatId, imageUrls, caption) {
  const text = String(caption || "");
  const fits = text.length <= CAPTION_LIMIT;
  const cap = fits && text ? { caption: text } : {};
  let r;
  if (!imageUrls || !imageUrls.length) return { ok: false, error: "no images" };
  if (imageUrls.length === 1) {
    r = await tg(env, "sendPhoto", { chat_id: chatId, photo: imageUrls[0], ...cap });
  } else {
    const media = imageUrls.slice(0, 10).map((u, i) => ({ type: "photo", media: u, ...(i === 0 ? cap : {}) }));
    r = await tg(env, "sendMediaGroup", { chat_id: chatId, media });
  }
  if (!r || !r.ok) return { ok: false, error: `slides not sent: ${(r && r.description) || "no reply from Telegram"}` };
  if (!fits) {
    for (const part of splitText(text)) {
      const m = await tg(env, "sendMessage", { chat_id: chatId, text: part, link_preview_options: { is_disabled: true } });
      if (!m || !m.ok) return { ok: false, error: `caption not sent: ${(m && m.description) || "no reply from Telegram"}` };
    }
  }
  return { ok: true, captionSeparate: !fits };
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
      const { job_id, images_b64, caption, palette, note, hook } = await req.json();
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
      const chatTo = job.chat || env.TELEGRAM_CHAT_ID;  // back to whoever asked
      const sent = await sendPost(env, chatTo, image_urls, caption);
      if (!sent.ok) {
        // Never show Yes/Skip for a preview Khalid could not see.
        await env.QUEUE.delete(`job:${job_id}`);
        await tg(env, "sendMessage", { chat_id: chatTo,
          text: `Preview failed. ${sent.error}. Nothing was queued. Caption length ${String(caption || "").length}, slides ${image_urls.length}.` });
        return new Response(`TELEGRAM PREVIEW FAILED: ${sent.error} (caption ${String(caption || "").length} chars, ${image_urls.length} slides)`, { status: 502 });
      }
      if (palette) await env.QUEUE.put("last_palette", String(palette).slice(0, 40));
      if (hook) await env.QUEUE.put("last_hook", String(hook).slice(0, 40));
      await env.QUEUE.delete(`photo:${job_id}`);
      await tg(env, "sendMessage", {
        chat_id: chatTo,
        text: (note ? String(note).slice(0, 1500) + "\n\n" : "") + "Queue this post?",
        link_preview_options: { is_disabled: true },
        reply_markup: { inline_keyboard: [[
          { text: "Yes, queue it", callback_data: `yes:${job_id}` },
          { text: "Skip", callback_data: `skip:${job_id}` },
        ]] },
      });
      return new Response(`ok: preview sent (${image_urls.length} slides, caption ${String(caption || "").length} chars${sent.captionSeparate ? ", caption sent as separate message" : ""})`);
    }

    // Colour of the last preview (so the next one picks a different colour)
    if (url.pathname === "/last-style") {
      if (req.headers.get("x-callback-secret") !== env.CALLBACK_SECRET)
        return new Response("no", { status: 401 });
      return new Response((await env.QUEUE.get("last_palette")) || "");
    }
    // Box pattern + objection-killer of the last /photo hook (never repeat)
    if (url.pathname === "/last-hook") {
      if (req.headers.get("x-callback-secret") !== env.CALLBACK_SECRET)
        return new Response("no", { status: 401 });
      return new Response((await env.QUEUE.get("last_hook")) || "");
    }
    // The photo Khalid sent with /photo (private: callback secret only)
    if (url.pathname.startsWith("/photo-src/")) {
      if (req.headers.get("x-callback-secret") !== env.CALLBACK_SECRET)
        return new Response("no", { status: 401 });
      const data = await env.QUEUE.get(`photo:${url.pathname.slice(11)}`, "arrayBuffer");
      if (!data) return new Response("not found", { status: 404 });
      return new Response(data, { headers: { "content-type": "image/jpeg" } });
    }
    // GitHub Action failed or got stuck: tell Khalid why, queue nothing
    if (url.pathname === "/job-failed" && req.method === "POST") {
      if (req.headers.get("x-callback-secret") !== env.CALLBACK_SECRET)
        return new Response("no", { status: 401 });
      const { job_id, reason, url: articleUrl, style, run_url } = await req.json();
      const job = JSON.parse(await env.QUEUE.get(`job:${job_id}`) || "null");
      if (job && (job.status === "preview" || job.status === "queued"))
        return new Response("ignored: preview already sent");
      if (job) await env.QUEUE.delete(`job:${job_id}`);
      const text = `Preview not created. Nothing was queued.\n\n/${style || "?"} ${articleUrl || ""}\n\n${reason || "No reason given."}\n\nRun log: ${run_url || "-"}`;
      const m = await tg(env, "sendMessage", { chat_id: (job && job.chat) || env.TELEGRAM_CHAT_ID,
        text: text.slice(0, 4000), link_preview_options: { is_disabled: true } });
      return new Response(m && m.ok ? "ok: failure reported" : "telegram failed", { status: m && m.ok ? 200 : 502 });
    }

    if (url.pathname !== "/telegram") return new Response("Insurab social automation");
    const update = await req.json();

    if (update.callback_query) {
      const cq = update.callback_query;
      const cqChat = cq.message && cq.message.chat;
      if (!isAllowed(env, cqChat, cq.from)) return new Response("ok");
      const replyTo = cqChat.id;
      const [action, jobId] = cq.data.split(":");
      const job = JSON.parse(await env.QUEUE.get(`job:${jobId}`) || "null");
      if (job && action === "yes") {
        const queued = JSON.parse(await env.QUEUE.get("queue") || "[]");
        const last = queued.length ? new Date(queued[queued.length - 1].slot) : new Date();
        job.slot = nextSlot(new Date(Math.max(Date.now(), last.getTime()))).toISOString();
        job.status = "queued"; queued.push(job);
        await env.QUEUE.put("queue", JSON.stringify(queued));
        await tg(env, "sendMessage", { chat_id: replyTo,
          text: `Queued. Posts ${new Date(job.slot).toLocaleString("en-GB", { timeZone: "Asia/Dubai" })} Dubai time. Queue size ${queued.length}.` });
      } else if (job) {
        await tg(env, "sendMessage", { chat_id: replyTo, text: "Skipped. Nothing will post." });
      }
      await env.QUEUE.delete(`job:${jobId}`);
      return new Response("ok");
    }

    const msg = update.message;
    if (!msg || !isAllowed(env, msg.chat, msg.from)) return new Response("ok");
    const text = (msg.text || msg.caption || "").trim();
    const parsed = parseCommand(text);
    if (parsed.isQueue) {
      const q = JSON.parse(await env.QUEUE.get("queue") || "[]");
      await tg(env, "sendMessage", { chat_id: msg.chat.id,
        text: q.length ? q.map((j, i) => `${i + 1}. ${j.style} ${j.url} -> ${j.slot}`).join("\n") : "Queue is empty." });
      return new Response("ok");
    }
    if (!parsed.style || !parsed.url) {
      const help = parsed.style && !parsed.url
        ? `I found ${parsed.styleCommand} but no Insurab article link. Send it like this:\n${parsed.styleCommand} https://insurab.com/your-article/`
        : parsed.url && !parsed.style
          ? `I found your Insurab link but no style. Add one style, like this:\n/news ${parsed.url}\nStyles: /carousel2, /table, /news, or a photo with /photo or /carousel and the link in its caption.`
          : "Send a style plus an Insurab article link, like this:\n/news https://insurab.com/your-article/\nStyles: /carousel2, /table, /news, or a photo with /photo or /carousel and the link in its caption. /queue shows waiting posts.";
      await tg(env, "sendMessage", { chat_id: msg.chat.id, text: help });
      return new Response("ok");
    }
    const job = { id: crypto.randomUUID(), style: parsed.style, url: parsed.url, status: "creating",
                  created: new Date().toISOString(), chat: msg.chat.id };
    if (job.style === "photo" || job.style === "carousel") {
      // The photo must come in the same message: photo + caption "/photo URL"
      // (or "/carousel URL": the carousel cover picture, Khalid 30 Dec 2026).
      const fileId = msg.photo && msg.photo.length ? msg.photo[msg.photo.length - 1].file_id
        : (msg.document && /^image\//.test(msg.document.mime_type || "") ? msg.document.file_id : null);
      if (!fileId) {
        await tg(env, "sendMessage", { chat_id: msg.chat.id,
          text: job.style === "carousel"
            ? `Send the cover picture with this as its caption:\n/carousel ${parsed.url}`
            : `Send the background photo with this as its caption:\n/photo ${parsed.url}` });
        return new Response("ok");
      }
      const info = await tg(env, "getFile", { file_id: fileId });
      const path = info && info.ok ? info.result.file_path : null;
      const img = path ? await fetch(`https://api.telegram.org/file/bot${env.TELEGRAM_BOT_TOKEN}/${path}`) : null;
      if (!img || !img.ok) {
        await tg(env, "sendMessage", { chat_id: msg.chat.id,
          text: "I could not download that photo from Telegram. Please send it again. Nothing was queued." });
        return new Response("ok");
      }
      await env.QUEUE.put(`photo:${job.id}`, await img.arrayBuffer(), { expirationTtl: 60 * 60 * 24 });
    }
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
      const sent = await sendPost(env, env.TELEGRAM_CHANNEL, job.image_urls, job.caption);
      results.push(sent.ok ? "Telegram ok" : `Telegram failed (${sent.error})`);
    } catch (e) { results.push(`Telegram failed (${e.message})`); }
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