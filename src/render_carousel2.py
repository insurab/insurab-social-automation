#!/usr/bin/env python3
"""Carousel2: type-led designer style (styles/skills/
insurab-carousel-designer/SKILL.md), fixed per Khalid 2026-12-21.

Warm off-white every slide, giant lowercase Inter headline with ONE
italic serif accent, ruled rows. Body text is Inter, dark and large
(never small italic yellow on navy - that was the rejected example).
Decoration on EVERY slide: scribble, tinted ruled rows with icon
circles + watermark numbers, sticker/blob/certificate decor, progress
dots, faint accent corner wash. Cover/CTA: bright subject photo in
the bottom corner, ellipse-blended into the cream (same strict
photo gate as /carousel via render_visual.fetch_real_photos).
Handle LEFT, transparent logo RIGHT. 5 slides, same QA gate.
"""
import hashlib, json, os, re

from render_visual import (
    ASSETS, blob_html, cert_html, clean, confetti_html, decor_for, esc,
    eyebrow_html, fetch_real_photos, flag_html,
    file_url, foot, foot_left_for, head, highlight_for, photo_side_for, row_icon,
    scribble_svg, sticker_html, treat_hero)

WARM = "#f2ece0"          # warm off-white, every slide (no navy slide)
INK = "#16130e"
BODY = "#2a251c"          # body Inter dark, readable on cream

CSS = """
@font-face{font-family:Inter;src:url(__FONTS__/Inter.ttf);font-weight:100 900}
@font-face{font-family:SerifIt;src:url(__FONTS__/NotoSerifDisplay-BoldItalic.ttf);font-style:italic}
*{margin:0;padding:0;box-sizing:border-box;font-family:Inter,sans-serif}
body{background:#ddd}
.slide{width:1080px;height:1350px;position:relative;overflow:hidden;display:flex;flex-direction:column;padding:52px 64px 64px;background:#f2ece0;color:#16130e}
.slide::before{content:"";position:absolute;right:-260px;top:-260px;width:620px;height:620px;border-radius:50%;background:__ACCENT__;opacity:.10}
.slide.alt::before{right:auto;left:-260px;top:auto;bottom:-300px}
.head{width:100%;display:flex;justify-content:space-between;align-items:flex-start;z-index:8}
.handle{font-weight:800;font-size:28px;letter-spacing:.2px;text-transform:lowercase;z-index:9;padding-top:20px;background:none;text-shadow:0 2px 14px rgba(242,236,224,.55)}
.head-right{display:flex;flex-direction:column;align-items:flex-end;gap:10px;z-index:9}
.logo{height:68px;display:block;background:none;filter:drop-shadow(0 2px 10px rgba(242,236,224,.45))}
.category{max-width:460px;text-align:center;font-size:20px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase;line-height:1.3;border:2px solid currentColor;border-radius:999px;padding:9px 20px;background:rgba(242,236,224,.92);color:#16130e}
.eyebrow{display:inline-block;align-self:flex-start;margin-top:34px;font-size:21px;font-weight:850;letter-spacing:2.2px;text-transform:uppercase;border:2px solid #16130e;border-radius:999px;padding:10px 22px;background:rgba(255,255,255,.55);z-index:3}
h1{font-size:118px;line-height:.98;font-weight:900;letter-spacing:-3.5px;text-transform:lowercase;margin-top:30px;z-index:3;max-width:952px}
h1.hook-long{font-size:102px}
h1.hook-xlong{font-size:88px;letter-spacing:-2.5px}
h1 .serif,h2 .serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;color:__ACCENT__;letter-spacing:-1px}
h1 .mark{background:linear-gradient(transparent 58%,__HL__ 58%,__HL__ 92%,transparent 92%);padding:0 6px}
.sub{font-size:40px;line-height:1.32;font-weight:600;color:#2a251c;margin-top:30px;max-width:760px;z-index:3}
.warning{margin-top:26px;align-self:flex-start;background:#fff;border:2px solid __ACCENT__;color:#16130e;border-radius:18px;padding:16px 24px;font-size:30px;font-weight:750;z-index:3}
h2{font-size:92px;line-height:1;font-weight:900;letter-spacing:-2.5px;text-transform:lowercase;margin-top:26px;z-index:3}
.scribble{margin-top:14px;z-index:3}
.photo{position:absolute;z-index:1;right:8px;bottom:148px;width:500px;height:680px;object-fit:cover}
.photo-left{left:8px;right:auto}
.rows{margin-top:38px;z-index:3;display:flex;flex-direction:column}
.row{position:relative;display:flex;gap:26px;align-items:flex-start;padding:30px 34px 30px 34px;border-top:3px solid rgba(22,19,14,.85);overflow:hidden}
.row:last-child{border-bottom:3px solid rgba(22,19,14,.85)}
.row.tint0{background:rgba(255,210,63,.16)}
.row.tint1{background:rgba(47,93,80,.10)}
.row.tint2{background:rgba(28,63,148,.08)}
.row.tint3{background:rgba(150,64,79,.10)}
.row .n{flex-shrink:0;width:74px;height:74px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:19px;font-weight:850;line-height:1.05}
.row .n .ricon{width:30px;height:30px}
.row .watermark{position:absolute;right:14px;bottom:2px;height:82px;overflow:hidden;font-size:104px;font-weight:900;color:__ACCENT__;opacity:.13;line-height:.82}
.rtext{padding-top:2px;max-width:780px}
.rtext h3{font-size:47px;font-weight:880;letter-spacing:-.8px;text-transform:lowercase;line-height:1.08}
.rtext p{font-size:39px;line-height:1.34;font-weight:550;color:#2a251c;margin-top:10px}
.docs{flex-shrink:0;margin-top:30px;padding-top:24px;z-index:3}
.docs-title{font-size:21px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase}
.chips{display:flex;flex-wrap:wrap;gap:12px;margin-top:16px}
.chip{border:2px solid __ACCENT__;color:#16130e;border-radius:999px;padding:10px 22px;font-size:30px;font-weight:700;background:rgba(255,255,255,.6)}
.date-row .dlabel{font-size:22px;font-weight:850;letter-spacing:2.2px;text-transform:uppercase;color:__ACCENT__}
.date-row .when{font-size:46px;font-weight:800;line-height:1.18;color:#16130e;margin-top:8px}
.date-row .dnote{font-size:28px;font-weight:600;color:#5a5344;margin-top:6px}
.date-row.hot{background:rgba(255,210,63,.22)}
.saveprompt{margin-top:30px;font-size:34px;font-weight:800;z-index:3}
.sticker{width:252px;height:252px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;transform:rotate(-7deg);z-index:4;padding:24px;box-shadow:0 18px 40px rgba(22,19,14,.18)}
.sticker b{font-weight:900;line-height:1}
.sticker span{font-size:25px;font-weight:800;text-transform:uppercase;letter-spacing:1px;margin-top:8px;line-height:1.2}
.sticker.sticker-cover{position:relative;margin-top:auto}
.decor-row{margin-top:auto;display:flex;align-items:flex-end;z-index:4;flex-shrink:1;min-height:0}
.decor-row.right{justify-content:flex-end}
.decor-row.left{justify-content:flex-start}
.blob{width:470px;min-height:340px;max-height:440px;overflow:hidden;flex-shrink:1;background:__ACCENT__;color:#fff;border-radius:58% 42% 55% 45%/52% 58% 42% 48%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:44px;transform:rotate(-3deg)}
.blob .b-small{font-size:24px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase}
.blob .b-date{font-size:84px;font-weight:900;line-height:1;letter-spacing:-2px;margin-top:10px;max-width:100%;overflow-wrap:break-word}
.blob .b-sub{font-size:30px;font-weight:700;margin-top:12px;max-width:100%;overflow-wrap:break-word}
.cert{width:520px;background:#fffdf6;border:3px solid #c9a227;border-radius:14px;padding:36px 40px;text-align:center;transform:rotate(-3deg);box-shadow:0 20px 44px rgba(22,19,14,.16);position:relative}
.cert .c-small{font-size:21px;font-weight:850;letter-spacing:3px;text-transform:uppercase;color:#8a5a18}
.cert .c-name{font-family:SerifIt,serif;font-style:italic;font-size:64px;margin-top:14px}
.cert .c-line{height:3px;background:#c9a227;margin:18px 30px}
.cert .c-prog{font-size:30px;font-weight:800}
.cert .c-note{font-size:26px;color:#5a5344;margin-top:8px}
.cert .seal{position:absolute;right:26px;bottom:22px;width:86px;height:86px;border-radius:50%;background:#c9a227;color:#fff;font-size:16px;font-weight:900;display:flex;align-items:center;justify-content:center}
.big{font-size:112px;line-height:.98;font-weight:900;letter-spacing:-3px;text-transform:lowercase;margin-top:34px;z-index:3}
.cta .kw{display:inline-block;align-self:flex-start;margin-top:38px;background:#f7f1e3;border:3px solid __ACCENT__;color:__ACCENT__;border-radius:999px;padding:18px 46px;font-weight:900;z-index:3;box-shadow:0 16px 36px rgba(22,19,14,.14)}
.cta p{font-size:39px;line-height:1.34;font-weight:600;color:#2a251c;margin-top:34px;max-width:600px;z-index:3}
.cta .path{font-size:30px;font-weight:800;margin-top:20px;z-index:3;overflow-wrap:break-word;max-width:640px}
.foot{flex-shrink:0;margin-top:auto;padding-top:26px;border-top:3px solid rgba(22,19,14,.85);display:flex;justify-content:space-between;align-items:center;font-size:24px;font-weight:850;letter-spacing:1.6px;text-transform:uppercase;z-index:5}
.foot .dots{display:flex;gap:10px;align-items:center}
.foot .dots i{width:13px;height:13px;border-radius:50%;background:rgba(22,19,14,.28);display:block}
.foot .dots i.on{width:38px;border-radius:999px;background:__ACCENT__}
.foot .count{display:flex;gap:14px;align-items:center}
.compact h1{font-size:96px}
.compact h1.hook-long{font-size:86px}
.compact h1.hook-xlong{font-size:76px}
.compact h2{font-size:78px}
.compact .row{padding:20px 34px}
.compact .rtext h3{font-size:42px}
.compact .rtext p{font-size:36px}
.compact .date-row .when{font-size:40px}
.compact .sub{font-size:36px}
/* v19 flag + confetti cover decor */
.eyebrow-row{display:flex;align-items:center;gap:18px;z-index:8;position:relative;margin-top:40px}
.eyebrow-row .eyebrow{margin-top:0}
.flag-badge{width:76px;height:76px;border-radius:50%;overflow:hidden;flex-shrink:0;border:4px solid #fff;box-shadow:0 12px 28px rgba(22,19,14,.25);transform:rotate(-6deg);background:#fff}
.flag-badge svg,.flag-big svg{width:100%;height:100%;display:block}
.flag-wrap{margin-top:auto;z-index:8;display:flex;align-items:center;gap:26px;align-self:flex-start}
.flag-big{width:230px;height:230px;border-radius:50%;overflow:hidden;border:8px solid #fff;box-shadow:0 26px 52px rgba(22,19,14,.28);transform:rotate(-6deg);background:#fff;flex-shrink:0}
.flag-name{font-size:44px;font-weight:900;letter-spacing:-1px;text-transform:lowercase;line-height:1.05}
.flag-name span{display:block;font-family:SerifIt,serif;font-style:italic;font-weight:700;color:__ACCENT__}
.confetti{position:absolute;inset:0;z-index:2;pointer-events:none;overflow:hidden}
.confetti i{position:absolute;display:block}
.confetti .dot{border-radius:50%}
.confetti .ring{border-radius:50%;background:transparent;border:6px solid}
.confetti .bar{border-radius:999px;transform:rotate(24deg);height:10px!important}
.confetti .tri{width:0!important;height:0!important;background:transparent!important;border-left:16px solid transparent;border-right:16px solid transparent;border-bottom:28px solid}
.hero .sub{position:relative;z-index:8}
.eyebrow-row{margin-top:34px}.eyebrow-row .eyebrow{margin-top:0}
.hero .eyebrow{margin-top:0}
"""


def _accent_for(content, url, title):
    """Colour rotates per post, offset from /carousel so the two
    styles do not land on the same palette for the same article."""
    seed = int(hashlib.sha256(((url or title) + "|carousel2").encode())
               .hexdigest(), 16)
    warm = ["#2f5d50", "#96404f", "#b34724", "#0e4a55", "#8a5a18"]
    theme = content.get("theme") or "#1c3f94"
    return ([theme] + warm)[seed % 6]


def _hook_html(content):
    """Giant lowercase hook; [[word]] = italic serif accent (gold
    marker only when the accent is a money/number fact)."""
    hook = content["slides"][0]
    eng = hook.get("hook") or {}
    text = clean(eng.get("text") or hook.get("pill", "study abroad")).lower()
    def rep(m):
        inner = m.group(1)
        cls = "mark" if re.search(r"[€$£¥\d]", inner) else "serif"
        return f'<span class="{cls}">{esc(inner)}</span>'
    return re.sub(r"\[\[(.+?)\]\]", rep, esc(text)) if "[[" in text else esc(text)


def _decor_html(decor, hook, side, country=""):
    """Decor in the bottom corner opposite the photo.
    v19: decor=3 is the big country flag circle sometimes."""
    align = "left" if side == "right" else "right"
    if decor == 0:
        inner = blob_html(hook)
    elif decor == 1:
        inner = cert_html(hook)
    elif decor == 3:
        inner = flag_html(country, big=True) or sticker_html(hook.get("big") or {}, side)
    else:
        inner = sticker_html(hook.get("big") or {}, side)
    return f'<div class="decor-row {align}">{inner}</div>' if inner else ""


def _photo_img(photo, side, cls=""):
    if not photo:
        return ""
    return (f'<img class="photo {cls}{" photo-left" if side == "left" else ""}" '
            f'src="{file_url(photo)}">')


def cover_slide(f, content, i, n, photo, side, decor, country=""):
    hook = content["slides"][0]
    title = _hook_html(content)
    plain_len = len(clean(re.sub(r"<[^>]+>", "", title)))
    h1_class = "hook-xlong" if plain_len > 46 else \
        "hook-long" if plain_len > 34 else ""
    warning = (f'<div class="warning">{esc(clean(hook.get("warning", "")))}</div>'
               if hook.get("warning") else "")
    deadline = clean(hook.get("date", ""))
    foot_left = foot_left_for(deadline, cover=True)
    inner = f"""{head(i, n, 0, "")}
{eyebrow_html(hook, country)}
<h1 class="{h1_class}">{title}</h1>
<div class="sub">{esc(clean(hook.get("sub", "")))}</div>{scribble_svg()}{warning}
{_decor_html(decor, hook, side, country)}
{foot(foot_left, i, n)}"""
    return (f'<section class="slide hero side-{side}">'
            f'{confetti_html(f.get("Title",""))}{_photo_img(photo, side)}{inner}</section>')


def rows_slide(s, i, n, deadline):
    plain = clean(s.get("plain", "")).lower()
    accent = clean(s.get("accent", "")).lower()
    body = ""
    for idx, r in enumerate(s.get("rows", [])[:4]):
        desc = clean(r.get("s", ""))
        num = esc(clean(r.get("n", "")) or f"{idx + 1:02d}")
        body += (f'<div class="row tint{idx % 4}">'
                 f'<span class="watermark">{num}</span>'
                 f'<div class="n">{row_icon(clean(r.get("b", "")) + " " + desc)}'
                 f'<span>{num}</span></div>'
                 f'<div class="rtext"><h3>{esc(clean(r.get("b", "")).lower())}</h3>'
                 + (f'<p>{esc(desc)}</p>' if desc else "") + '</div></div>')
    docs = ""
    if s.get("documents"):
        chips = "".join(f'<span class="chip">{esc(d.lower())}</span>'
                        for d in s["documents"])
        docs = (f'<div class="docs"><div class="docs-title">Documents</div>'
                f'<div class="chips">{chips}</div></div>')
    inner = f"""{head(i, n, 0, s.get("tag", ""), inner=True)}
<h2>{esc(plain)} <span class="serif">{esc(accent)}</span></h2>{scribble_svg()}
<div class="rows ruled{" has-docs" if docs else ""}">{body}</div>{docs}
{foot(foot_left_for(deadline), i, n)}"""
    return f'<section class="slide alt">{inner}</section>'


def dates_slide(s, i, n, deadline):
    body = ""
    for idx, r in enumerate(s.get("rows", [])[:4]):
        hot = "hot" if r.get("tag", ["", ""])[1].lower() == "deadline" else ""
        num = esc(clean(r.get("n", "")) or f"{idx + 1:02d}")
        body += (f'<div class="row date-row tint{idx % 4} {hot}">'
                 f'<span class="watermark">{num}</span>'
                 f'<div class="n">{row_icon(clean(r.get("b", "")))}'
                 f'<span>{num}</span></div>'
                 f'<div class="rtext"><div class="dlabel">{esc(clean(r.get("b", "")))}</div>'
                 f'<div class="when">{esc(clean(r.get("s", "")))}</div>'
                 + (f'<div class="dnote">{esc(clean(r["note"]))}</div>'
                    if r.get("note") else "")
                 + '</div></div>')
    save = (f'<div class="saveprompt">{esc(s["save"])}</div>'
            if s.get("save") else "")
    if s.get("warning"):
        save = f'<div class="warning">{esc(clean(s["warning"]))}</div>' + save
    inner = f"""{head(i, n, 0, s.get("tag", "Deadlines"), inner=True)}
<h2>key <span class="serif">dates</span></h2>{scribble_svg()}
<div class="rows date-rows ruled">{body}</div>{save}
{foot(foot_left_for(deadline), i, n)}"""
    return f'<section class="slide">{inner}</section>'


def cta_slide(s, i, n, photo, side, decor, hook, country=""):
    kw = clean(s.get("keyword", "INSURAB")).upper()
    path = clean(s.get("path", ""))
    kw_size = 64 if len(kw) > 9 else 78 if len(kw) > 7 else 92
    inner = f"""{head(i, n, 0, "")}
<div class="eyebrow">{esc(clean(s.get("cta_eyebrow", "get the link")))}</div>
<div class="big">{esc(clean(s.get("cta_heading", "comment")))}</div>{scribble_svg()}
<div class="kw" style="font-size:{kw_size}px">&ldquo;{esc(kw)}&rdquo;</div>
<p>We will send you the full guide link.</p>
<div class="path">insurab.com{esc(path)}</div>
{_decor_html(2 if clean(hook.get('date','')).upper() in ('SELF-PACED','NO DEADLINE') else (0 if decor != 0 else 2), hook, side, country)}
{foot("insurab.com", i, n)}"""
    return (f'<section class="slide hero cta alt side-{side}">'
            f'{confetti_html(kw)}{_photo_img(photo, side, "cta-photo")}{inner}</section>')


OVERLAP_JS = """() => {
  const pairs = [['.rows','.docs'],['.docs','.foot'],['.rows','.foot'],
    ['.head','h1'],['.head','h2'],['.head','.eyebrow'],['h2','.rows'],
    ['.saveprompt','.foot'],['.warning','.foot'],['.decor-row','.foot'],
    ['.decor-row','.sub'],['.decor-row','h1'],['.kw','.foot'],['.path','.foot']];
  const bad = [];
  document.querySelectorAll('.slide').forEach((sl, i) => {
    for (const [a, b] of pairs) {
      const ea = sl.querySelector(a), eb = sl.querySelector(b);
      if (!ea || !eb) continue;
      const ra = ea.getBoundingClientRect(), rb = eb.getBoundingClientRect();
      const ox = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left);
      const oy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top);
      if (ox > 4 && oy > 4) bad.push(`slide${i+1}:${a}/${b}`);
    }
    sl.querySelectorAll('.row').forEach(rw => {
      const rr = rw.getBoundingClientRect();
      sl.querySelectorAll('.docs,.foot,.saveprompt,.warning').forEach(el => {
        const rb = el.getBoundingClientRect();
        const ox = Math.min(rr.right, rb.right) - Math.max(rr.left, rb.left);
        const oy = Math.min(rr.bottom, rb.bottom) - Math.max(rr.top, rb.top);
        if (ox > 4 && oy > 4) bad.push(`slide${i+1}:row/${el.className}`);
      });
      if (rw.scrollHeight > rw.clientHeight + 4)
        bad.push(`slide${i+1}:row-content-overflow`);
      rw.querySelectorAll('.rtext h3,.rtext p,.date-row .when').forEach(t => {
        const tr = t.getBoundingClientRect();
        if (tr.left < rr.left + 56) bad.push(`slide${i+1}:card-text-clipped`);
      });
      const ic = rw.querySelector('.n');
      if (ic && ic.getBoundingClientRect().left < rr.left + 24)
        bad.push(`slide${i+1}:card-icon-clipped`);
    });
    sl.querySelectorAll('.blob,.cert,.sticker').forEach(el => {
      if (el.scrollHeight > el.clientHeight + 4 ||
          el.scrollWidth > el.clientWidth + 4)
        bad.push(`slide${i+1}:decor-text-overflow`);
      const er = el.getBoundingClientRect();
      el.querySelectorAll('.b-date,.b-sub,.b-small').forEach(t => {
        const tr = t.getBoundingClientRect();
        if (tr.left < er.left + 8 || tr.right > er.right - 8 ||
            tr.top < er.top + 8 || tr.bottom > er.bottom - 8)
          bad.push(`slide${i+1}:blob-text-overflow`);
      });
    });
    const sr = sl.getBoundingClientRect();
    sl.querySelectorAll('.foot,.docs,.chips').forEach(el => {
      const r = el.getBoundingClientRect();
      if (r.bottom > sr.bottom - 20) bad.push(`slide${i+1}:bottom-clip`);
    });
  });
  return [...new Set(bad)];
}"""


def render_carousel2(f, content, outdir, country="", url=""):
    os.makedirs(outdir, exist_ok=True)
    accent = _accent_for(content, url, f.get("Title", ""))
    hl = highlight_for(accent)
    side = photo_side_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    decor = decor_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    f["_decor"] = decor
    cta_side = "left" if side == "right" else "right"
    photos = fetch_real_photos(f, country, outdir, url)
    f["_photo"] = photos[0][1] if photos else None
    f["_photo_cta"] = photos[1][1] if len(photos) > 1 else None
    f["_photo_side"] = side
    f["_photo_ids"] = [(c.get("id") or c.get("landing") or c["url"])
                       for _p, c in photos]
    f["_variant"] = 0
    if photos:
        with open(os.path.join(outdir, "photo-credit.txt"), "w") as fh:
            fh.write(json.dumps([c for _p, c in photos], indent=1))
    cover_photo = cta_photo = None
    try:
        if photos:
            cover_photo = treat_hero(photos[0][0], outdir,
                                     "photo-cover.png", side)
        if len(photos) > 1:
            cta_photo = treat_hero(photos[1][0], outdir,
                                   "photo-cta.png", cta_side)
    except Exception as exc:
        print(f"photo treatment failed: {exc}")
    print(f"carousel2 decor={decor} accent={accent} highlight={hl} "
          f"photo_side={side} cta_side={cta_side} "
          f"photos={[c['source'] for _p, c in photos]} "
          f"cover_id={f['_photo_ids'][0] if f['_photo_ids'] else None} "
          f"cta_id={f['_photo_ids'][1] if len(f['_photo_ids']) > 1 else None}")
    slides = content["slides"]
    n = len(slides)
    deadline = clean(slides[0].get("date", ""))
    sections = []
    for i, s in enumerate(slides, 1):
        if s["type"] == "hook":
            sections.append(cover_slide(f, content, i, n, cover_photo,
                                        side, decor, country))
        elif s["type"] == "dates":
            sections.append(dates_slide(s, i, n, deadline))
        elif s["type"] == "cta":
            sections.append(cta_slide(s, i, n, cta_photo, cta_side,
                                      decor, slides[0], country))
        else:
            sections.append(rows_slide(s, i, n, deadline))
    css = (CSS.replace("__FONTS__", file_url(os.path.join(ASSETS, "fonts")))
              .replace("__HL__", hl).replace("__ACCENT__", accent))
    body_html = "".join(sections).replace("__ACCENT__", accent)
    html = (f"<!doctype html><html><head><meta charset='utf-8'>"
            f"<style>{css}</style></head><body>{body_html}</body></html>")
    html_path = os.path.join(outdir, "carousel2.html")
    with open(html_path, "w") as fh:
        fh.write(html)
    from playwright.sync_api import sync_playwright
    files = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1350},
                                device_scale_factor=1)
        page.goto(file_url(html_path))
        page.wait_for_timeout(700)
        bad = page.evaluate(OVERLAP_JS)
        if bad:
            print(f"visual overlap QA: {bad} - compacting slides")
            page.evaluate("""() => document.querySelectorAll('.slide')
                             .forEach(s => s.classList.add('compact'))""")
            page.wait_for_timeout(300)
            bad = page.evaluate(OVERLAP_JS)
        f["_visual_qa"] = bad
        print(f"visual overlap QA: {'FAIL ' + str(bad) if bad else 'PASS'}")
        for i, el in enumerate(page.query_selector_all(".slide"), 1):
            path = os.path.join(outdir, f"post-{i}.png")
            el.screenshot(path=path)
            files.append(path)
        browser.close()
    return files
