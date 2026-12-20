---
name: insurab-carousel
description: Make the Insurab Instagram carousel (7 slides, blue grid brand style), caption, hashtags, pinned comment and DM text from one insurab.com article link. Use when Rashid sends an article link for Instagram.
---

# Insurab Instagram carousel

Trigger: Rashid sends ONE insurab.com article link. Do everything without questions.

## 1. Read the article
- Open the link and read the whole page. Use ONLY facts on that page (name, funder, deadline, benefits, eligibility, documents, dates).
- Never invent or guess a fact. If something is missing, leave it out.
- Never put an official application link on a slide or in the caption. The only link is the insurab.com article link, sent by DM.
- Simple English, few words, no hard words.

## 2. Build the slides (layout is FIXED, accent colour changes)
The layout, fonts, grid, logo and footer must be identical every time. Never edit the CSS or layouts in `scripts/render.py`. Only change the content JSON.

## Colour choice (professional only)
Every opportunity gets ONE accent colour that matches its country or funder. Pick it from this list. Never invent bright, neon, pastel or random colours.

Country (flag-based, deep shades):
- Qatar #8a1538 | UAE #0b6b3a | Saudi Arabia #006c35 | Oman #a3162a | Kuwait #0b6b3a | Bahrain #a3162a
- Turkey #b3122e | China #b01c24 | Japan #a8183a | South Korea #003478 | Malaysia #1a2a7a | Singapore #c8102e | Taiwan #1b3a8a
- UK #1c2f6e | Ireland #0b6b3a | Germany #0a3d7c | France #1b3a8a | Italy #00794b | Netherlands #c2410c | Sweden #005b99 | Norway #b5122e | Denmark #b5122e | Switzerland #c8102e | Hungary #2f6b44 | Russia #1c3d8f
- USA #1f3a8a | Canada #b01229 | Australia #00205b | New Zealand #0a2a5e
- Pakistan #01411c | India #c2410c | Bangladesh #0b6b3a | Egypt #a3162a

Funder or brand (use when the funder is the main name; funder colour wins over country):
- Chevening #8c1c3d | Fulbright #1f3a8a | Erasmus / EU #1c3f94 | DAAD #0a3d7c | Rotary #17458f | UN #1d6fb8
- Google #1a73e8 | Microsoft #0067b8 | HP #0670a8 | Meta #0a58c8 | Amazon #b45309 | IBM #1f4fb8

Rules:
- Pick a medium-dark, rich colour (not light). It must stay readable as text on a pale background.
- Never use yellow, bright orange, lime, hot pink, neon, pale pastel, grey or black as the accent.
- If the flag has two colours, use the darker, more distinctive one (e.g. green for Saudi, red for Turkey).
- Not in the list? Use the main colour of the funder's or country's flag in a deep shade. Global, online or unclear opportunities use the default Insurab blue #0d5bb5.
- Do not mix two accents on one post. One colour only.
- Use the colour only, never the funder's logo.

Theme colour: set `"theme":"#RRGGBB"` at the top of the JSON to ONE accent colour related to the opportunity (the funder/university's main colour, or the country flag's main colour; e.g. Qatar `#8a1538`). The script auto-makes the dark text, highlight, background tint, grid and logo tint from it, so it always matches. Use a medium-dark shade (light colours like yellow are unreadable: darken them). Use colour only, never a funder logo. If no theme is given, the default Insurab blue is used.

Comment keyword: set `"keyword"` on the cta slide to ONE short word that matches the post (country, funder or programme, e.g. QATAR, HP, CHEVENING). 3-8 capital letters, easy to type, unique for every post. Never reuse LINK unless nothing fits. Use the same keyword in the caption CTA, the pinned comment and the auto-DM.

1. Copy `scripts/qatar_example.json` and replace the content (keep the same structure).
2. Run: `python3 scripts/render.py content.json out/` (needs Playwright + Chromium; `pip install playwright --break-system-packages` and `playwright install chromium` if missing). Fonts: Inter and DejaVu Sans Mono.
3. Output: `out/<name>-1..N.png`, 1080x1350.

Slide types in the JSON: `hook`, `rows`, `dates`, `cta`.
- Slide 1 `hook`: pill (level + intake), line1 (country/short promise), line2 (highlighted, e.g. "Tuition waiver."), date, sub (one open-loop line). `flag:"qatar"` only for Qatar; for other countries leave out `flag`.
- Slide 2-5 `rows`: heading = `plain` + highlighted `accent` (`accent_style` "hl" or "blue", optional `tail`), then 2-4 rows `{n,b,s,tag}`. Tag classes: t1 solid blue, t2 light blue outline, t3 white outline, t4 navy.
  Suggested order: what you get, who can apply, how it works or key rule, documents/requirements.
- Slide 6 `dates`: every date on the page as rows.
- Slide 7 `cta`: the post keyword. Always last.
- 5-7 slides total. Never pad: if the article is short, merge slides. Keep slide 1 and the CTA slide.
- Counter "0X / 0N" is automatic from the slide count.

## 3. Check
Open each PNG. Nothing overlapping, cut off, or wrapping badly. If a row title is too long, shorten the words, never change the CSS.

## 4. Caption (Rashid's style)
- The caption is a SHORT teaser: people must go to insurab.com for the details, not read them in the caption. The slides and the article already have the information.
- Line 1: hook with deadline. Line 2: ONE short sentence on what it is. Nothing more: no benefit lists, no eligibility, no requirements.
- CTA: "Comment <KEYWORD> and I'll send you the link." (the post's own keyword)
- Max 2 emojis. 5 hashtags: 2 niche, 2 mid, 1 broad.
- Total about 4 short lines before the hashtags.
- Also write the pinned comment and the exact auto-DM text (DM = insurab.com article link only).

## 5. Deliver
Send all PNGs, then caption, hashtags, pinned comment and DM text, ready to copy. Remind Rashid in one line to create the auto-DM rule for this post's keyword in Meta Business Suite (comment keyword -> DM with the insurab.com article link). One short line on what was built and any fact the page did not give. Never post or schedule. Wait for "approve" plus a time.