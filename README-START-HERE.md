# Insurab Social Automation (free, cloud, computer OFF)
Khalid sends URL + style in Telegram. Automation creates design,
sends preview, Khalid taps Yes, post queues for 9am/12pm/3pm/6pm/9pm
Asia/Dubai and posts to Telegram channel, Facebook, Instagram.
Threads/LinkedIn/Pinterest/TikTok = phase 2. WhatsApp/Reddit/Quora/
Medium = ready pack, manual tap (no free auto API).

Styles: /carousel blue-grid v4 | /carousel2 type-led v1 |
/table table poster v2 | /poster photo poster yellow highlight.
Phase 1 wired: /carousel end-to-end. Other renderers phase 2,
worker already accepts all four commands and queues them.

## Setup (one time, Khalid enters every secret himself)
1. GitHub: private repo `insurab-social-automation`, upload this pack.
   Repo secrets: WP_USER, WP_APP_PASSWORD (WordPress Application
   Password for Editor user), WORKER_URL, CALLBACK_SECRET (make up).
2. Cloudflare free account -> Workers -> create Worker from
   worker/index.js. KV namespace binding name: QUEUE.
   Cron trigger: 0 5,8,11,14,17 * * *
   Worker secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID,
   TELEGRAM_CHANNEL, GITHUB_TOKEN (fine-grained, Actions write on
   this repo only), GITHUB_REPO (owner/insurab-social-automation),
   CALLBACK_SECRET (same as GitHub), META_PAGE_TOKEN, META_PAGE_ID,
   IG_USER_ID.
3. Telegram webhook (one URL, Khalid opens it himself, token never
   in chat): https://api.telegram.org/bot<TOKEN>/setWebhook?url=<WORKER_URL>/telegram
4. Test: send /carousel + one Insurab URL to the bot. Check preview.
   Tap Skip first time. Then Yes and watch next slot post.
Never post without Yes. Empty queue posts nothing.
