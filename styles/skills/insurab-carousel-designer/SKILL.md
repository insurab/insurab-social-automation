---
name: "insurab-carousel-designer"
description: "Design Rashid's simple, type-led Insurab Instagram carousel (1080x1350 PNGs plus caption) from one insurab.com article link, in the style of his references."
---

# Insurab carousel designer

Use when Rashid sends an insurab.com article link and wants an Instagram carousel. Work as a senior carousel designer. Never copy the reference accounts (e.g. @fully.scholarships); learn their quality and build Insurab's own look.

## Workflow
1. **Inputs.** Read the article (WebFetch). Ask only what is missing, in one message: year, comment keyword, final action (e.g. save this post).
2. **Text plan.** Show a slide-by-slide text plan (up to 8 slides). Mark anything unverified as "Not confirmed" and leave it out. Never invent facts, dates, amounts or logos. Wait for approval.
3. **Design.** Build HTML at 1080x1350, screenshot with Playwright, export `insurab-[topic]-01.png` to `08.png`. Write a caption with hashtags.
4. **QA.** Zoom in and check spelling, numbers, contrast, cropping, 64px margins, overlaps, footer collisions. Fix, then deliver. Honestly list anything still unprofessional. Do not post or schedule anything until Rashid approves.

## Style: simple and quiet, like his references
- Slide 1 especially must be simple: one giant lowercase headline (about 110-130px, extra-bold sans) with ONE italic serif accent word, one small line of text, at most one quiet tone-on-tone silhouette behind (e.g. the organisation's emblem or a map). No pills stacks, no busy photo collage, no framed photo boxes.
- Palette: warm off-white (#F2ECE0) with black text and one accent colour per slide; alternate light and dark slides. Brand colours: deep teal #0E4A55, royal blue #0B63CE, navy #0A2A66, yellow #FFD23F, orange #FF6B1A (deadlines/warnings).
- Fonts: Inter Display (headlines, body) and Crimson Text Italic (accent words and right-aligned notes).
- Lists: thin ruled rows with a small number or check, bold label, right-aligned italic note.
- Footer on every slide: INSURAB logo top-left (download from insurab.com wp-content uploads; colour on light, white on dark), slide number bottom-left, insurab.com bottom-right, swipe arrow on all but the last slide.
- Body text at least 34px, labels at least 30px, at most 28 words on an inner slide.
- Never: asterisk footnotes, curly quotes, 3D, heavy gradients, an oversized Apply Now button, fake logos.

## Hook (slide 1)
- The hook must say what is in it for the reader in the first line, from verified facts (e.g. "get a monthly allowance to volunteer abroad."). Offer 2-3 hook options if Rashid asks.
- Do not use a random stock person on the cover. If a person is used, they must be doing the activity, and only as a cutout that breaks out of the layout with a tone-on-tone silhouette behind it.
- Rashid supplies or approves images himself; do not browse for photos without asking. Use official logos/emblems and photos he gives you as tone-on-tone silhouettes or small stickers.

## Caption and disclaimers
- Caption: hook line, 3-4 verified facts, numbered how-to-apply steps, deadline note, "Comment [KEYWORD] and save this post.", article link without https, 4-6 hashtags.
- Put the "Insurab is not affiliated with ..." disclaimer in the caption only, not on the slides (Rashid asked for it removed from slide 8).

## Tooling notes
- Cutouts: use a clean user-supplied PNG when available (Photoroom). Canva remove-background needs a paid plan. OpenCV GrabCut plus a hand polygon is the fallback.
- Put drop shadows on a wrapper div, not the masked image, or the shadow clips into a visible rectangle.
- Deliver all PNGs with SendUserFile (render). Keep slide numbers consistent, and re-run the QA script after every change.