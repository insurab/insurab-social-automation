#!/usr/bin/env python3
"""Insurab /table style: single 1080x1350 table poster.

Adapted from Khalid's uploaded make_poster.py /
Insurab-Table-Poster-Prompt.md layout (frame, tag tile, centre
organisation card, red tag line, two-line title, 5-7 row table
with peach Deadline row last, footer action + Insurab link),
with the current automation rules on top: designed graphics only
(no people/stock/building photos, no fake organisation logo),
professional palette per opportunity (navy/teal/deep green
only, no purple/lavender/pastel), NO handle,
Insurab ICON only top-right in the hero row like Khalid's
Stanford reference (no full logo text, no stat badge), specific
keyword, footer website URL only
(https://insurab.com; exact article link stays in caption).
Facts come only from create_post.build_table_content().
"""
import hashlib
import html as html_mod
import os
import re

from render_visual import (ASSETS, file_url, flag_html, graphic_kind_for,
                           mini_graphic_html, row_icon)

# /table ONLY professional palettes (Khalid 2026-12-21): navy, teal,
# deep green. No burgundy (removed 23 Dec 2026). No purple/lavender, no light pastel frame/bg.
# Carousel palettes in render_visual are untouched.
TABLE_PALETTES = [
    {"name": "table-navy", "accent": "#16324f", "highlight": "#c9a227",
     "bg": "#f3f6fb", "tint": "#e2ebf7", "line": "#c3ced8"},
    {"name": "table-teal", "accent": "#0e4a55", "highlight": "#c9a227",
     "bg": "#f3f6fb", "tint": "#e0eeee", "line": "#b9cdd0"},
    {"name": "table-deep-green", "accent": "#14532d", "highlight": "#c9a227",
     "bg": "#f3f6fb", "tint": "#e4efe6", "line": "#bfcec0"},
    {"name": "table-royal-navy", "accent": "#1c3f94", "highlight": "#c9a227",
     "bg": "#f3f6fb", "tint": "#e0eaf8", "line": "#c0cbdf"},
    {"name": "table-dark-teal", "accent": "#0b3d3a", "highlight": "#c9a227",
     "bg": "#f3f6fb", "tint": "#e0eded", "line": "#b5c6c4"},
]

def table_palette_for(url="", title=""):
    key = ((url or title or "insurab").strip().lower() + "|table-palette-v32")
    seed = int(hashlib.sha256(key.encode()).hexdigest(), 16)
    return TABLE_PALETTES[seed % len(TABLE_PALETTES)]

HERE = os.path.dirname(os.path.abspath(__file__))
RED = "#b01820"          # decoration only: cap tile, tag line, bar
PEACH_LABEL = "#fde0c4"  # deadline row always peach
PEACH_VALUE = "#fef3e8"
PEACH_TEXT = "#8a3b0f"
INK = "#1a1a2e"


def esc(s):
    return html_mod.escape(re.sub(r"<[^>]+>", "", str(s or "")), quote=False)


CSS = """
@font-face{font-family:Poppins;src:url(__FONTS__/Poppins-Bold.ttf);font-weight:700}
@font-face{font-family:Poppins;src:url(__FONTS__/Poppins-Medium.ttf);font-weight:500}
@font-face{font-family:Poppins;src:url(__FONTS__/Poppins-SemiBold.ttf);font-weight:600}
@font-face{font-family:Inter;src:url(__FONTS__/Inter.ttf);font-weight:100 900}
*{margin:0;padding:0;box-sizing:border-box;font-family:Poppins,sans-serif}
body{background:#ddd}
.slide{width:1080px;height:1350px;position:relative;overflow:hidden;
  background:var(--slide-bg);color:#1a1a2e;padding:58px 68px;
  display:flex;flex-direction:column;justify-content:flex-start}
.frame{position:absolute;inset:28px;border:9px solid var(--accent);
  border-radius:4px;pointer-events:none;z-index:6}
.slide>*:not(.frame){position:relative;z-index:1}
.hero{display:grid;grid-template-columns:272px minmax(0,1fr) 156px;gap:18px;
  align-items:center}
.logo-icon{width:120px;height:120px;display:block;justify-self:center;
  border-radius:38px;background:none}
.tag{display:flex;align-items:center;gap:14px;min-width:0;overflow:hidden}
.tag-tile{width:72px;height:72px;flex:0 0 72px;background:#fff;
  border-radius:18px;display:flex;align-items:center;justify-content:center;
  box-shadow:0 8px 24px rgba(22,19,14,.10)}
.tag-tile svg{width:50px;height:50px}
.tag-text{font-weight:700;font-size:26px;line-height:1.25;color:var(--accent);white-space:nowrap}
.org-card{background:#fff;border:3px solid var(--line);border-radius:34px;
  min-height:198px;display:flex;flex-direction:column;align-items:center;
  justify-content:center;gap:8px;padding:14px 24px 18px;text-align:center;overflow:hidden}
.org-card .mini-graphic{width:118px;height:104px;position:relative;margin:0 auto;flex:0 0 auto;overflow:hidden}
.org-card .mini-graphic svg{width:100%;height:100%;display:block;overflow:hidden}
.org-name{font-weight:700;font-size:30px;line-height:1.2;color:var(--accent);
  width:100%;max-width:100%;white-space:nowrap;text-align:center}
.org-sub{font-size:20px;font-weight:600;letter-spacing:2.5px;
  text-transform:uppercase;color:#6b7280;white-space:nowrap;text-align:center;width:100%}
.redline{text-align:center;color:#b01820;font-weight:700;font-size:34px;
  margin-top:18px;white-space:nowrap;overflow:hidden}
h1{text-align:center;color:var(--accent);font-weight:700;font-size:68px;
  line-height:1.12;margin-top:8px}
h1 .title-line{display:block;white-space:nowrap}
.table{margin-top:22px;flex:1;display:flex;flex-direction:column;border:4px solid var(--accent);border-radius:22px;
  overflow:hidden;background:#fff}
.trow{display:grid;grid-template-columns:262px 1fr;min-height:64px;flex:1}
.trow + .trow{border-top:2px solid var(--line)}
.tlabel{background:var(--tint);color:var(--accent);font-weight:700;
  font-size:30px;display:flex;align-items:center;padding:14px 30px;
  white-space:nowrap;overflow:hidden}
.tvalue{background:#fff;color:#1a1a2e;font-weight:500;font-size:31px;
  display:flex;align-items:center;padding:14px 30px;white-space:nowrap;
  overflow:hidden}
.trow.deadline .tlabel{background:#fde0c4;color:#8a3b0f}
.trow.deadline .tvalue{background:#fef3e8;font-weight:700}
.footer{margin-top:16px;flex:0 0 auto;text-align:center}
.footer-action{color:var(--accent);font-weight:700;font-size:36px;
  white-space:nowrap;overflow:hidden}
.footer-link{display:flex;align-items:center;justify-content:center;gap:20px;
  margin-top:6px}
.path{font-weight:700;font-size:54px;letter-spacing:-1px;color:#3c1e1e;white-space:nowrap}
.tag-flag{display:flex;flex:0 0 88px;width:88px;height:60px;border-radius:10px;overflow:hidden;box-shadow:0 6px 18px rgba(22,19,14,.16);border:2px solid #fff;background:#fff}
.tag-flag .flag-badge{display:block;width:100%;height:100%}
.tag-flag svg{width:100%;height:100%;display:block}
"""


def _cap_tile():
    return ('<div class="tag-tile" aria-hidden="true"><svg viewBox="0 0 100 100">'
            f'<polygon points="50,18 94,42 50,66 6,42" fill="{RED}"/>'
            f'<path d="M28 54v20c0 12 44 12 44 0V54L50 66z" fill="{RED}"/>'
            f'<path d="M94 42v30" stroke="{RED}" stroke-width="6" '
            'stroke-linecap="round"/></svg></div>')


def render_table_poster(f, content, outdir, country="", url=""):
    os.makedirs(outdir, exist_ok=True)
    table = content["table"]
    palette = table_palette_for(url or f.get("ArticleUrl", ""),
                                f.get("Title", ""))
    palette = next((p for p in TABLE_PALETTES
                    if p["name"] == table.get("palette")), palette)
    accent = palette["accent"]
    f["_palette"] = palette["name"]
    f["_palette_data"] = palette
    f["_photo"] = None
    f["_photo_cta"] = None
    f["_photo_ids"] = []
    kind = graphic_kind_for(f, country)
    f["_graphic"] = kind
    f["_graphic_side"] = "centre"
    print(f"table v33 palette={palette['name']} accent={accent} "
          f"graphic={kind} rows={len(table['rows'])} people_photos=none")

    graphic = mini_graphic_html(kind, "benefits", country)
    graphic = graphic.replace("__ACCENT__", accent).replace(
        "#ffd23f", palette["highlight"])
    # Reference left block: rectangular flag + "Study in <country>";
    # course/list keep the red cap tile. Unknown flag -> cap tile,
    # never a wrong flag.
    _flag = flag_html(country) if table.get("tag", [""])[0] == "Study in" else ""
    tag_icon = (f'<div class="tag-flag">{_flag}</div>' if _flag
                else _cap_tile())
    rows_html = ""
    for i, (label, value) in enumerate(table["rows"]):
        cls = "trow deadline" if i == len(table["rows"]) - 1 else "trow"
        rows_html += (f'<div class="{cls}"><div class="tlabel">{esc(label)}</div>'
                      f'<div class="tvalue">{esc(value)}</div></div>')
    title_html = "".join(
        f'<span class="title-line">{esc(line)}</span>'
        for line in table["title_lines"])
    # Title auto-fit: start smaller for long lines; JS below shrinks
    # further by measured width so no title can overflow the frame.
    _longest = max((len(x) for x in table["title_lines"]), default=0)
    title_size = (68 if _longest <= 26 else 64 if _longest <= 28 else
                  60 if _longest <= 30 else 54 if _longest <= 33 else
                  48 if _longest <= 36 else 44)
    if len(table["title_lines"]) >= 3:
        title_size = min(title_size, 58)  # 3-line title + 7 rows must fit
    f["_title_font_size"] = title_size
    # Footer shows website URL only (Khalid 2026-12-21); the exact
    # article link stays in the caption, never on the poster.
    footer_url = "https://insurab.com"
    # Neutral label tint / row line; deadline peach + red stay fixed.
    tint = palette["tint"]
    line = palette["line"]
    section = f"""
<section class="slide table-poster" style="--accent:{accent};
  --slide-bg:{palette['bg']};--tint:{tint};--line:{line}">
  <div class="frame"></div>
  <div class="hero">
    <div class="tag">{tag_icon}
      <div class="tag-text">{esc(table['tag'][0])}<br>{esc(table['tag'][1])}</div>
    </div>
    <div class="org-card" data-designed-graphic="{esc(kind)}">
      {graphic}
      <div class="org-name">{esc(table['org_name'])}</div>
      <div class="org-sub">{esc(table.get('org_sub', 'Organisation'))}</div>
    </div>
    <img class="logo-icon" src="{file_url(os.path.join(ASSETS, 'insurab-icon.png'))}" alt="Insurab">
  </div>
  <div class="redline">{esc(table['redline'])}</div>
  <h1 class="title-autofit" style="font-size:{title_size}px">{title_html}</h1>
  <div class="table">{rows_html}</div>
  <div class="footer">
    <div class="footer-action">{esc(table['footer'])}</div>
    <div class="footer-link">
      <span class="path">{footer_url}</span>
    </div>
  </div>
</section>"""
    css = CSS.replace("__FONTS__", file_url(os.path.join(ASSETS, "fonts")))
    page_html = (f"<!doctype html><html><head><meta charset='utf-8'>"
                 f"<style>{css}</style></head><body>{section}</body></html>")
    html_path = os.path.join(outdir, "table-poster.html")
    with open(html_path, "w") as fh:
        fh.write(page_html)
    from playwright.sync_api import sync_playwright
    files = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1350},
                                device_scale_factor=1)
        page.goto(file_url(html_path))
        # Wait for the real fonts before any measuring. A fixed short
        # wait let the fit run on a fallback font on slow runners, so
        # text overflowed once Poppins arrived (Dubai org-name,
        # Stipendium Hungaricum tvalue). Fail loudly if a font is missing.
        font_state = page.evaluate("""async () => {
          const want = ['700 30px Poppins', '600 30px Poppins',
                        '500 30px Poppins', '400 30px Inter'];
          await Promise.all(want.map(w => document.fonts.load(w)));
          await document.fonts.ready;
          return want.map(w => w + ':' + document.fonts.check(w));
        }""")
        missing = [x for x in font_state if x.endswith(':false')]
        if missing:
            raise RuntimeError(f"table fonts not loaded: {missing}")
        page.wait_for_timeout(300)
        # title-autofit: shrink by measured width until every title
        # line fits inside its box (floor 36px, still professional).
        fitted = page.evaluate("""() => {
          const h1 = document.querySelector('h1.title-autofit');
          if (!h1) return null;
          let size = parseFloat(getComputedStyle(h1).fontSize);
          const over = () => [...h1.querySelectorAll('.title-line')]
            .some(el => el.scrollWidth > el.clientWidth + 2);
          while (over() && size > 36) {
            size -= 2; h1.style.fontSize = size + 'px';
          }
          const org = document.querySelector('.org-name');
          if (org) {
            let os = parseFloat(getComputedStyle(org).fontSize);
            while (org.scrollWidth > org.clientWidth + 2 && os > 24) {
              os -= 1; org.style.fontSize = os + 'px';
            }
            if (org.scrollWidth > org.clientWidth + 2) {
              // Long names (Dubai Centre for Artificial Intelligence)
              // go to two balanced lines instead of overflowing.
              org.style.whiteSpace = 'normal'; org.style.textWrap = 'balance';
              org.style.lineHeight = '1.15';
              os = 28; org.style.fontSize = os + 'px';
              const lines = () => org.getBoundingClientRect().height /
                (os * 1.15);
              while ((org.scrollWidth > org.clientWidth + 2 ||
                      lines() > 2.2) && os > 20) {
                os -= 1; org.style.fontSize = os + 'px';
              }
            }
          }
          // Long table values and labels shrink to fit their cell
          // (floor 24px / 22px). Visual QA below still checks them all.
          const fit = (sel, floor) => document.querySelectorAll(sel)
            .forEach(el => {
              let fs = parseFloat(getComputedStyle(el).fontSize);
              while (el.scrollWidth > el.clientWidth + 2 && fs > floor) {
                fs -= 1; el.style.fontSize = fs + 'px';
              }
            });
          fit('.tvalue', 24); fit('.tlabel', 22); fit('.tag-text', 22);
          // A value still too long at 24px wraps to two lines.
          document.querySelectorAll('.tvalue').forEach(el => {
            if (el.scrollWidth > el.clientWidth + 2) {
              el.style.whiteSpace = 'normal'; el.style.lineHeight = '1.15';
              el.style.paddingTop = '8px'; el.style.paddingBottom = '8px';
              el.style.fontSize = '27px';
              let fs = 27;
              while (el.scrollHeight > el.clientHeight + 2 && fs > 22) {
                fs -= 1; el.style.fontSize = fs + 'px';
              }
            }
          });
          return size;
        }""")
        if fitted:
            f["_title_font_size"] = fitted
            print(f"table title-autofit font-size={fitted}px "
                  f"lines={len(table['title_lines'])}")
        # Visual QA: nothing wraps, clips or leaves the frame.
        bad = page.evaluate("""() => {
          const bad = [];
          const slide = document.querySelector('.slide');
          const sr = slide.getBoundingClientRect();
          slide.querySelectorAll('.tvalue,.tlabel,.title-line,.redline,' +
            '.footer-action,.path,.org-name,.tag-text').forEach(el => {
            if (el.scrollWidth > el.clientWidth + 4)
              bad.push('text-overflow:' + el.className);
            const r = el.getBoundingClientRect();
            if (r.left < sr.left + 30 || r.right > sr.right - 30)
              bad.push('outside-frame:' + el.className);
          });
          slide.querySelectorAll('.trow').forEach(rw => {
            if (rw.scrollHeight > rw.clientHeight + 4)
              bad.push('row-content-overflow');
            const tbl0 = slide.querySelector('.table');
            if (tbl0) {
              const rr = rw.getBoundingClientRect();
              const tr = tbl0.getBoundingClientRect();
              if (rr.bottom > tr.bottom - 2 || rr.top < tr.top + 2 ||
                  rr.height < 52)
                bad.push('row-clipped-by-table');
            }
          });
          const tblEl = slide.querySelector('.table');
          if (tblEl && tblEl.scrollHeight > tblEl.clientHeight + 4)
            bad.push('table-content-overflow');
          const foot = slide.querySelector('.footer');
          if (foot && foot.getBoundingClientRect().bottom > sr.bottom - 46)
            bad.push('footer-clip');
          const icon = slide.querySelector('.logo-icon');
          const org = slide.querySelector('.org-card');
          const hero = slide.querySelector('.hero');
          if (icon && org && hero) {
            const ir = icon.getBoundingClientRect();
            const colLeft = org.getBoundingClientRect().right + 20;
            const colRight = hero.getBoundingClientRect().right;
            const colCentre = (colLeft + colRight) / 2;
            const iconCentre = (ir.left + ir.right) / 2;
            if (Math.abs(iconCentre - colCentre) > 4)
              bad.push('icon-not-centred-in-hero-space');
            if (ir.right > sr.right - 49)
              bad.push('icon-too-close-to-frame');
          }
          if (hero && foot) {
            const topGap = hero.getBoundingClientRect().top - (sr.top + 37);
            const bottomGap = (sr.bottom - 37) - foot.getBoundingClientRect().bottom;
            if (Math.abs(topGap - bottomGap) > 12)
              bad.push('vertical-space-unequal:' + Math.round(topGap) + '/' + Math.round(bottomGap));
            if (topGap < 14 || bottomGap < 14 || topGap > 36 || bottomGap > 36)
              bad.push('poster-not-full-fill:' + Math.round(topGap) + '/' + Math.round(bottomGap));
            if (topGap < 14 || bottomGap < 14)
              bad.push('vertical-space-cramped:' + Math.round(topGap) + '/' + Math.round(bottomGap));
          }
          const tbl = slide.querySelector('.table');
          if (tbl && foot && tbl.getBoundingClientRect().bottom >
              foot.getBoundingClientRect().top - 8)
            bad.push('table-footer-overlap');
          // Equal side margins inside frame (content not cramped
          // against frame line) + breathing room between sections.
          if (tbl && hero) {
            const frameInnerL = sr.left + 37, frameInnerR = sr.right - 37;
            const leftGap = tbl.getBoundingClientRect().left - frameInnerL;
            const rightGap = frameInnerR - tbl.getBoundingClientRect().right;
            if (Math.abs(leftGap - rightGap) > 4)
              bad.push('side-margin-unequal:' + Math.round(leftGap) + '/' + Math.round(rightGap));
            if (leftGap < 20 || rightGap < 20 || leftGap > 44 || rightGap > 44)
              bad.push('side-margin-cramped:' + Math.round(leftGap) + '/' + Math.round(rightGap));
          }
          const red = slide.querySelector('.redline');
          const h1 = slide.querySelector('h1');
          const gap = (a, b) => b.getBoundingClientRect().top - a.getBoundingClientRect().bottom;
          if (hero && red && gap(hero, red) < 16) bad.push('spacing-cramped:hero-redline');
          if (red && h1 && gap(red, h1) < 8) bad.push('spacing-cramped:redline-title');
          if (h1 && tbl && gap(h1, tbl) < 20) bad.push('spacing-cramped:title-table');
          if (tbl && foot && gap(tbl, foot) < 16) bad.push('spacing-cramped:table-footer');
          const pathEl = slide.querySelector('.path');
          if (!pathEl || pathEl.textContent.trim() !== 'https://insurab.com')
            bad.push('footer-not-website-url-only');
          if (slide.querySelector('.kw-pill')) bad.push('comment-pill-on-poster');
          const tag = slide.querySelector('.tag');
          if (tag && org && tag.getBoundingClientRect().right > org.getBoundingClientRect().left - 12)
            bad.push('tag-overlaps-org-card');
          if (org) {
            const gfx = org.querySelector('.mini-graphic');
            const onm = org.querySelector('.org-name');
            if (gfx && onm && gfx.getBoundingClientRect().bottom >
                onm.getBoundingClientRect().top - 4)
              bad.push('org-graphic-overlaps-name');
            const orc = org.getBoundingClientRect();
            org.querySelectorAll('.mini-graphic,.org-name,.org-sub').forEach(el => {
              const r = el.getBoundingClientRect();
              if (r.left < orc.left + 10 || r.right > orc.right - 10 || r.top < orc.top + 8 || r.bottom > orc.bottom - 8)
                bad.push('org-card-clipped:' + el.className);
              if (Math.abs((r.left+r.right)/2 - (orc.left+orc.right)/2) > 4)
                bad.push('org-card-not-centred:' + el.className);
            });
          }
          if (slide.querySelector('.watermark')) bad.push('watermark-present');
          return [...new Set(bad)];
        }""")
        f["_visual_qa"] = bad
        print(f"table visual QA: {'FAIL ' + str(bad) if bad else 'PASS'}")
        path = os.path.join(outdir, "post-1.png")
        page.query_selector(".slide").screenshot(path=path)
        files.append(path)
        browser.close()
    return files
