#!/usr/bin/env python3
"""Opportunities Arena /news style: single 1080x1350 news poster.

Khalid's reference (26 Dec 2026): flag (or designed emblem) on top,
blue uppercase title, short rule, black uppercase subtitle, one-line
intro with a blue bar, Overview bullets + red Deadline pill,
Benefits checks, How to Apply box ("The link is in our caption."),
faint Opportunities Arena watermark, OA icon + wordmark + handle
at the bottom. Designed graphics only: no photos, no web logos, no
link on the poster. Facts only from create_post.build_news_content().
"""
import html as html_mod
import os
import re

from render_visual import ASSETS, file_url, flag_html

BLUE = "#2563eb"
NAVY = "#0f1e3d"
RED = "#d62828"


def esc(s):
    return html_mod.escape(re.sub(r"<[^>]+>", "", str(s or "")), quote=False)


EMBLEMS = {  # designed line icons for posts with no single country
    "course": '<path d="M14 22h36v26H14z"/><path d="M24 54h16M32 48v6"/><path d="M26 30l-5 5 5 5M38 30l5 5-5 5"/>',
    "award": '<circle cx="32" cy="26" r="12"/><path d="M24 36l-4 18 12-6 12 6-4-18"/>',
    "globe": '<circle cx="32" cy="32" r="20"/><path d="M12 32h40M32 12c7 6 7 34 0 40M32 12c-7 6-7 34 0 40"/>',
    "volunteer": '<path d="M32 50S14 39 14 26a9 9 0 0 1 18-3 9 9 0 0 1 18 3c0 13-18 24-18 24z"/>',
}


def emblem_html(country, kind):
    flag = flag_html(country) if country else ""
    if flag:
        return f'<div class="emblem flag">{flag}</div>'
    k = ("course" if "course" in kind else "award" if re.search(
        r"award|prize|competition|challenge", kind) else "volunteer"
        if "volunteer" in kind else "globe")
    return (f'<div class="emblem icon" data-emblem="{k}"><svg viewBox="0 0 64 64" '
            f'fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round" '
            f'stroke-linejoin="round">{EMBLEMS[k]}</svg></div>')


CSS = """
@font-face{font-family:Poppins;src:url(__FONTS__/Poppins-ExtraBold.ttf);font-weight:800}
@font-face{font-family:Poppins;src:url(__FONTS__/Poppins-Bold.ttf);font-weight:700}
@font-face{font-family:Poppins;src:url(__FONTS__/Poppins-SemiBold.ttf);font-weight:600}
@font-face{font-family:Poppins;src:url(__FONTS__/Poppins-Medium.ttf);font-weight:500}
*{margin:0;padding:0;box-sizing:border-box;font-family:Poppins,sans-serif}
body{background:#ddd}
.slide{--s:1;width:1080px;height:1350px;position:relative;overflow:hidden;background:#fff;
  color:#1f2937;padding:calc(48px*var(--s)) 84px 0;display:flex;flex-direction:column;align-items:stretch}
.wm{position:absolute;left:50%;top:700px;transform:translate(-50%,-50%);width:640px;
  text-align:center;opacity:.045;z-index:0;pointer-events:none}
.wm img{width:300px;height:300px;display:block;margin:0 auto;border-radius:70px;filter:grayscale(1)}
.wm .w1{font-weight:700;font-size:96px;line-height:1;color:#111;margin-top:18px;letter-spacing:-2px}
.wm .w2{font-weight:700;font-size:64px;letter-spacing:40px;color:#111;margin-left:40px}
.slide>*:not(.wm):not(.foot){position:relative;z-index:1}
.emblem{width:164px;height:112px;border-radius:16px;overflow:hidden;margin:0 auto;flex:0 0 auto;
  box-shadow:0 0 0 2px #e5e7eb}
.emblem.flag .flag-badge,.emblem.flag svg{width:100%;height:100%;display:block}
.emblem.icon{background:#0f1e3d;display:flex;align-items:center;justify-content:center;box-shadow:none}
.emblem.icon svg{width:74px;height:74px}
h1{margin-top:calc(30px*var(--s));text-align:center;color:BLUE_;font-weight:800;font-size:44px;
  line-height:1.16;text-transform:uppercase;text-wrap:balance;letter-spacing:-.3px}
.rule{width:90px;height:6px;border-radius:3px;background:BLUE_;margin:calc(16px*var(--s)) auto 0}
.sub{margin-top:calc(22px*var(--s));text-align:center;color:#0b0f19;font-weight:800;font-size:38px;
  line-height:1.15;text-transform:uppercase;white-space:nowrap;letter-spacing:-.3px}
.intro{margin-top:calc(24px*var(--s));border-left:6px solid BLUE_;padding:2px 0 2px 22px;
  font-weight:500;font-size:calc(25px*var(--s));line-height:1.5;color:#374151}
.sec{display:flex;align-items:center;gap:16px;margin-top:calc(30px*var(--s))}
.sec h2{font-weight:800;font-size:calc(32px*var(--s));color:NAVY_;white-space:nowrap}
.sec i{flex:1;height:3px;border-radius:2px;background:linear-gradient(90deg,BLUE_,rgba(37,99,235,.06))}
ul{list-style:none;margin-top:calc(14px*var(--s))}
.ov li{position:relative;padding-left:46px;font-weight:500;font-size:calc(27px*var(--s));
  line-height:1.38;white-space:nowrap;color:#1f2937}
.ov li::before{content:"";position:absolute;left:12px;top:.62em;width:14px;height:14px;border-radius:50%;background:BLUE_}
.ov li b{font-weight:700;color:NAVY_}
.dl{margin-top:calc(6px*var(--s));background:#fdecec;border-radius:12px;padding:calc(3px*var(--s)) 16px;
  color:RED_;font-weight:700;font-size:calc(27px*var(--s));white-space:nowrap;display:flex;align-items:center;gap:12px}
.dl::before{content:"";width:13px;height:13px;border-radius:50%;background:RED_;flex:0 0 13px}
.bn li{position:relative;padding-left:46px;font-weight:500;font-size:calc(27px*var(--s));line-height:1.38;
  white-space:nowrap;color:#1f2937}
.bn li svg{position:absolute;left:8px;top:.42em;width:22px;height:22px}
.how{margin-top:calc(18px*var(--s));background:#eef4ff;border-radius:16px;padding:calc(14px*var(--s)) 22px;
  font-weight:500;font-size:calc(26px*var(--s));line-height:1.45;color:#374151}
.foot{position:absolute;left:84px;right:84px;bottom:42px;display:flex;align-items:center;justify-content:flex-end;gap:72px;z-index:1}
.brand{display:flex;align-items:center;gap:22px}
.brand img{width:74px;height:74px;border-radius:18px;display:block}
.brand .t1{font-weight:700;font-size:30px;line-height:1;color:NAVY_;letter-spacing:-.3px}
.brand .t2{font-weight:700;font-size:21px;line-height:1;color:BLUE_;letter-spacing:6.5px;margin-top:8px}
.handle{font-weight:500;font-size:25px;color:#111827}
"""

CHECK = ('<svg viewBox="0 0 24 24" fill="none" stroke="#1f2937" stroke-width="2.6" '
         'stroke-linecap="round" stroke-linejoin="round"><path d="M4 12.5l5 5L20 7"/></svg>')


def render_news_poster(f, content, outdir):
    os.makedirs(outdir, exist_ok=True)
    n = content["news"]
    f["_photo"] = None
    f["_photo_ids"] = []
    f["_graphic"] = "news"  # not a dict: Worker colour memory stays untouched
    icon = file_url(os.path.join(ASSETS, "oa-icon.png"))
    ov = "".join(f"<li><b>{esc(a)}:</b> {esc(b)}</li>" for a, b in n["overview"])
    bn = "".join(f"<li>{CHECK}{esc(b)}</li>" for b in n["benefits"])
    css = (CSS.replace("__FONTS__", file_url(os.path.join(ASSETS, "fonts")))
           .replace("BLUE_", BLUE).replace("NAVY_", NAVY).replace("RED_", RED))
    section = f"""
<section class="slide news-poster">
  <div class="wm" aria-hidden="true"><img src="{icon}" alt=""><div class="w1">Opportunities</div><div class="w2">ARENA</div></div>
  {emblem_html(n.get('country', ''), n.get('kind', ''))}
  <h1 class="title">{esc(n['title'])}</h1>
  <div class="rule"></div>
  <div class="sub">{esc(n['subtitle'])}</div>
  <div class="intro">{esc(n['intro'])}</div>
  <div class="sec"><h2>Overview:</h2><i></i></div>
  <ul class="ov">{ov}</ul>
  <div class="dl">Deadline: {esc(n['deadline'])}</div>
  <div class="sec"><h2>{esc(n.get("bn_title") or "Benefits")}:</h2><i></i></div>
  <ul class="bn">{bn}</ul>
  <div class="sec"><h2>How to Apply:</h2><i></i></div>
  <div class="how">{esc(n['how'])}</div>
  <div class="foot">
    <div class="brand"><img src="{icon}" alt="Opportunities Arena"><div><div class="t1">Opportunities</div><div class="t2">ARENA</div></div></div>
    <div class="handle">{esc(n['handle'])}</div>
  </div>
</section>"""
    page_html = (f"<!doctype html><html><head><meta charset='utf-8'>"
                 f"<style>{css}</style></head><body>{section}</body></html>")
    html_path = os.path.join(outdir, "news-poster.html")
    with open(html_path, "w") as fh:
        fh.write(page_html)
    from playwright.sync_api import sync_playwright
    files = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1080, "height": 1350},
                                device_scale_factor=1)
        page.goto(file_url(html_path))
        state = page.evaluate("""async () => {
          const want = ['800 30px Poppins','700 30px Poppins','600 30px Poppins','500 30px Poppins'];
          await Promise.all(want.map(w => document.fonts.load(w)));
          await document.fonts.ready;
          await Promise.all([...document.images].map(i => i.decode().catch(() => null)));
          return want.filter(w => !document.fonts.check(w));
        }""")
        if state:
            raise RuntimeError(f"news fonts not loaded: {state}")
        page.wait_for_timeout(200)
        # Fit: title <= 2 lines, subtitle 1 line, nowrap rows shrink
        # to fit width, then the whole body scales so it ends above
        # the footer. QA below checks the result; nothing is hidden.
        fit = page.evaluate("""() => {
          const slide = document.querySelector('.slide');
          const h1 = document.querySelector('h1');
          let fs = 44;
          const lines = () => Math.round(h1.getBoundingClientRect().height / (fs * 1.16));
          while ((lines() > 2 || h1.scrollWidth > h1.clientWidth + 1) && fs > 30) {
            fs -= 1; h1.style.fontSize = fs + 'px'; }
          const sub = document.querySelector('.sub');
          let ss = 38;
          while (sub.scrollWidth > sub.clientWidth + 1 && ss > 24) { ss -= 1; sub.style.fontSize = ss + 'px'; }
          const footTop = document.querySelector('.foot').getBoundingClientRect().top;
          const how = document.querySelector('.how');
          let s = 1;
          const fitRows = () => document.querySelectorAll('.ov li,.bn li,.dl').forEach(el => {
            el.style.fontSize = '';
            let px = parseFloat(getComputedStyle(el).fontSize);
            while (el.scrollWidth > el.clientWidth + 1 && px > 20) { px -= 0.5; el.style.fontSize = px + 'px'; }
          });
          fitRows();
          while (how.getBoundingClientRect().bottom > footTop - 34 && s > 0.8) {
            s -= 0.02; slide.style.setProperty('--s', s.toFixed(2)); fitRows(); }
          // spare room: spread sections a little (up to 1.12)
          while (how.getBoundingClientRect().bottom < footTop - 90 && s < 1.12) {
            s += 0.02; slide.style.setProperty('--s', s.toFixed(2)); fitRows(); }
          if (how.getBoundingClientRect().bottom > footTop - 34) {
            s -= 0.02; slide.style.setProperty('--s', s.toFixed(2)); fitRows(); }
          return {title: fs, sub: ss, scale: s.toFixed(2), titleLines: lines()};
        }""")
        bad = page.evaluate("""() => {
          const bad = [];
          const slide = document.querySelector('.slide');
          const sr = slide.getBoundingClientRect();
          const h1 = document.querySelector('h1');
          const fs = parseFloat(getComputedStyle(h1).fontSize);
          if (h1.getBoundingClientRect().height > fs * 1.16 * 2 + 4) bad.push('title-over-2-lines');
          document.querySelectorAll('h1,.sub,.intro,.ov li,.dl,.bn li,.how,.handle,.sec h2').forEach(el => {
            if (el.scrollWidth > el.clientWidth + 2) bad.push('text-overflow:' + el.className + el.tagName);
            const r = el.getBoundingClientRect();
            if (r.left < sr.left + 60 || r.right > sr.right - 60) bad.push('outside-margin:' + (el.className || el.tagName));
          });
          const intro = document.querySelector('.intro');
          const ifs = parseFloat(getComputedStyle(intro).fontSize);
          if (intro.getBoundingClientRect().height > ifs * 1.5 * 3 + 8) bad.push('intro-over-3-lines');
          const foot = document.querySelector('.foot').getBoundingClientRect();
          const how = document.querySelector('.how').getBoundingClientRect();
          if (how.bottom > foot.top - 24) bad.push('body-footer-overlap');
          if (foot.bottom > sr.bottom - 24) bad.push('footer-clip');
          const brand = document.querySelector('.brand').getBoundingClientRect();
          const hd = document.querySelector('.handle').getBoundingClientRect();
          if (brand.right > hd.left - 24) bad.push('brand-handle-overlap');
          if (document.querySelector('.handle').textContent.trim() !== '@opportunities.arena') bad.push('handle-wrong');
          const txt = slide.innerText;
          if (/https?:\\/\\/|www\\./i.test(txt)) bad.push('link-on-poster');
          if (/\\binsurab\\b/i.test(txt)) bad.push('old-brand-on-poster');
          if (document.querySelectorAll('.ov li').length < 4) bad.push('overview-too-short');
          if (document.querySelectorAll('.bn li').length < 3) bad.push('benefits-too-short');
          const imgs = [...document.images].filter(i => !i.complete || !i.naturalWidth);
          if (imgs.length) bad.push('image-not-loaded');
          const em = document.querySelector('.emblem').getBoundingClientRect();
          if (Math.abs((em.left + em.right) / 2 - (sr.left + sr.right) / 2) > 3) bad.push('emblem-not-centred');
          return [...new Set(bad)];
        }""")
        f["_visual_qa"] = bad
        print(f"news v1 fit={fit} visual QA: {'FAIL ' + str(bad) if bad else 'PASS'}")
        path = os.path.join(outdir, "post-1.png")
        page.query_selector(".slide").screenshot(path=path)
        files.append(path)
        browser.close()
    return files
