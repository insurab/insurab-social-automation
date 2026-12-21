#!/usr/bin/env python3
"""Carousel2 type-led designer style, designed graphics only.
Warm off-white, giant lowercase headline, professional inner cards.
Cover/CTA inline SVG graphic related to opportunity; no people,
stock, building or place photos. Handle LEFT, logo RIGHT.
"""
import hashlib, json, os, re

from render_visual import (
    ASSETS, blob_html, cert_html, clean, confetti_html, decor_for,
    designed_graphic_html, esc, eyebrow_html, flag_html,
    file_url, foot, foot_left_for, graphic_kind_for, graphic_side_for,
    apply_palette_to_section, balanced_hook_html, certificate_cards_html,
    cover_variant_for, head, highlight_for,
    HOOK_AUTOFIT_JS,
    hook_font_size, palette_for, slide_accents, subline_mix_html,
    hook_plain_lines, mini_graphic_html, row_icon, scribble_svg,
    inner_title_html, select_inner_rows, short_desc, stat_band_html,
    sticker_html)

WARM = "#f2ece0"          # warm off-white, every slide (no navy slide)
INK = "#16130e"
BODY = "#2a251c"          # body Inter dark, readable on cream

CSS = """
@font-face{font-family:Inter;src:url(__FONTS__/Inter.ttf);font-weight:100 900}
@font-face{font-family:SerifIt;src:url(__FONTS__/NotoSerifDisplay-BoldItalic.ttf);font-style:italic}
*{margin:0;padding:0;box-sizing:border-box;font-family:Inter,sans-serif}
body{background:#ddd}
.slide{width:1080px;height:1350px;position:relative;overflow:hidden;display:flex;flex-direction:column;padding:52px 64px 64px;background:#f2ece0;background:var(--slide-bg,#f2ece0);color:#16130e}
.slide::before{content:"";position:absolute;right:-260px;top:-260px;width:620px;height:620px;border-radius:50%;background:__ACCENT__;opacity:.10}
.slide.alt::before{right:auto;left:-260px;top:auto;bottom:-300px}
.head{width:100%;display:flex;justify-content:space-between;align-items:flex-start;z-index:8}
.handle{font-weight:800;font-size:28px;letter-spacing:.2px;text-transform:lowercase;z-index:9;padding-top:20px;background:none;text-shadow:0 2px 14px rgba(242,236,224,.55)}
.head-right{display:flex;flex-direction:column;align-items:flex-end;gap:10px;z-index:9}
.logo{height:68px;display:block;background:none;filter:drop-shadow(0 2px 10px rgba(242,236,224,.45))}
.category{max-width:460px;text-align:center;font-size:20px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase;line-height:1.3;border:2px solid currentColor;border-radius:999px;padding:9px 20px;background:rgba(242,236,224,.92);color:#16130e}
.eyebrow{display:inline-block;align-self:flex-start;margin-top:34px;font-size:21px;font-weight:850;letter-spacing:2.2px;text-transform:uppercase;border:2px solid #16130e;border-radius:999px;padding:10px 22px;background:rgba(255,255,255,.55);z-index:3}
h1{font-size:var(--hook-size,118px);line-height:.98;font-weight:900;letter-spacing:-3.5px;text-transform:lowercase;margin-top:30px;z-index:3;max-width:952px}
h1 .hook-line{display:block;white-space:nowrap}
h1.hook-long{letter-spacing:-3px}
h1.hook-xlong{letter-spacing:-2.5px}
h1 .serif,h2 .serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;color:__ACCENT__;letter-spacing:-1px}
h1 .mark{background:__HL__;border-radius:18px;padding:0 14px;box-decoration-break:clone;-webkit-box-decoration-break:clone}
.sub{font-size:40px;line-height:1.32;font-weight:600;color:#2a251c;margin-top:30px;max-width:760px;z-index:3}
.warning{margin-top:26px;align-self:flex-start;background:#fff;border:2px solid __ACCENT__;color:#16130e;border-radius:18px;padding:16px 24px;font-size:30px;font-weight:750;z-index:3}
h2{max-width:720px;font-size:92px;line-height:1;font-weight:900;letter-spacing:-2.5px;text-transform:lowercase;margin-top:26px;z-index:3}
.scribble{margin-top:14px;z-index:3}
.designed-graphic{position:absolute;z-index:2;right:22px;bottom:192px;width:410px;height:463px;pointer-events:none}
.graphic-left{left:22px;right:auto}
.designed-graphic svg{width:100%;height:100%;display:block;overflow:visible}
.mini-graphic{position:absolute;z-index:3;right:64px;top:204px;width:112px;height:100px;pointer-events:none}
.mini-graphic svg{width:100%;height:100%;display:block;overflow:visible}
.rows{margin-top:36px;z-index:3;display:flex;flex-direction:column;gap:22px}
.row{position:relative;display:flex;gap:28px;align-items:flex-start;padding:30px 36px;border:2px solid rgba(22,19,14,.08);border-left:14px solid __ACCENT__;border-radius:32px;box-shadow:0 16px 34px rgba(22,19,14,.09);overflow:hidden}

.row.tint0{background:var(--tint0,#fff6e6)}
.row.tint1{background:var(--tint1,#eef5ee)}
.row.tint2{background:var(--tint2,#eef3fb)}
.row.tint3{background:var(--tint3,#fbf0ee)}
.row .n{flex-shrink:0;width:74px;height:74px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;font-size:19px;font-weight:850;line-height:1.05}
.row .n .ricon{width:30px;height:30px}
.row .watermark{display:none}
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
.date-row.hot{background:var(--tint3,#fff6e6)}
.saveprompt{margin-top:30px;font-size:34px;font-weight:800;z-index:3}
.sticker{width:220px;height:220px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;transform:rotate(-7deg);z-index:4;padding:24px;box-shadow:0 18px 40px rgba(22,19,14,.18)}
.sticker b{font-weight:900;line-height:1}
.sticker span{font-size:25px;font-weight:800;text-transform:uppercase;letter-spacing:1px;margin-top:8px;line-height:1.2}
.sticker.sticker-cover{position:relative;margin-top:auto}
.decor-row{margin-top:auto;display:flex;align-items:flex-end;z-index:4;flex-shrink:1;min-height:0}
.decor-row.right{justify-content:flex-end}
.decor-row.left{justify-content:flex-start}
.blob{width:430px;min-height:300px;max-height:360px;overflow:hidden;flex-shrink:1;background:__ACCENT__;color:#fff;border-radius:58% 42% 55% 45%/52% 58% 42% 48%;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:40px 48px;transform:rotate(-3deg)}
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
/* v28 CTA fills the slide (same standard as /carousel) */
.slide.cta .eyebrow{font-size:24px;padding:14px 30px;margin-top:28px}
.big{max-width:952px;font-size:150px;line-height:.95;font-weight:900;letter-spacing:-5px;text-transform:lowercase;margin-top:24px;z-index:3;white-space:nowrap}
.cta .big .serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;font-size:.66em;letter-spacing:-2px;color:__ACCENT__}
.cta .scribble{margin-top:12px}
.cta .kw{display:inline-block;align-self:flex-start;margin-top:30px;background:#f7f1e3;border:4px solid __ACCENT__;color:__ACCENT__;border-radius:999px;padding:28px 76px;font-weight:900;letter-spacing:-1px;transform:rotate(-2deg);z-index:3;box-shadow:0 22px 48px rgba(22,19,14,.18)}
.cta .designed-graphic{width:470px;height:531px;bottom:150px;right:16px}
.cta .graphic-left{left:16px;right:auto}
.cta-shape{position:absolute;z-index:1;width:780px;height:780px;border-radius:50%;background:__ACCENT__;opacity:.13;bottom:-190px;right:-250px;pointer-events:none}
.cta.side-left .cta-shape{right:auto;left:-250px}
.cta-ring{position:absolute;z-index:1;width:620px;height:620px;border-radius:50%;border:5px dashed __ACCENT__;opacity:.35;bottom:-110px;right:-170px;pointer-events:none}
.cta.side-left .cta-ring{right:auto;left:-170px}
.cta-card{position:relative;z-index:3;margin-top:48px;width:496px;background:rgba(255,253,246,.88);border:2px solid rgba(22,19,14,.08);border-left:14px solid __ACCENT__;border-radius:36px;box-shadow:0 20px 44px rgba(22,19,14,.12);padding:42px 44px}
.cta.side-left .cta-card{margin-left:456px}
.cta.side-right .cta-card{align-self:flex-start}
.cta p{font-size:48px;line-height:1.32;font-weight:700;color:#2a251c;max-width:420px;z-index:3;position:relative}
.cta .path{font-size:35px;font-weight:850;line-height:1.35;margin-top:24px;z-index:3;overflow-wrap:break-word;max-width:420px;position:relative;color:__ACCENT__}
.cta .cta-save{margin-top:30px;padding-top:24px;border-top:3px solid rgba(22,19,14,.16);font-size:29px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase}
.compact.cta .big{font-size:138px}
.compact.cta .kw{padding:26px 60px}
.compact.cta .designed-graphic{width:460px;height:520px}
.compact.cta .cta-card{padding:32px 38px}
.compact.cta p{font-size:42px}
.compact.cta .path{font-size:31px}
.foot{flex-shrink:0;margin-top:auto;padding-top:26px;border-top:3px solid rgba(22,19,14,.85);display:flex;justify-content:space-between;align-items:center;font-size:24px;font-weight:850;letter-spacing:1.6px;text-transform:uppercase;z-index:5}
.foot .dots{display:flex;gap:10px;align-items:center}
.foot .dots i{width:13px;height:13px;border-radius:50%;background:rgba(22,19,14,.28);display:block}
.foot .dots i.on{width:38px;border-radius:999px;background:__ACCENT__}
.foot .count{display:flex;gap:14px;align-items:center}
.compact h1{font-size:min(96px,var(--hook-size,118px))}
.compact h2{font-size:78px}
.compact .row{padding:20px 34px}
.compact .rtext h3{font-size:42px}
.compact .rtext p{font-size:36px}
.compact .date-row .when{font-size:40px}
.compact .sub{font-size:36px}
/* v29 cover: giant stacked hook LEFT, arch graphic top-right,
   bold + italic-serif subline, certificate cards for courses */
.hero.cover-v29 h1{max-width:640px;line-height:.94;letter-spacing:-3.5px}
.hero.cover-v29 .eyebrow-row,.hero.cover-v29 .eyebrow{max-width:620px}
.hero.cover-v29 .sub{max-width:650px;font-size:42px;line-height:1.34}
.hero.cover-v29 .sub strong{font-weight:880}
.hero.cover-v29 .sub .sub-serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;font-size:1.08em;color:__ACCENT__}
.hero.cover-v29 .warning{max-width:620px}
.hero.cover-v29 .designed-graphic.arch-graphic{top:158px;right:64px;left:auto;bottom:auto;width:300px;height:430px;overflow:hidden;border-radius:999px 999px 34px 34px;background:var(--tint2,#eef3fb);border:5px solid __ACCENT__;box-shadow:0 28px 54px rgba(22,19,14,.20)}
.hero.cover-v29 .arch-graphic svg{width:100%;height:100%;overflow:hidden}
.hero.cover-v29.arch-variant-1 .arch-graphic{background:__ACCENT__;border-color:__ACCENT__}
.hero.cover-v29.arch-variant-2 .arch-graphic{transform:rotate(2deg);box-shadow:20px 20px 0 __HL__,0 28px 54px rgba(22,19,14,.18)}
.hero.cover-v29 .decor-row{justify-content:flex-start}
.compact.hero.cover-v29 h1{font-size:min(104px,var(--hook-size,142px))}
.compact.hero.cover-v29 .arch-graphic{height:390px}
.cert-cards{display:flex;gap:22px;margin-top:auto;z-index:8;position:relative}
.cert-card{flex:1;min-height:198px;background:#fffdf6;border:3px solid #c9a86a;border-radius:24px;padding:30px 26px 24px;position:relative;overflow:hidden;box-shadow:0 20px 42px rgba(22,19,14,.14);display:flex;flex-direction:column;align-items:flex-start}
.cert-ribbon{position:absolute;top:22px;right:-46px;width:150px;height:34px;transform:rotate(35deg);background:#b42318;box-shadow:0 8px 18px rgba(22,19,14,.18)}
.cert-icon{width:64px;height:64px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;align-items:center;justify-content:center}
.cert-icon .ricon{width:34px;height:34px}
.cert-card b{margin-top:18px;font-size:31px;font-weight:880;line-height:1.12;letter-spacing:-.5px;text-transform:lowercase}
.cert-label{margin-top:auto;padding-top:14px;font-size:19px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase;color:#8a5a18}
.compact .cert-card{min-height:168px;padding:22px 22px 18px}
.compact .cert-card b{font-size:27px}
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
/* v30 inner: big question, stat band, low text */
.slide.inner-v30 h2{font-size:102px;max-width:800px;line-height:.96}
.slide.inner-v30 .rows{margin-top:26px;gap:20px}
.slide.inner-v30 .row h3{font-size:48px}
.slide.inner-v30 .row p{font-size:36px;line-height:1.32}
.stat-band{width:790px;margin-top:30px;z-index:3;position:relative;display:flex;align-items:center;gap:30px;background:__ACCENT__;color:#fff;border-radius:36px;padding:30px 44px;box-shadow:0 22px 44px rgba(22,19,14,.18)}
.stat-band b{font-size:104px;font-weight:900;letter-spacing:-4px;line-height:.92;white-space:nowrap}
.stat-band b.stat-long{font-size:72px;letter-spacing:-2px}
.stat-band span{font-size:34px;font-weight:750;line-height:1.25;text-transform:lowercase}
.stat-band .stat-note{margin-left:auto;font-family:SerifIt,serif;font-style:italic;font-size:34px;opacity:.92;text-align:right}
.slide.compact.inner-v30 h2{font-size:82px}
.slide.compact .stat-band{padding:22px 36px;margin-top:20px}
.slide.compact .stat-band b{font-size:80px}
.slide.compact .stat-band b.stat-long{font-size:58px}
.slide.compact .stat-band span{font-size:29px}

.slide.inner-v30 .row{padding:24px 36px 24px 64px}
.slide.compact.inner-v30 h2{font-size:74px}
.slide.compact.inner-v30 .row{padding:16px 30px 16px 56px}
.slide.compact.inner-v30 .row h3{font-size:38px}
.slide.compact.inner-v30 .row p{font-size:30px}
.slide.compact.inner-v30 .rows{gap:14px;margin-top:18px}
.slide.compact.inner-v30 .stat-band{padding:16px 32px;margin-top:16px}
.slide.compact.inner-v30 .stat-band b{font-size:64px}
.slide.compact.inner-v30 .stat-band b.stat-long{font-size:48px}
.slide.compact.inner-v30 .docs{margin-top:12px;padding-top:10px}
.slide.compact.inner-v30 .chip{font-size:22px;padding:7px 18px}

"""


def _accent_for(content, url, title):
    """v27 palette accent, offset from /carousel for same article."""
    return palette_for(url, title, "carousel2")["accent"]


def _hook_html(content):
    """Giant lowercase hook in three balanced lines; [[word]] =
    italic serif accent (gold marker only for money/number facts)."""
    hook = content["slides"][0]
    eng = hook.get("hook") or {}
    text = clean(eng.get("text") or hook.get("pill", "study abroad")).lower()
    return balanced_hook_html(text, mark_numeric_only=True)


def _decor_html(decor, hook, side, country=""):
    """Decor in the bottom corner opposite the designed graphic.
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




def cover_slide(f, content, i, n, graphic, side, decor, country="", cover_variant=0):
    hook = content["slides"][0]
    title = _hook_html(content)
    hook_text = (hook.get("hook") or {}).get("text") or hook.get("pill", "")
    lines = hook_plain_lines(hook_text)
    plain_len = len(clean(re.sub(r"<[^>]+>", "", title)))
    h1_class = "hook-xlong" if plain_len > 46 else \
        "hook-long" if plain_len > 34 else ""
    warning = (f'<div class="warning">{esc(clean(hook.get("warning", "")))}</div>'
               if hook.get("warning") else "")
    deadline = clean(hook.get("date", ""))
    foot_left = foot_left_for(deadline, cover=True)
    # v29 arch + certificate cards rotating variant only (0)
    cert_cards = certificate_cards_html(f) if cover_variant == 0 else ""
    decor_block = cert_cards or _decor_html(decor, hook, side, country)
    inner = f"""{head(i, n, 0, "")}
{eyebrow_html(hook, country)}
<h1 class="{h1_class}" data-hook-lines="{len(lines)}" style="--hook-size:{hook_font_size(hook_text, base=142, width=620) if cover_variant == 0 else hook_font_size(hook_text)}px">{title}</h1>
<div class="sub">{subline_mix_html(hook.get("sub", "")) if cover_variant == 0 else esc(clean(hook.get("sub", "")))}</div>{scribble_svg()}{warning}
{decor_block}
{foot(foot_left, i, n)}"""
    cover_cls = "cover-v29 arch-variant-0" if cover_variant == 0 else "cover-classic"
    return (f'<section class="slide hero {cover_cls} side-{side}" data-cover-variant="{cover_variant}">'
            f'{confetti_html(f.get("Title",""))}{graphic}{inner}</section>')


def rows_slide(s, i, n, deadline, mini=""):
    plain = clean(s.get("plain", "")).lower()
    accent = clean(s.get("accent", "")).lower()
    body = ""
    for idx, r in enumerate(select_inner_rows(s.get("rows", []))):
        desc = short_desc(r.get("s", ""))
        num = esc(clean(r.get("n", "")) or f"{idx + 1:02d}")
        body += (f'<div class="row tint{idx % 4}">'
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
{inner_title_html(s)}{stat_band_html(s, "details in caption" if s.get("kind")=="funding" else "")}
<div class="rows ruled{" has-docs" if docs else ""}">{body}</div>{docs}
{foot(foot_left_for(deadline), i, n)}"""
    return f'<section class="slide alt inner-v30">{mini}{inner}</section>'


def dates_slide(s, i, n, deadline, mini=""):
    body = ""
    for idx, r in enumerate(select_inner_rows(s.get("rows", []))):
        hot = "hot" if r.get("tag", ["", ""])[1].lower() == "deadline" else ""
        num = esc(clean(r.get("n", "")) or f"{idx + 1:02d}")
        body += (f'<div class="row date-row tint{idx % 4} {hot}">'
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
{inner_title_html(s)}{stat_band_html(s, "save this")}
<div class="rows date-rows ruled">{body}</div>{save}
{foot(foot_left_for(deadline), i, n)}"""
    return f'<section class="slide inner-v30">{mini}{inner}</section>'


def cta_slide(s, i, n, graphic, side, decor, hook, country=""):
    kw = clean(s.get("keyword", "INSURAB")).upper()
    path = clean(s.get("path", ""))
    kw_size = 70 if len(kw) > 9 else 82 if len(kw) > 6 else 92
    inner = f"""{head(i, n, 0, "")}
<div class="eyebrow">{esc(clean(s.get("cta_eyebrow", "get the link")))}</div>
<div class="big">{esc(clean(s.get("cta_heading", "comment")))} <span class="serif">below.</span></div>{scribble_svg()}
<div class="kw" style="font-size:{kw_size}px">&ldquo;{esc(kw)}&rdquo;</div>
<div class="cta-card"><p>We will send you the link.</p>
<div class="path">insurab.com{esc(path)}</div>
<div class="cta-save">save this post &#8599;</div></div>
{foot("insurab.com", i, n)}"""
    return (f'<section class="slide hero cta alt side-{side}">'
            f'<div class="cta-shape"></div><div class="cta-ring"></div>'
            f'{confetti_html(kw)}{graphic}{inner}</section>')


OVERLAP_JS = """() => {
  const pairs = [['.rows','.docs'],['.docs','.foot'],['.rows','.foot'],
    ['.head','h1'],['.head','h2'],['.head','.eyebrow'],['h2','.rows'],
    ['.saveprompt','.foot'],['.warning','.foot'],['.decor-row','.foot'],
    ['.decor-row','.sub'],['.decor-row','h1'],['.kw','.foot'],['.path','.foot'],['.cert-cards','.sub'],['.cert-cards','.foot'],['.cert-cards','.arch-graphic'],['.arch-graphic','h1'],['.arch-graphic','.sub'],['.arch-graphic','.eyebrow'],['.arch-graphic','.head'],['.designed-graphic','.sub'],['.designed-graphic','h1'],['.designed-graphic','.foot'],['.designed-graphic','.blob'],['.designed-graphic','.cert'],['.designed-graphic','.sticker'],['.designed-graphic','.flag-wrap'],['.designed-graphic','p'],['.designed-graphic','.path'],['.designed-graphic','.kw'],['.designed-graphic','.big'],['.designed-graphic','.cta-card'],['.cta-card','.foot'],['.kw','.cta-card'],['.mini-graphic','h2'],['.mini-graphic','.rows'],['.mini-graphic','.head'],['.mini-graphic','.foot'],['.mini-graphic','.docs'],['.stat-band','.rows'],['.stat-band','.foot'],['h2','.stat-band'],['.mini-graphic','.stat-band']];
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
    const h1 = sl.querySelector('h1');
    if (h1) {
      const lines = h1.querySelectorAll('.hook-line');
      if (lines.length !== Number(h1.dataset.hookLines || 3))
        bad.push(`slide${i+1}:hook-line-count`);
      lines.forEach(line => {
        if (line.scrollWidth > line.clientWidth + 4)
          bad.push(`slide${i+1}:hook-line-overflow`);
      });
    }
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
    palette = palette_for(url or f.get("ArticleUrl", ""), f.get("Title", ""), "carousel2")
    accent = palette["accent"]
    hl = palette["highlight"]
    f["_palette"] = palette["name"]
    f["_palette_data"] = palette
    f["_slide_accents"] = slide_accents(palette)
    f["_slide_bgs"] = list(palette["bgs"])
    side = graphic_side_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    decor = decor_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    f["_decor"] = decor
    cta_side = "left" if side == "right" else "right"
    kind = graphic_kind_for(f, country)
    f["_photo"] = None
    f["_photo_cta"] = None
    f["_photo_ids"] = []
    f["_graphic"] = kind
    f["_graphic_side"] = side
    f["_variant"] = 0
    cover_variant = cover_variant_for(url or f.get("ArticleUrl", ""), f.get("Title", ""), "carousel2")
    f["_cover_variant"] = cover_variant
    cover_graphic = designed_graphic_html(kind, "right" if cover_variant == 0 else side, country, arch=(cover_variant == 0))
    cta_graphic = designed_graphic_html(kind, cta_side, country, cta=True, label="GET THE LINK")
    print(f"carousel2 v29 cover_variant={cover_variant} arch-graphic={kind} palette={palette['name']} slide_accents={slide_accents(palette)} decor={decor} accent={accent} highlight={hl} graphic_side={side} cta_side={cta_side} people_photos=none")
    slides = content["slides"]
    n = len(slides)
    deadline = clean(slides[0].get("date", ""))
    sections = []
    for i, s in enumerate(slides, 1):
        if s["type"] == "hook":
            sections.append(cover_slide(f, content, i, n, cover_graphic,
                                        side, decor, country, cover_variant))
        elif s["type"] == "dates":
            sections.append(dates_slide(s, i, n, deadline,
                                        mini=mini_graphic_html(kind, "dates", country)))
        elif s["type"] == "cta":
            sections.append(cta_slide(s, i, n, cta_graphic, cta_side,
                                      decor, slides[0], country))
        else:
            ctx = "eligibility" if i == 3 else "benefits"
            sections.append(rows_slide(s, i, n, deadline,
                                       mini=mini_graphic_html(kind, ctx, country)))
    css = (CSS.replace("__FONTS__", file_url(os.path.join(ASSETS, "fonts")))
              .replace("__HL__", "var(--hl)").replace("__ACCENT__", "var(--accent)"))
    body_html = "".join(apply_palette_to_section(sec, palette, idx)
                        for idx, sec in enumerate(sections))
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
        page.evaluate(HOOK_AUTOFIT_JS)  # hook-autofit measured fit
        bad = page.evaluate(OVERLAP_JS)
        if bad:
            print(f"visual overlap QA: {bad} - compacting slides")
            page.evaluate("""() => document.querySelectorAll('.slide')
                             .forEach(s => s.classList.add('compact'))""")
            page.wait_for_timeout(300)
            page.evaluate(HOOK_AUTOFIT_JS)
            bad = page.evaluate(OVERLAP_JS)
        f["_visual_qa"] = bad
        print(f"visual overlap QA: {'FAIL ' + str(bad) if bad else 'PASS'}")
        for i, el in enumerate(page.query_selector_all(".slide"), 1):
            path = os.path.join(outdir, f"post-{i}.png")
            el.screenshot(path=path)
            files.append(path)
        browser.close()
    return files
