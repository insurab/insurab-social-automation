#!/usr/bin/env python3
"""Insurab carousel: designed graphics only, no people photos.
Handle LEFT, transparent logo RIGHT, cream dominant, huge hook.
Cover/CTA use professional inline SVG graphics related to the
opportunity (AI chip/laptop/certificate, passport/plane/flag,
lab flask, etc.). No stock, people, building or place photos are
fetched or rendered. Facts only from create_post.build_content().
"""
import hashlib
import html as html_mod
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
      "Chrome/120 Safari/537.36")
API_UA = "InsurabSocialAutomation/1.0 (contact@insurab.com)"
CREAM = "#f7f1e3"
INK = "#16130e"


def esc(s):
    return html_mod.escape(re.sub(r"<[^>]+>", "", s or ""), quote=False)


def clean(s):
    return html_mod.unescape(re.sub(r"<[^>]+>", "", s or "")).strip()


def short_words(s, n=9):
    words = clean(s).split()
    return " ".join(words[:n]).rstrip(",;:") + ("." if len(words) > n else "")


def file_url(path):
    return "file://" + os.path.abspath(path)


def variant_for(url, title=""):
    key = (url or title or "insurab").strip().lower()
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % 3


def graphic_side_for(url, title=""):
    """Designed-graphic side rotates per article: hash % 2."""
    key = (url or title or "insurab").strip().lower()
    return "left" if int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2 == 0 else "right"


def decor_for(url, title=""):
    """v19 decor rotation: 0 blob, 1 certificate, 2 sticker, 3 flag.
    Certificate ONLY for courses/certificates - never fellowship/
    internship/scholarship. No skyline, no arch."""
    key = ((url or title or "insurab").strip().lower() + "decor-v12")
    decor = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 4
    if decor == 1 and not re.search(
            r"certificate|course|certification|training", title or "", re.I):
        decor = 2
    return decor


def cover_variant_for(url, title="", style="carousel"):
    """v29 cover variant rotation: 0 = arch big-title (+ certificate
    cards for course/list), 1/2 = classic bottom-graphic covers.
    Arch style is sometimes only, not every opportunity."""
    key = ((url or title or "insurab").strip().lower()
           + "|cover-v29|" + (style or "carousel"))
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % 3


def subline_mix_html(sub):
    """Cover subline: bold sans lead + italic serif accent tail.
    Text is preserved exactly; only typography changes."""
    text = clean(sub)
    if not text:
        return ""
    sentences = re.split(r"(?<=[.!?])\s+", text, maxsplit=1)
    if len(sentences) == 2 and sentences[1]:
        lead, tail = sentences
    elif "," in text:
        lead, tail = text.split(",", 1)
        lead, tail = lead + ",", tail.strip()
    else:
        words = text.split()
        cut = max(1, len(words) - 3)
        lead, tail = " ".join(words[:cut]), " ".join(words[cut:])
    if not tail:
        return f"<strong>{esc(lead)}</strong>"
    return (f"<strong>{esc(lead)}</strong> "
            f'<span class="sub-serif">{esc(tail)}</span>')


def highlight_for(accent_hex):
    """Harmonious marker highlight: warm editorial gold for every accent.
    The serif accent word carries the accent colour; the marker stays a
    consistent warm gold so it never clashes (no coral/green complements)."""
    return "#ffd23f"



# ---------- v27 colour system: inspired, not copied ----------
# Every opportunity gets a deterministic curated palette. Cream,
# ink, handle and transparent logo stay consistent; accent and the
# light slide/card tints vary slightly from slide to slide. All
# accents are dark enough for white text and for text on cream.
PALETTES = [
    {"name":"royal-teal", "accent":"#1c3f94", "accent2":"#0e4a55", "accent3":"#5b2a86", "highlight":"#ffd23f",
     "bgs":["#f7f1e3","#eef3fb","#eef7f4","#fff6e6","#f3eefb"],
     "tints":["#fff6e6","#eef3fb","#eef7f4","#f3eefb"]},
    {"name":"forest-gold", "accent":"#2f5d50", "accent2":"#5d6b2f", "accent3":"#8a5a18", "highlight":"#ffe08a",
     "bgs":["#f7f1e3","#eef7f0","#f7f3df","#fff6e6","#eef3fb"],
     "tints":["#eef7f0","#fff6e6","#f7f3df","#eef3fb"]},
    {"name":"burgundy-rose", "accent":"#7a2e3f", "accent2":"#96404f", "accent3":"#5b2a86", "highlight":"#ffd6a5",
     "bgs":["#f7f1e3","#fbf0ee","#f7eef3","#fff6e6","#f3eefb"],
     "tints":["#fbf0ee","#fff6e6","#f7eef3","#f3eefb"]},
    {"name":"burnt-orange", "accent":"#9a3d16", "accent2":"#b34724", "accent3":"#8a5a18", "highlight":"#ffe08a",
     "bgs":["#f7f1e3","#fff1e6","#fff6e6","#f7f3df","#eef7f4"],
     "tints":["#fff1e6","#fff6e6","#f7f3df","#eef7f4"]},
    {"name":"deep-teal", "accent":"#0e4a55", "accent2":"#14666b", "accent3":"#1c3f94", "highlight":"#bfe8dd",
     "bgs":["#f7f1e3","#e9f5f3","#eef3fb","#fff6e6","#eef7f0"],
     "tints":["#e9f5f3","#eef3fb","#fff6e6","#eef7f0"]},
    {"name":"plum-blue", "accent":"#5b2a86", "accent2":"#7a2e5f", "accent3":"#1c3f94", "highlight":"#e3d4ff",
     "bgs":["#f7f1e3","#f3eefb","#f7eef3","#eef3fb","#fff6e6"],
     "tints":["#f3eefb","#f7eef3","#eef3fb","#fff6e6"]},
    {"name":"navy-coral", "accent":"#16324f", "accent2":"#9a3d16", "accent3":"#0e4a55", "highlight":"#ffd6a5",
     "bgs":["#f7f1e3","#eef3fb","#fff1e6","#e9f5f3","#fff6e6"],
     "tints":["#eef3fb","#fff1e6","#e9f5f3","#fff6e6"]},
    {"name":"olive-burgundy", "accent":"#556b2f", "accent2":"#7a2e3f", "accent3":"#8a5a18", "highlight":"#ffe08a",
     "bgs":["#f7f1e3","#f2f5e6","#fbf0ee","#fff6e6","#f7f3df"],
     "tints":["#f2f5e6","#fbf0ee","#fff6e6","#f7f3df"]},
    {"name":"indigo-mint", "accent":"#2b2a7a", "accent2":"#14666b", "accent3":"#5b2a86", "highlight":"#bfe8dd",
     "bgs":["#f7f1e3","#eeeefb","#e9f5f3","#f3eefb","#fff6e6"],
     "tints":["#eeeefb","#e9f5f3","#f3eefb","#fff6e6"]},
    {"name":"maroon-teal", "accent":"#6e2434", "accent2":"#0e4a55", "accent3":"#9a3d16", "highlight":"#ffd6a5",
     "bgs":["#f7f1e3","#fbf0ee","#e9f5f3","#fff1e6","#fff6e6"],
     "tints":["#fbf0ee","#e9f5f3","#fff1e6","#fff6e6"]},
    {"name":"blue-green", "accent":"#14532d", "accent2":"#1c3f94", "accent3":"#14666b", "highlight":"#d9f99d",
     "bgs":["#f7f1e3","#eef7f0","#eef3fb","#e9f5f3","#fff6e6"],
     "tints":["#eef7f0","#eef3fb","#e9f5f3","#fff6e6"]},
    {"name":"cocoa-blue", "accent":"#6b3a1f", "accent2":"#16324f", "accent3":"#7a2e3f", "highlight":"#ffe08a",
     "bgs":["#f7f1e3","#f7efe6","#eef3fb","#fbf0ee","#fff6e6"],
     "tints":["#f7efe6","#eef3fb","#fbf0ee","#fff6e6"]},
]

def _rgb(hex_color):
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) / 255 for i in (0, 2, 4))

def _luminance(hex_color):
    vals = []
    for c in _rgb(hex_color):
        vals.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * vals[0] + 0.7152 * vals[1] + 0.0722 * vals[2]

def contrast_ratio(a, b):
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)

def palette_for(url="", title="", style="carousel"):
    """New curated palette per opportunity; style offset keeps the
    two carousel styles from always matching on the same article."""
    key = ((url or title or "insurab").strip().lower()
           + "|palette-v27|" + (style or "carousel"))
    seed = int(hashlib.sha256(key.encode()).hexdigest(), 16)
    return PALETTES[seed % len(PALETTES)]

def slide_accents(palette):
    """Cover, benefits, eligibility, dates, CTA accent rotation."""
    return [palette["accent"], palette["accent2"], palette["accent3"],
            palette["accent2"], palette["accent3"]]

def slide_palette_vars(palette, index):
    """CSS variables for one slide (0-based). Background and card
    tints rotate every slide while the base stays cream/light."""
    accents = slide_accents(palette)
    accent = accents[index % len(accents)]
    bg = palette["bgs"][index % len(palette["bgs"])]
    tints = [palette["tints"][(index + k) % len(palette["tints"])]
             for k in range(4)]
    return (f"--accent:{accent};--accent2:{palette['accent2']};"
            f"--accent3:{palette['accent3']};--hl:{palette['highlight']};"
            f"--slide-bg:{bg};--tint0:{tints[0]};--tint1:{tints[1]};"
            f"--tint2:{tints[2]};--tint3:{tints[3]}")

def apply_palette_to_section(section, palette, index):
    """Inject per-slide variables and resolve graphic placeholders
    with that slide's accent/highlight."""
    accent = slide_accents(palette)[index % 5]
    section = section.replace("__ACCENT__", accent)
    section = section.replace("__HL__", palette["highlight"])
    section = section.replace("#ffd23f", palette["highlight"])
    style = slide_palette_vars(palette, index)
    return re.sub(r'<section class="([^"]+)"',
                  lambda m: f'<section class="{m.group(1)}" style="{style}"',
                  section, count=1)


# ---------- v24 designed graphics only (no people/photos) ----------
def _is_course_article(f):
    title=(f.get("Title","") or "").lower()
    blob=" ".join(str(f.get(k,"")) for k in ("Title","Intro","Level","What it covers")).lower()
    return bool(re.search(r"\bcourses?\b|\bcertificates?\b|online learning|e-?learning",title)) and bool(
        f.get("CourseList") or f.get("What it covers") or f.get("Level") or re.search(r"online|self-paced|free certificate",blob))

def graphic_kind_for(f, country=""):
    """Related designed-graphic kind for every opportunity type."""
    blob=" ".join(str(f.get(k,"")) for k in ("Title","Host","Field","Level","Intro","What it covers")).lower()
    if _is_course_article(f):
        return "ai-course" if re.search(r"artificial intelligence|\bai\b|machine learning|data science",blob) else "course"
    if len(f.get("ListItems") or [])>=3:
        return "scholarship"  # deadline list, not one item's subject
    rules=[
        (r"medical|medicine|health|nursing|hospital|clinical|pharma","medical"),
        (r"space|nasa|astronom|aerospace|satellite","space"),
        (r"engineer|robot|computer|technology|programming","engineering"),
        (r"business|management|mba|finance|economics","business"),
        (r"law|legal|human rights|policy|governance","law"),
        (r"agricultur|climate|environment|sustainab|energy|food security","climate"),
        (r"woods hole|whoi|oceanograph|marine|ocean|fisheries|research|lab|laboratory|science|fellowship","lab"),
        (r"internship|trainee|work experience","internship"),
        (r"scholarship|university|bachelor|master|phd|degree|study","scholarship"),
    ]
    for pat,kind in rules:
        if re.search(pat,blob): return kind
    return "scholarship" if country else "opportunity"

def _g_card(x,y,w,h,fill="#fffdf6",r=34,stroke="rgba(22,19,14,.12)"):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" stroke="{stroke}" stroke-width="3"/>'
def _g_chip(cx,cy,label="AI"):
    pins="".join(f'<path d="M{cx-58+i*29} {cy-78}v-28M{cx-58+i*29} {cy+78}v28M{cx-78} {cy-58+i*29}h-28M{cx+78} {cy-58+i*29}h28" stroke="__ACCENT__" stroke-width="9" stroke-linecap="round"/>' for i in range(5))
    return pins+f'<rect x="{cx-78}" y="{cy-78}" width="156" height="156" rx="34" fill="__ACCENT__"/><rect x="{cx-52}" y="{cy-52}" width="104" height="104" rx="24" fill="#f7f1e3"/><text x="{cx}" y="{cy+24}" text-anchor="middle" font-family="Inter,sans-serif" font-size="62" font-weight="900" fill="__ACCENT__">{label}</text>'
def _g_laptop(x,y,scale=1):
    return f"""<g transform="translate({x} {y}) scale({scale})">
    <rect x="0" y="0" width="330" height="225" rx="24" fill="#16130e"/>
    <rect x="18" y="18" width="294" height="189" rx="14" fill="#eef3fb"/>
    <path d="M55 165 L120 105 L175 135 L255 62" fill="none" stroke="__ACCENT__" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>
    <circle cx="120" cy="105" r="14" fill="#ffd23f"/><circle cx="255" cy="62" r="16" fill="#ffd23f"/>
    <path d="M-28 248h386l28 34H-56z" fill="#2a251c"/><rect x="128" y="252" width="74" height="12" rx="6" fill="#f7f1e3" opacity=".65"/></g>"""
def _g_certificate(x,y,scale=1):
    return f"""<g transform="translate({x} {y}) rotate(-5) scale({scale})">
    <rect width="300" height="215" rx="18" fill="#fffdf4" stroke="#c9a86a" stroke-width="6"/>
    <rect x="22" y="22" width="256" height="171" rx="10" fill="none" stroke="#e7d9b8" stroke-width="4"/>
    <circle cx="150" cy="76" r="34" fill="#ffd23f"/><path d="M132 76l13 13 25-28" fill="none" stroke="#16130e" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>
    <path d="M62 138h176M92 166h116" stroke="__ACCENT__" stroke-width="10" stroke-linecap="round"/>
    <path d="M238 150l16 48 18-18 18 18 14-48" fill="__ACCENT__"/></g>"""
def _g_passport(x,y,country=""):
    flag=flag_html(country) if country else ""
    # flag_html returns HTML span; extract inner svg shapes for nesting
    inner=""
    m=re.search(r'<svg[^>]*>(.*)</svg>',flag,re.S)
    if m: inner=m.group(1)
    flag_svg=f'<g transform="translate({x+72} {y+58}) scale(1.05)"><clipPath id="flagclip"><circle cx="60" cy="40" r="38"/></clipPath><g clip-path="url(#flagclip)">{inner}</g><circle cx="60" cy="40" r="38" fill="none" stroke="#fff" stroke-width="6"/></g>' if inner else f'<circle cx="{x+135}" cy="{y+100}" r="42" fill="#ffd23f"/><path d="M{x+93} {y+100}h84M{x+135} {y+58}c28 28 28 56 0 84M{x+135} {y+58}c-28 28-28 56 0 84" fill="none" stroke="__ACCENT__" stroke-width="6"/>'
    return f"""<g transform="rotate(-6 {x+135} {y+175})"><rect x="{x}" y="{y}" width="270" height="355" rx="28" fill="__ACCENT__"/>
    <rect x="{x+22}" y="{y+22}" width="226" height="311" rx="20" fill="none" stroke="#f7f1e3" stroke-width="4" opacity=".75"/>
    {flag_svg}<path d="M{x+58} {y+205}h154M{x+82} {y+240}h106" stroke="#f7f1e3" stroke-width="11" stroke-linecap="round"/>
    <text x="{x+135}" y="{y+305}" text-anchor="middle" font-family="Inter,sans-serif" font-size="27" font-weight="900" letter-spacing="4" fill="#f7f1e3">PASSPORT</text></g>"""
def _g_plane(x,y,scale=1):
    return f'<g transform="translate({x} {y}) scale({scale})"><path d="M10 95 L250 10 L165 190 L125 120 Z" fill="#ffd23f" stroke="#16130e" stroke-width="7" stroke-linejoin="round"/><path d="M125 120 L250 10" stroke="#16130e" stroke-width="7"/><path d="M-35 145c55 35 120 38 185 8" fill="none" stroke="__ACCENT__" stroke-width="8" stroke-dasharray="3 18" stroke-linecap="round"/></g>'
def _g_flask(cx,cy,scale=1):
    return f"""<g transform="translate({cx} {cy}) scale({scale})">
    <path d="M-42-170h84M-28-170v92l-82 150c-14 27 5 58 35 58h150c30 0 49-31 35-58l-82-150v-92" fill="#eef3fb" stroke="#16130e" stroke-width="10" stroke-linejoin="round"/>
    <path d="M-78 38h156l32 58c8 16-4 34-22 34H-88c-18 0-30-18-22-34z" fill="__ACCENT__" opacity=".88"/>
    <circle cx="-38" cy="78" r="15" fill="#ffd23f"/><circle cx="28" cy="98" r="11" fill="#fff"/><circle cx="52" cy="58" r="8" fill="#fff"/>
    <ellipse cx="0" cy="-20" rx="150" ry="48" fill="none" stroke="#ffd23f" stroke-width="8" transform="rotate(-18)"/>
    <circle cx="142" cy="-62" r="17" fill="#ffd23f" stroke="#16130e" stroke-width="6"/></g>"""
def _g_cap(x,y,scale=1):
    return f'<g transform="translate({x} {y}) scale({scale})"><path d="M0 70 L170 0 L340 70 L170 140Z" fill="#16130e"/><path d="M82 105v72c0 34 176 34 176 0v-72l-88 38z" fill="__ACCENT__"/><path d="M340 70v105" stroke="#ffd23f" stroke-width="12" stroke-linecap="round"/><circle cx="340" cy="190" r="18" fill="#ffd23f"/></g>'
def _g_columns(x,y,scale=1):
    cols="".join(f'<rect x="{x+35+i*62}" y="{y+92}" width="34" height="150" rx="8" fill="#fffdf6" stroke="rgba(22,19,14,.16)" stroke-width="3"/>' for i in range(4))
    return f'<path d="M{x} {y+82} L{x+150} {y} L{x+300} {y+82}Z" fill="__ACCENT__"/><rect x="{x+12}" y="{y+82}" width="276" height="24" rx="8" fill="#16130e"/>{cols}<rect x="{x}" y="{y+248}" width="300" height="26" rx="9" fill="#16130e"/>'
def _g_icon(kind):
    # central motif per kind, canvas 460x520
    if kind=="ai-course":
        return _g_laptop(52,238,.92)+_g_chip(318,150,"AI")+_g_certificate(205,318,.62)
    if kind=="course":
        return _g_laptop(45,250,.95)+_g_certificate(150,72,.82)
    if kind in ("lab","internship"):
        return _g_flask(215,285,1.05)+_g_card(292,72,118,150,"#fffdf6",24)+'<path d="M322 105h58M322 140h58M322 175h38" stroke="__ACCENT__" stroke-width="11" stroke-linecap="round"/><circle cx="351" cy="205" r="0" fill="none"/>'
    if kind=="medical":
        return _g_card(92,92,276,330,"#fffdf6",42)+'<path d="M230 150v190M135 245h190" stroke="__ACCENT__" stroke-width="58" stroke-linecap="round"/><path d="M105 382h62l28-48 42 82 30-34h88" fill="none" stroke="#ffd23f" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/>'
    if kind=="space":
        return '<circle cx="330" cy="390" r="76" fill="__ACCENT__"/><ellipse cx="330" cy="390" rx="132" ry="34" fill="none" stroke="#ffd23f" stroke-width="12" transform="rotate(-16 330 390)"/><path d="M205 82c72 42 92 128 58 225l-92-24c-12-82 2-150 34-201z" fill="#fffdf6" stroke="#16130e" stroke-width="8"/><circle cx="205" cy="175" r="34" fill="#eef3fb" stroke="__ACCENT__" stroke-width="10"/><path d="M172 282l-62 82 92-28M263 307l58 58-86-6" fill="#ffd23f" stroke="#16130e" stroke-width="7" stroke-linejoin="round"/>'
    if kind=="engineering":
        return _g_chip(190,205,"</>")+'<circle cx="345" cy="365" r="82" fill="none" stroke="__ACCENT__" stroke-width="34" stroke-dasharray="34 24"/><circle cx="345" cy="365" r="34" fill="#ffd23f" stroke="#16130e" stroke-width="7"/>'
    if kind=="business":
        return _g_card(58,92,344,300,"#fffdf6",34)+'<path d="M105 330V245M175 330V195M245 330V155M315 330V118" stroke="__ACCENT__" stroke-width="42" stroke-linecap="round"/><path d="M92 255l78-62 70 28 92-92" fill="none" stroke="#ffd23f" stroke-width="13" stroke-linecap="round" stroke-linejoin="round"/><circle cx="350" cy="405" r="58" fill="#ffd23f" stroke="#16130e" stroke-width="7"/><text x="350" y="428" text-anchor="middle" font-family="Inter,sans-serif" font-size="62" font-weight="900" fill="#16130e">$</text>'
    if kind=="law":
        return '<path d="M230 82v330M120 412h220M82 150h296" stroke="#16130e" stroke-width="13" stroke-linecap="round"/><circle cx="230" cy="82" r="24" fill="#ffd23f" stroke="#16130e" stroke-width="7"/><path d="M105 150l-58 118h116zM355 150l-58 118h116z" fill="none" stroke="__ACCENT__" stroke-width="10" stroke-linejoin="round"/><path d="M38 268a67 34 0 0 0 134 0M288 268a67 34 0 0 0 134 0" fill="__ACCENT__"/>'
    if kind=="climate":
        return '<circle cx="128" cy="132" r="62" fill="#ffd23f"/><path d="M230 430V205M230 205l-88-62M230 205l96-48M230 205l-8 108" stroke="#16130e" stroke-width="15" stroke-linecap="round"/><path d="M285 390c82-18 112-82 104-160-78 8-132 52-140 126 42-48 78-76 118-92-44 34-78 76-98 128z" fill="__ACCENT__"/>'
    return None


def _g_icon_cta(kind):
    """CTA motif deliberately DIFFERENT from cover motif, same subject."""
    if kind=="ai-course":
        return _g_certificate(58,118,1.05)+_g_chip(356,392,"AI")
    if kind=="course":
        return _g_certificate(72,96,1.02)+_g_laptop(150,330,.62)
    if kind in ("lab","internship"):
        return _g_card(92,66,276,360,"#fffdf6",36)+'<circle cx="230" cy="176" r="62" fill="none" stroke="__ACCENT__" stroke-width="10"/><ellipse cx="230" cy="176" rx="96" ry="34" fill="none" stroke="#ffd23f" stroke-width="8" transform="rotate(-18 230 176)"/><circle cx="230" cy="176" r="18" fill="__ACCENT__"/><path d="M142 302h176M142 348h118" stroke="__ACCENT__" stroke-width="12" stroke-linecap="round"/>'
    if kind=="medical":
        return _g_card(58,110,344,280,"#fffdf6",36)+'<path d="M92 250h72l34-72 52 128 36-56h82" fill="none" stroke="__ACCENT__" stroke-width="15" stroke-linecap="round" stroke-linejoin="round"/><circle cx="368" cy="118" r="52" fill="#ffd23f"/><path d="M368 88v60M338 118h60" stroke="#16130e" stroke-width="16" stroke-linecap="round"/>'
    if kind=="space":
        return '<circle cx="218" cy="252" r="118" fill="__ACCENT__"/><ellipse cx="218" cy="252" rx="190" ry="52" fill="none" stroke="#ffd23f" stroke-width="14" transform="rotate(-16 218 252)"/><circle cx="178" cy="218" r="24" fill="#f7f1e3" opacity=".75"/><circle cx="386" cy="96" r="16" fill="#ffd23f"/><circle cx="64" cy="116" r="11" fill="__ACCENT__"/>'
    if kind=="engineering":
        return '<circle cx="218" cy="238" r="118" fill="none" stroke="__ACCENT__" stroke-width="48" stroke-dasharray="48 34"/><circle cx="218" cy="238" r="58" fill="#ffd23f" stroke="#16130e" stroke-width="8"/><text x="218" y="262" text-anchor="middle" font-family="Inter,sans-serif" font-size="54" font-weight="900" fill="#16130e">&lt;/&gt;</text>'
    if kind=="business":
        return '<circle cx="190" cy="238" r="118" fill="#ffd23f" stroke="#16130e" stroke-width="8"/><text x="190" y="292" text-anchor="middle" font-family="Inter,sans-serif" font-size="140" font-weight="900" fill="#16130e">$</text><path d="M300 356l58-58 34 24 52-70" fill="none" stroke="__ACCENT__" stroke-width="14" stroke-linecap="round" stroke-linejoin="round"/>'
    if kind=="law":
        return _g_columns(72,96,1.02)+'<path d="M150 392h160" stroke="#ffd23f" stroke-width="14" stroke-linecap="round"/>'
    if kind=="climate":
        return '<path d="M150 430c120-24 176-118 164-252-112 10-188 76-200 182 58-68 110-108 168-132-62 48-110 108-140 182z" fill="__ACCENT__"/><circle cx="356" cy="104" r="52" fill="#ffd23f"/>'
    if kind=="opportunity":
        return _g_cap(58,110,1.0)+_g_plane(190,300,.82)
    return None

def designed_graphic_html(kind, side="right", country="", cta=False, label="", arch=False):
    """Professional inline SVG only. No people, no stock/building photo."""
    labels={"ai-course":"AI + CERTIFICATE","course":"ONLINE COURSE","lab":"RESEARCH LAB","internship":"INTERNSHIP","medical":"HEALTH","space":"SPACE","engineering":"ENGINEERING","business":"BUSINESS","law":"LAW + POLICY","climate":"CLIMATE","scholarship":"STUDY ABROAD","opportunity":"OPPORTUNITY"}
    motif=_g_icon_cta(kind) if cta else _g_icon(kind)
    if motif is None:  # scholarship: cover passport, CTA columns (different)
        motif=(_g_passport(38,92,country)+_g_plane(238,58,.78)+_g_cap(150,372,.72)) if not cta else (_g_columns(72,118,.95)+_g_plane(210,330,.82)+_g_cap(42,58,.62))
    if cta:
        motif=motif+'<g transform="translate(392 392)"><circle r="46" fill="#ffd23f" stroke="#16130e" stroke-width="7"/><path d="M-22 2l16 16 30-34" fill="none" stroke="#16130e" stroke-width="11" stroke-linecap="round" stroke-linejoin="round"/></g>'
    chip_label=esc(label or labels.get(kind,"OPPORTUNITY"))
    variant = "cta" if cta else "cover"
    arch_cls = " arch-graphic" if arch else ""
    arch_attr = ' data-arch-graphic="true"' if arch else ""
    view_box = "0 0 460 520"
    return f"""<div class="designed-graphic graphic-{side}{arch_cls}" data-graphic="{esc(kind)}" data-graphic-variant="{variant}"{arch_attr} aria-hidden="true">
    <svg viewBox="{view_box}" preserveAspectRatio="xMidYMid meet" role="img" aria-label="Designed {esc(kind)} graphic">
    <circle cx="232" cy="262" r="205" fill="__ACCENT__" opacity=".13"/>
    <circle cx="232" cy="262" r="205" fill="none" stroke="__ACCENT__" stroke-width="4" stroke-dasharray="4 16" opacity=".55"/>
    <circle cx="70" cy="92" r="18" fill="#ffd23f"/><circle cx="402" cy="150" r="12" fill="__ACCENT__"/>
    <path d="M38 438c70-34 132 18 202-8s128-24 182 8" fill="none" stroke="#ffd23f" stroke-width="10" stroke-linecap="round" opacity=".8"/>
    {motif}
    <g transform="translate(230 478)"><rect x="-132" y="-27" width="264" height="54" rx="27" fill="#16130e"/><text y="8" text-anchor="middle" font-family="Inter,sans-serif" font-size="23" font-weight="900" letter-spacing="3" fill="#f7f1e3">{chip_label}</text></g>
    </svg></div>"""


def certificate_cards_html(f):
    """v29 course/list cover: small designed certificate cards with
    REAL related subject names detected in the article facts only.
    No provider names or provider claims are shown."""
    if not _is_course_article(f):
        return ""
    courses = " ".join(str(c.get("course", "")) for c in f.get("CourseList", []))
    blob = " ".join([str(f.get(k, "")) for k in
                     ("Title", "What it covers", "Intro", "Level")] + [courses]).lower()
    subjects = [
        (r"prompt engineering|prompting", "prompt engineering"),
        (r"machine learning", "machine learning"),
        (r"generative ai|genai", "generative ai"),
        (r"artificial intelligence|\bai\b", "artificial intelligence"),
        (r"python|programming|coding", "python coding"),
        (r"data science|data analysis|analytics", "data science"),
        (r"deep learning|neural", "deep learning"),
        (r"computer vision", "computer vision"),
        (r"natural language|\bnlp\b|language model", "language models"),
        (r"business|marketing|management", "business skills"),
        (r"design|ux|ui\b", "design skills"),
        (r"certificate|certification|badge", "certificate skills"),
        (r"online|self-paced|e-?learning", "online learning"),
    ]
    picked = []
    for pat, label in subjects:
        if re.search(pat, blob) and label not in picked:
            picked.append(label)
        if len(picked) == 3:
            break
    if len(picked) < 2:
        return ""
    card_label = "certificate" if re.search(r"certificate|certification|badge", blob) else "course"
    cards = ""
    for label in picked:
        cards += (f'<div class="cert-card"><span class="cert-ribbon"></span>'
                  f'<span class="cert-icon">{row_icon(label + " certificate")}</span>'
                  f'<b>{esc(label)}</b><span class="cert-label">{card_label}</span></div>')
    return f'<div class="cert-cards" data-cert-cards="{len(picked)}">{cards}</div>'


def mini_graphic_html(kind, context="benefits", country=""):
    """v25 small designed graphic for inner slides. Related subject
    motif + tiny context badge; SVG only, no people/photos."""
    motifs={
      "ai-course": _g_chip(92,82,"AI"),
      "course": _g_laptop(18,42,.45),
      "lab": _g_flask(92,92,.42),
      "internship": _g_flask(92,92,.42),
      "medical": '<path d="M92 28v108M38 82h108" stroke="__ACCENT__" stroke-width="34" stroke-linecap="round"/>',
      "space": '<circle cx="112" cy="104" r="38" fill="__ACCENT__"/><ellipse cx="112" cy="104" rx="68" ry="18" fill="none" stroke="#ffd23f" stroke-width="8" transform="rotate(-16 112 104)"/><path d="M58 18c34 22 42 58 28 96l-48-14c-4-34 4-62 20-82z" fill="#fffdf6" stroke="#16130e" stroke-width="6"/><circle cx="58" cy="62" r="15" fill="#eef3fb" stroke="__ACCENT__" stroke-width="6"/>',
      "engineering": _g_chip(88,82,"</>"),
      "business": '<path d="M38 132V88M78 132V62M118 132V42M152 132V24" stroke="__ACCENT__" stroke-width="24" stroke-linecap="round"/><path d="M28 92l42-30 38 16 48-46" fill="none" stroke="#ffd23f" stroke-width="9" stroke-linecap="round" stroke-linejoin="round"/>',
      "law": '<path d="M92 22v112M48 134h88M34 48h116" stroke="#16130e" stroke-width="8" stroke-linecap="round"/><path d="M42 48L18 92h48zM142 48l-24 44h48z" fill="none" stroke="__ACCENT__" stroke-width="7" stroke-linejoin="round"/><path d="M12 92a30 16 0 0 0 60 0M112 92a30 16 0 0 0 60 0" fill="__ACCENT__"/>',
      "climate": '<circle cx="52" cy="46" r="28" fill="#ffd23f"/><path d="M92 140V76M92 76L54 48M92 76l42-22" stroke="#16130e" stroke-width="9" stroke-linecap="round"/><path d="M112 126c38-8 52-38 48-74-36 4-60 24-64 58 20-22 36-35 54-42-20 16-36 35-44 58z" fill="__ACCENT__"/>',
      "scholarship": _g_cap(12,38,.47),
      "opportunity": '<circle cx="92" cy="82" r="56" fill="none" stroke="__ACCENT__" stroke-width="9"/><path d="M36 82h112M92 26c24 24 24 88 0 112M92 26c-24 24-24 88 0 112" fill="none" stroke="__ACCENT__" stroke-width="7"/>',
    }
    motif=motifs.get(kind, motifs["opportunity"])
    badges={
      "benefits": '<path d="M0-16l4.7 9.6 10.6 1.5-7.7 7.5 1.8 10.5L0 8.2l-9.4 4.9 1.8-10.5-7.7-7.5 10.6-1.5z" fill="#16130e"/>',
      "eligibility": '<path d="M-13 1l9 9 18-20" fill="none" stroke="#16130e" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>',
      "dates": '<rect x="-15" y="-13" width="30" height="28" rx="5" fill="none" stroke="#16130e" stroke-width="6"/><path d="M-15-4h30M-7-19v10M7-19v10" stroke="#16130e" stroke-width="6" stroke-linecap="round"/>',
      "cta": '<path d="M-14 0h24M2-10l10 10-10 10" fill="none" stroke="#16130e" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>',
    }
    badge=badges.get(context,badges["benefits"])
    return f"""<div class="mini-graphic" data-mini-graphic="{esc(kind)}:{esc(context)}" aria-hidden="true">
    <svg viewBox="0 0 184 164" role="img" aria-label="Small designed {esc(kind)} graphic">
    <circle cx="92" cy="82" r="76" fill="__ACCENT__" opacity=".13"/>
    <circle cx="92" cy="82" r="76" fill="none" stroke="__ACCENT__" stroke-width="3" stroke-dasharray="3 11" opacity=".55"/>
    {motif}
    <g transform="translate(150 132)"><circle r="27" fill="#ffd23f" stroke="#16130e" stroke-width="5"/>{badge}</g>
    </svg></div>"""

CSS = """
@font-face{font-family:Inter;src:url(__FONTS__/Inter.ttf);font-weight:100 900}
@font-face{font-family:SerifIt;src:url(__FONTS__/NotoSerifDisplay-BoldItalic.ttf);font-style:italic}
*{margin:0;padding:0;box-sizing:border-box;font-family:Inter,sans-serif}
body{background:#ddd}
.slide{width:1080px;height:1350px;position:relative;overflow:hidden;display:flex;flex-direction:column;padding:52px 64px 64px;background:#f7f1e3;background:var(--slide-bg,#f7f1e3);color:#16130e}
.head{width:100%;display:flex;justify-content:space-between;align-items:flex-start;z-index:8}
.handle{font-weight:800;font-size:28px;letter-spacing:.2px;text-transform:lowercase;z-index:9;padding-top:20px;background:none;text-shadow:0 2px 14px rgba(247,241,227,.55)}
.v1 .handle{text-shadow:none}
.v1.inner-cream .handle{text-shadow:none}
.head-right{display:flex;flex-direction:column;align-items:flex-end;gap:10px;z-index:9}
/* v14: transparent logo directly, NO badge/background behind it */
.logo{height:68px;display:block;background:none;filter:drop-shadow(0 2px 10px rgba(247,241,227,.45))}
.logo-white{filter:drop-shadow(0 1px 3px rgba(0,0,0,.75)) drop-shadow(0 0 16px rgba(0,0,0,.45))}
.category{max-width:460px;text-align:center;font-size:20px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase;line-height:1.3;border:2px solid currentColor;border-radius:999px;padding:9px 20px;background:rgba(247,241,227,.92);color:#16130e}
.eyebrow{margin-top:44px;z-index:8;align-self:flex-start;font-size:20px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase;max-width:820px;line-height:1.35;border:2px solid currentColor;border-radius:999px;padding:10px 22px;background:rgba(247,241,227,.94);color:#16130e}
h1{margin-top:26px;font-size:var(--hook-size,118px);line-height:.97;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8;max-width:952px}
h1 .hook-line{display:block;white-space:nowrap}
.serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;letter-spacing:-1px}
/* yellow appears ONLY here: the single highlighted hook word/number */
.mark{background:__HL__;border-radius:18px;padding:0 14px;box-decoration-break:clone;-webkit-box-decoration-break:clone}
h1.hook-long{letter-spacing:-4px}h1.hook-xlong{letter-spacing:-3px}
.slide.compact h1{font-size:min(96px,var(--hook-size,118px))}
.sub{margin-top:34px;font-size:40px;font-weight:650;line-height:1.35;max-width:780px;z-index:8}
.bignum{margin-top:auto;z-index:8;display:flex;align-items:baseline;gap:26px;max-width:570px}
.bignum.big-long b{font-size:118px;letter-spacing:-5px}
.bignum b{font-size:190px;font-weight:900;letter-spacing:-8px;line-height:.9}
.bignum span{font-size:32px;font-weight:750;line-height:1.25;max-width:280px;text-transform:lowercase}
.foot{flex-shrink:0;margin-top:34px;display:flex;justify-content:space-between;align-items:center;z-index:8;padding-top:24px;font-size:25px;font-weight:700;letter-spacing:2px;text-transform:uppercase}
.foot .arrow{font-size:52px;line-height:1;letter-spacing:0}
.foot .close-mark{font-size:30px;line-height:1}
.foot .count{display:flex;align-items:center;gap:22px;white-space:nowrap;margin-left:auto;padding-left:40px}
h2{flex-shrink:0;margin-top:30px;max-width:720px;position:relative;font-size:94px;line-height:.98;font-weight:900;letter-spacing:-4px;text-transform:lowercase;z-index:8}
h2 .serif{color:__ACCENT__}
.rows{margin-top:34px;z-index:8;display:flex;flex-direction:column;flex:1;min-height:0;justify-content:center;gap:22px;padding-bottom:10px}
.row{display:flex;gap:34px;align-items:flex-start}
.row .n{font-family:SerifIt,serif;font-style:italic;font-size:56px;line-height:1;min-width:82px;color:__ACCENT__}
.row h3{font-size:54px;font-weight:850;line-height:1.12;text-transform:lowercase;letter-spacing:-.5px}
.row p{margin-top:12px;font-size:40px;font-weight:550;line-height:1.38;opacity:.88;max-width:780px}
.rows.has-docs{display:flex;flex-direction:column;gap:18px;justify-content:flex-start}
.v2 .rows.has-docs .row{flex-direction:row}
.date-rows{justify-content:space-evenly;gap:18px}.date-rows .row{min-height:0;align-items:flex-start;justify-content:center}.date-rows .row>div{width:100%}
.docs{flex-shrink:0;margin-top:30px;padding-top:24px;position:relative;z-index:9}
.docs .docs-title{font-size:22px;font-weight:800;letter-spacing:3px;text-transform:uppercase;opacity:.7;margin-bottom:16px}
.chips{display:flex;flex-wrap:wrap;gap:14px}
.chip{font-size:27px;font-weight:700;padding:11px 24px;border-radius:999px;border:3px solid __ACCENT__}
.bigstrip{margin-top:30px;z-index:8;display:flex;align-items:baseline;gap:22px}
.bigstrip b{font-size:110px;font-weight:900;letter-spacing:-5px;line-height:.9;color:__ACCENT__}
.bigstrip span{font-size:31px;font-weight:750;text-transform:lowercase}
.saveprompt{margin-top:20px;z-index:8;font-size:34px;font-weight:800;line-height:1.35}
.warning{margin-top:22px;z-index:8;align-self:flex-start;font-size:32px;font-weight:800;line-height:1.3;padding:18px 28px;border-radius:22px;background:#f7f1e3;color:#7a2e3f;border:3px solid currentColor;max-width:520px}
.v0 .warning,.v2 .warning{background:#fff;color:__ACCENT__}
.date-row .dnote{margin-top:8px;font-size:26px;font-weight:650;opacity:.68}
.date-row{align-items:baseline}
.date-row .when{font-weight:800;font-size:45px;line-height:1.14;letter-spacing:-.5px;min-width:0}
.date-row .dlabel{font-size:24px;font-weight:800;letter-spacing:2.5px;text-transform:uppercase;opacity:.72;margin-bottom:8px}
.date-row.hot .when{color:__ACCENT__}
/* v28 CTA fills the slide: giant heading + serif accent, big
   keyword pill, larger graphic, link card beside it, bg shape */
.slide.cta .eyebrow{font-size:24px;padding:14px 30px;margin-top:28px}
.cta .big{max-width:952px;margin-top:30px;font-size:150px;line-height:.95;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8;white-space:nowrap}
.cta .big .serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;font-size:.66em;letter-spacing:-2px;color:__ACCENT__}
.cta .scribble{margin-top:12px}
.cta .kw{display:inline-block;align-self:flex-start;max-width:100%;margin-top:30px;font-weight:900;letter-spacing:-1px;padding:28px 76px;border:4px solid __ACCENT__;border-radius:999px;transform:rotate(-2deg);z-index:8;background:#f7f1e3;color:__ACCENT__;box-shadow:0 22px 48px rgba(22,19,14,.20)}
.cta .designed-graphic{width:470px;height:531px;bottom:150px;right:16px}
.cta .graphic-left{left:16px;right:auto}
.cta-shape{position:absolute;z-index:1;width:780px;height:780px;border-radius:50%;background:__ACCENT__;opacity:.13;bottom:-190px;right:-250px;pointer-events:none}
.cta.side-left .cta-shape{right:auto;left:-250px}
.cta-ring{position:absolute;z-index:1;width:620px;height:620px;border-radius:50%;border:5px dashed __ACCENT__;opacity:.35;bottom:-110px;right:-170px;pointer-events:none}
.cta.side-left .cta-ring{right:auto;left:-170px}
.cta-card{position:relative;z-index:8;margin-top:48px;width:496px;background:rgba(255,253,246,.88);border:2px solid rgba(22,19,14,.08);border-left:14px solid __ACCENT__;border-radius:36px;box-shadow:0 20px 44px rgba(22,19,14,.12);padding:42px 44px}
.cta.side-left .cta-card{margin-left:456px}
.cta.side-right .cta-card{align-self:flex-start}
.cta p{position:relative;z-index:8;font-size:48px;font-weight:700;line-height:1.32;max-width:420px}
.cta .foot{margin-top:auto}
.cta .path{max-width:420px;overflow-wrap:break-word;margin-top:24px;z-index:8;font-size:35px;font-weight:850;line-height:1.35;letter-spacing:.2px;color:__ACCENT__}
.cta .cta-save{margin-top:30px;padding-top:24px;border-top:3px solid rgba(22,19,14,.16);font-size:29px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase}
.slide.compact.cta .big{font-size:138px}
.slide.compact.cta .kw{padding:26px 60px}
.slide.compact.cta .designed-graphic{width:460px;height:520px}
.slide.compact.cta .cta-card{padding:32px 38px}
.slide.compact.cta p{font-size:42px}
.slide.compact.cta .path{font-size:31px}
.designed-graphic{position:absolute;z-index:2;right:22px;bottom:192px;width:410px;height:463px;pointer-events:none}
.graphic-left{left:22px;right:auto}
.designed-graphic svg{width:100%;height:100%;display:block;overflow:visible}
.mini-graphic{position:absolute;z-index:3;right:64px;top:204px;width:112px;height:100px;pointer-events:none}
.mini-graphic svg{width:100%;height:100%;display:block;overflow:visible}

/* v29 cover: giant stacked hook LEFT, designed graphic in an
   arch top-right, bold + italic-serif subline. No people/building
   photo inside the arch - related SVG motif only. */
.hero.cover-v29 h1{max-width:640px;line-height:.94;letter-spacing:-5px}
.hero.cover-v29 .eyebrow-row,.hero.cover-v29 .eyebrow{max-width:620px}
.hero.cover-v29 .sub{max-width:650px;font-size:42px;line-height:1.34}
.hero.cover-v29 .sub strong{font-weight:880}
.hero.cover-v29 .sub .sub-serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;font-size:1.08em;color:__ACCENT__}
.hero.cover-v29 .warning{max-width:620px}
.hero.cover-v29 .designed-graphic.arch-graphic{top:158px;right:64px;left:auto;bottom:auto;width:300px;height:430px;overflow:hidden;border-radius:999px 999px 34px 34px;background:var(--tint2,#eef3fb);border:5px solid __ACCENT__;box-shadow:0 28px 54px rgba(22,19,14,.20)}
.hero.cover-v29 .arch-graphic svg{width:100%;height:100%;overflow:hidden}
.hero.cover-v29.arch-variant-1 .arch-graphic{background:__ACCENT__;border-color:__ACCENT__}
.hero.cover-v29.arch-variant-2 .arch-graphic{transform:rotate(2deg);box-shadow:20px 20px 0 __HL__,0 28px 54px rgba(22,19,14,.18)}
.hero.cover-v29.side-left .blob,.hero.cover-v29.side-left .cert,.hero.cover-v29.side-left .sticker-cover,.hero.cover-v29.side-left .bignum,.hero.cover-v29.side-left .flag-wrap{align-self:flex-start}
.slide.compact.hero.cover-v29 h1{font-size:min(104px,var(--hook-size,142px))}
.slide.compact.hero.cover-v29 .arch-graphic{height:390px}
/* v29 certificate-card row (course/list covers only) */
.cert-cards{display:flex;gap:22px;margin-top:auto;z-index:8;position:relative}
.cert-card{flex:1;min-height:198px;background:#fffdf6;border:3px solid #c9a86a;border-radius:24px;padding:30px 26px 24px;position:relative;overflow:hidden;box-shadow:0 20px 42px rgba(22,19,14,.14);display:flex;flex-direction:column;align-items:flex-start}
.cert-ribbon{position:absolute;top:22px;right:-46px;width:150px;height:34px;transform:rotate(35deg);background:#b42318;box-shadow:0 8px 18px rgba(22,19,14,.18)}
.cert-icon{width:64px;height:64px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;align-items:center;justify-content:center}
.cert-icon .ricon{width:34px;height:34px}
.cert-card b{margin-top:18px;font-size:31px;font-weight:880;line-height:1.12;letter-spacing:-.5px;text-transform:lowercase}
.cert-label{margin-top:auto;padding-top:14px;font-size:19px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase;color:#8a5a18}
.slide.compact .cert-card{min-height:168px;padding:22px 22px 18px}
.slide.compact .cert-card b{font-size:27px}
/* v17 professional inner cards: tint, stripe, icon circle, watermark */
.row{position:relative;overflow:hidden;background:#fff8ec;border-radius:34px;
 padding:28px 38px 28px 52px;box-shadow:0 16px 34px rgba(22,19,14,.09);
 border:2px solid rgba(22,19,14,.07)}
.row::before{content:"";position:absolute;left:0;top:0;bottom:0;width:14px;background:__ACCENT__}
.row.tint0{background:var(--tint0,#fff6e6)}.row.tint1{background:var(--tint1,#eef5ee)}
.row.tint2{background:var(--tint2,#eef3fb)}.row.tint3{background:var(--tint3,#fbf0ee)}
.row .watermark{display:none}
.row .rtext{position:relative;z-index:1}
.row .n{position:relative;z-index:1;flex-shrink:0;width:92px;height:92px;border-radius:50%;
 background:__ACCENT__;color:#fff;display:flex;flex-direction:column;align-items:center;
 justify-content:center;gap:1px;min-width:92px}
.row .n .ricon{width:40px;height:40px}
.row .n span{font-size:19px;font-weight:850;letter-spacing:1px;line-height:1}
.v0 .row{border-top:none}.v0 .row:last-child{border-bottom:none}
.v1 .row,.v1.inner-cream .row{min-height:0}
.v2 .row{border-top:2px solid rgba(22,19,14,.07);flex-direction:column;align-items:flex-start;gap:18px}
.v2 .row .n{width:78px;height:78px;min-width:78px}
.rows.ruled .row{border-bottom:none}
.slide.compact .row{padding:24px 34px 24px 46px}
/* v16: cream dominant, huge heading top, subject bottom corner.
   Decor/badge sits in the opposite bottom corner from the photo. */
.hero.side-left .blob,.hero.side-left .cert,.hero.side-left .sticker-cover,.hero.side-left .bignum{align-self:flex-end}
.hero .foot .count{background:rgba(247,241,227,.9);color:#16130e;padding:10px 22px;border-radius:999px}
/* ---- v0: cream editorial, ruled rows ---- */
.v0{background:#f7f1e3;background:var(--slide-bg,#f7f1e3);color:__INK__}
.v0 .serif,.v0 .foot .arrow{color:__ACCENT__}
.v0 .bignum b{color:__ACCENT__}
.v0 .foot{border-top:3px solid rgba(22,19,14,.85)}
.v0 .row{padding:38px 0;border-top:2px solid rgba(22,19,14,.28)}
.v0 .row:last-child{border-bottom:2px solid rgba(22,19,14,.28)}
/* ---- v1: warm solid cover/CTA, white cards ---- */
.v1{background:#f7f1e3;background:var(--slide-bg,#f7f1e3);color:__INK__}
.v1 .category{color:__INK__}
.v1 h2 .serif{color:__ACCENT__}.v1 .row .n{color:__ACCENT__}
.v1 .serif{color:__ACCENT__}
.v1 .bignum b{color:__ACCENT__}
.v1 .foot{border-top:3px solid rgba(22,19,14,.85)}
.v1 .rows{gap:20px;justify-content:center}
.v1 .row{background:rgba(255,255,255,.96);color:__INK__;border-radius:36px;padding:38px 44px;min-height:210px;align-items:center}
.v1 .row .n{color:__ACCENT__}
.v1 .chip{border-color:#fff;color:#fff}
.v1 .bigstrip b{color:#fff}
.v1 .date-row.hot .when{color:__INK__}
.v1 .cta .kw{background:#f7f1e3;color:__ACCENT__;border:4px solid __ACCENT__}
.v1 .cta .big .serif{color:__ACCENT__}
/* v1 inner slides cream (solid only cover+CTA, maroon not heavy) */
.v1.inner-cream{background:#f7f1e3;background:var(--slide-bg,#f7f1e3);color:__INK__}
.v1.inner-cream .category{color:__INK__}
.v1.inner-cream h2 .serif{color:__ACCENT__}
.v1.inner-cream .row{background:#fff;box-shadow:0 14px 30px rgba(22,19,14,.08)}
.v1.inner-cream .chip{border-color:__ACCENT__;color:__INK__}
.v1.inner-cream .bigstrip b{color:__ACCENT__}
.v1.inner-cream .foot{border-top:3px solid rgba(22,19,14,.85)}
.v1.inner-cream .warning{background:#fff;color:__ACCENT__}
/* ---- v2: light sage, grid cards (photo right like all variants) ---- */
.v2{background:#f7f1e3;background:var(--slide-bg,#f7f1e3);color:__INK__}
.v2 .serif,.v2 .foot .arrow{color:__ACCENT__}
.v2 .bignum b{color:__ACCENT__}
.v2 .foot{border-top:3px solid __ACCENT__}
.v2 .rows{display:grid;grid-template-columns:1fr 1fr;gap:26px;align-content:stretch}
.v2 .row-wide{grid-column:1/-1}
.v2 .row{min-height:0;justify-content:center}
.v2 .row h3{font-size:48px}.v2 .row p{font-size:37px}
.v2 .rows.date-rows{display:flex;flex-direction:column}
.v2 .date-row{background:#fff;border-top:14px solid __ACCENT__;width:100%}
/* v12 compact auto-fit when visual QA finds overlap */
.slide.compact h2{font-size:78px;margin-top:18px}
.slide.compact .rows{margin-top:20px}
.slide.compact .row{padding:20px 0}
.slide.compact .row h3{font-size:42px}
.slide.compact .row p{font-size:32px;margin-top:6px}
.slide.compact .docs{margin-top:18px;padding-top:14px}
.slide.compact .chip{font-size:24px;padding:8px 20px}
.slide.compact .date-row .when{font-size:38px}
.slide.compact .row{min-height:0}
.slide.compact .date-rows .row{min-height:112px;padding:16px 28px}
.slide.compact .saveprompt{font-size:29px;margin-top:12px}
.slide.compact .warning{font-size:27px;padding:12px 20px;margin-top:12px}
/* ---- decoration system ---- */
.dots{display:flex;gap:12px;align-items:center;margin:0 auto}
.dots i{width:14px;height:14px;border-radius:50%;background:currentColor;opacity:.28}
.dots i.on{opacity:1;width:34px;border-radius:999px}
.hero .dots{color:__ACCENT__}
.blob{margin-top:auto;z-index:8;width:430px;min-height:300px;max-height:360px;overflow:hidden;flex-shrink:1;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:40px 48px;border-radius:58% 42% 55% 45%/48% 56% 44% 52%;transform:rotate(-2deg)}
.blob .b-small{font-size:24px;font-weight:800;letter-spacing:4px;text-transform:uppercase;opacity:.85;max-width:100%}
.blob .b-date{font-size:104px;font-weight:900;letter-spacing:-4px;line-height:.98;text-transform:lowercase;margin-top:16px;max-width:100%;overflow-wrap:break-word}
.blob .b-sub{font-family:SerifIt,serif;font-style:italic;font-size:38px;margin-top:16px;line-height:1.15;max-width:100%;overflow-wrap:break-word}
.cert{margin-top:auto;z-index:8;width:460px;background:#fffdf4;color:#16130e;border:3px solid #c9a86a;outline:2px solid #e7d9b8;outline-offset:-16px;padding:52px 56px 44px;transform:rotate(-4deg);box-shadow:0 30px 60px rgba(22,19,14,.22);position:relative}
.cert .c-small{font-size:21px;font-weight:800;letter-spacing:4px;text-transform:uppercase;color:#8a6d3b;text-align:center}
.cert .c-name{font-family:SerifIt,serif;font-style:italic;font-size:76px;text-align:center;margin-top:26px;line-height:1.05}
.cert .c-line{height:3px;background:#c9a86a;margin:30px 30px 24px}
.cert .c-prog{padding:0 96px;font-size:29px;font-weight:750;text-align:center;line-height:1.3;text-transform:lowercase}
.cert .c-note{font-size:24px;text-align:center;opacity:.65;margin-top:16px}
.cert .seal{position:absolute;right:34px;bottom:30px;width:84px;height:84px;border-radius:50%;background:radial-gradient(circle,#e8c877,#b98a2e);color:#fff;display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:900;letter-spacing:.5px;transform:rotate(10deg);box-shadow:0 10px 24px rgba(22,19,14,.25)}
.sticker.sticker-cover{position:relative;top:auto;right:auto;margin-top:auto;align-self:flex-start}
.sticker{position:absolute;z-index:9;top:150px;right:40px;width:196px;height:196px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;transform:rotate(9deg);box-shadow:0 20px 40px rgba(22,19,14,.22);padding:24px}
.sticker b{font-size:52px;font-weight:900;letter-spacing:-2px;line-height:.95}
.sticker span{font-size:22px;font-weight:800;letter-spacing:2px;text-transform:uppercase;margin-top:8px;line-height:1.25}
.scribble{display:block;flex-shrink:0;margin-top:8px;z-index:8;position:relative}
.rows.ruled .row{border-bottom:2px solid rgba(22,19,14,.22);padding-bottom:26px}
.v1 .rows.ruled .row,.v2 .rows.ruled .row{border-bottom:none;box-shadow:inset 0 -3px 0 rgba(22,19,14,.14),0 14px 30px rgba(22,19,14,.08)}
.hero .eyebrow{margin-top:40px}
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
/* v17 overrides win over variant whites */
.slide .row.tint0{background:var(--tint0,#fff6e6)}.slide .row.tint1{background:var(--tint1,#eef5ee)}
.slide .row.tint2{background:var(--tint2,#eef3fb)}.slide .row.tint3{background:var(--tint3,#fbf0ee)}
.slide .row .n{background:__ACCENT__;color:#fff}
.slide .rows.ruled .row{border-bottom:none}
/* v18: card text never clipped by stripe/icon. Final overrides win
   over variant/compact padding resets (compact padding:20px 0 was
   zeroing left padding, clipping first letters). */
.slide .row{padding:30px 40px 30px 76px}
.slide.compact .row{padding:20px 34px 20px 76px}
.slide .date-rows .row,.slide.compact .date-rows .row{padding-left:76px}
.slide .row .n{margin-left:0}
.slide .row .rtext{margin-left:6px;min-width:0}
.slide.v2 .row{flex-direction:column;align-items:flex-start;gap:16px}
.slide.v2 .row .rtext{margin-left:0}
.slide.v2 .row-wide{flex-direction:row;align-items:center}
/* v30 inner slides: big question title, one idea, big stat band,
   max 3 short rows, low text (details in caption) */
.slide.inner-v30 h2{font-size:104px;max-width:800px;line-height:.96}
.slide.inner-v30 .rows{margin-top:26px;gap:20px;justify-content:flex-start}
.slide.inner-v30 .row h3{font-size:50px}
.slide.inner-v30 .row p{font-size:37px;line-height:1.32}
.stat-band{width:790px;margin-top:30px;z-index:8;display:flex;align-items:center;gap:30px;background:__ACCENT__;color:#fff;border-radius:36px;padding:30px 44px;box-shadow:0 22px 44px rgba(22,19,14,.18)}
.stat-band b{font-size:104px;font-weight:900;letter-spacing:-4px;line-height:.92;white-space:nowrap}
.stat-band b.stat-long{font-size:72px;letter-spacing:-2px}
.stat-band span{font-size:34px;font-weight:750;line-height:1.25;text-transform:lowercase}
.stat-band .stat-note{margin-left:auto;font-family:SerifIt,serif;font-style:italic;font-size:34px;opacity:.92;text-align:right}
.slide.inner-v30 .docs{margin-top:22px}
.slide.compact.inner-v30 h2{font-size:84px}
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


def head(i, n, variant, category="", inner=False):
    # v14 permanent: handle LEFT corner (no background), transparent
    # logo RIGHT corner directly, larger, NO cream badge/background.
    # Dark/maroon slides (v1 cover+CTA) use the white logo; light
    # slides (v0/v2 and v1 cream inner slides) use the navy logo.
    dark = False  # v16 cream dominant every slide
    logo_file = "insurab-logo-white.png" if dark else "insurab-logo.png"
    logo = file_url(os.path.join(ASSETS, logo_file))
    cls = "logo logo-white" if dark else "logo"
    cat = f'<div class="category">{esc(category)}</div>' if category else ""
    return (f'<div class="head"><span class="handle">@opportunities.arena</span>'
            f'<div class="head-right">'
            f'<img class="{cls}" src="{logo}" alt="Insurab">{cat}</div></div>')


def foot(left, i=0, n=0):
    count = f"{i:02d} / {n:02d}" if i else ""
    # last slide: closing mark, no forward arrow
    mark = ('<span class="close-mark">&#9632;</span>' if i == n
            else '<span class="arrow">&#10230;</span>')
    dots = "".join(f'<i class="{"on" if k == i else ""}"></i>'
                   for k in range(1, n + 1)) if n else ""
    return (f'<div class="foot"><span>{esc(left)}</span>'
            f'<span class="dots">{dots}</span>'
            f'<span class="count">{count}{mark}</span></div>')


def _hook_tokens(text):
    """Words with [[highlight]] state preserved across line breaks."""
    tokens = []
    for marked, chunk in re.findall(r"\[\[(.+?)\]\]|([^\[\]]+)", text or ""):
        phrase = marked or chunk
        numeric = bool(re.search(r"[€$£¥\d]", phrase))
        for word in phrase.split():
            if tokens and re.fullmatch(r"[.,:;!?]+", word):
                prev, was_marked, prev_numeric = tokens[-1]
                tokens[-1] = (prev + word, was_marked, prev_numeric)
            else:
                tokens.append((word, bool(marked), numeric))
    return tokens


def _hook_width(text):
    """Approximate Inter ExtraBold advance width, in ems."""
    widths = {" ": .27, "i": .27, "l": .27, "j": .27, "f": .36,
              "t": .36, "r": .36, "m": .84, "w": .82, ".": .30,
              ",": .30, ":": .32, ";": .32, "-": .36, "'": .25,
              "€": .62, "$": .58, "£": .58, "¥": .62}
    return sum(widths.get(ch, .58 if ch.isdigit() else
                          .68 if ch.isupper() else .52)
               for ch in text.lower())


def hook_lines(text):
    """Balance a cover hook into three deliberate lines.

    Chooses word breaks by estimated rendered width, with penalties
    for weak line endings and splitting a [[highlighted phrase]], so
    hooks do not fall into an awkward browser-chosen two-line wrap.
    Hooks with fewer than three words keep one word per line.
    """
    tokens = _hook_tokens(clean(text).lower())
    if len(tokens) <= 3:
        return [[token] for token in tokens]
    plain = [word for word, _, _ in tokens]
    total = _hook_width(" ".join(plain))
    target = total / 3
    weak_end = {"a", "an", "the", "in", "on", "at", "for", "with",
                "to", "of", "and", "or", "your"}
    weak_start = {"a", "an", "the", "and", "or"}
    best = None
    for first in range(1, len(tokens) - 1):
        for second in range(first + 1, len(tokens)):
            groups = [tokens[:first], tokens[first:second], tokens[second:]]
            lines = [" ".join(word for word, _, _ in group) for group in groups]
            widths = [_hook_width(line) for line in lines]
            score = sum((width - target) ** 2 for width in widths)
            score += max(0, max(widths) - target) ** 2 * 1.6
            for group, line in zip(groups, lines):
                words = [re.sub(r"[^a-z0-9€$£¥]", "", word)
                         for word, _, _ in group]
                if words[-1] in weak_end:
                    score += 1.15
                if words[0] in weak_start:
                    score += .65
                if len(group) == 1 and len(words[0]) <= 3:
                    score += 1.4
                if line.endswith((".", ":")):
                    score -= .35
            # Keep a highlighted phrase together when balance allows.
            for cut in (first, second):
                if tokens[cut - 1][1] and tokens[cut][1]:
                    score += 2.2
            if best is None or score < best[0]:
                best = (score, groups)
    return best[1]


def hook_plain_lines(text):
    return [" ".join(word for word, _, _ in line) for line in hook_lines(text)]


def hook_font_size(text, base=118, width=900):
    """Auto-fit the longest balanced line inside its column.

    _hook_width underestimates real Inter ExtraBold by ~10% (the
    Chinese Government arch cover measured 673px where the estimate
    predicted ~613px), and each [[highlighted]] word adds 28px of
    .mark padding the estimate ignores. Apply a 1.07 safety factor
    and reserve the highlight padding; the measured JS hook-autofit
    in the renderers is the final backstop."""
    groups = hook_lines(text)
    if not groups:
        return base
    best = base
    for group in groups:
        line = " ".join(word for word, _, _ in group)
        marked = sum(1 for _, is_marked, _ in group if is_marked)
        effective = max(1, _hook_width(line) * 1.07 - .02 * len(line))
        usable = max(200, width - 28 * marked)
        best = min(best, int(usable / effective))
    return max(56, min(base, best))


# Measured backstop: shrink --hook-size until every nowrap hook line
# fits its column (arch 640px / classic 952px). Runs before visual
# QA so a slightly-too-wide estimate never blocks the preview.
HOOK_AUTOFIT_JS = """() => {
  document.querySelectorAll('h1').forEach(h1 => {
    let size = parseFloat(getComputedStyle(h1).fontSize);
    for (let step = 0; step < 12; step++) {
      let ratio = 1;
      h1.querySelectorAll('.hook-line').forEach(line => {
        if (line.scrollWidth > line.clientWidth + 2)
          ratio = Math.min(ratio, line.clientWidth / line.scrollWidth);
      });
      if (ratio >= 1 || size <= 48) break;
      size = Math.max(48, Math.floor(size * ratio) - 1);
      h1.style.setProperty('--hook-size', size + 'px');
      h1.dataset.hookAutofit = size;
    }
  });
}"""


def balanced_hook_html(text, mark_numeric_only=False):
    """Three block lines; [[...]] stays highlighted on its own line."""
    rendered = []
    for line in hook_lines(text):
        parts = []
        for word, marked, numeric in line:
            if marked:
                cls = "mark" if (not mark_numeric_only or numeric) else "serif"
                parts.append(f'<span class="{cls}">{esc(word)}</span>')
            else:
                parts.append(esc(word))
        rendered.append('<span class="hook-line">' + " ".join(parts) + "</span>")
    return "".join(rendered)


def hook_html(content, country):
    hook = content["slides"][0]
    eng = hook.get("hook") or {}
    text = eng.get("text") or clean(hook.get("pill", "study abroad"))
    return balanced_hook_html(text.lower())


def _wrap(variant, inner):
    return inner  # v9: text left 55% every variant, photo right 45%


def scribble_svg():
    return ('<svg class="scribble" width="360" height="26" viewBox="0 0 360 26">'
            '<path d="M4 16 C 70 4, 130 24, 195 12 S 320 6, 356 14" '
            'fill="none" stroke="__ACCENT__" stroke-width="7" '
            'stroke-linecap="round"/></svg>')


def foot_left_for(deadline, cover=False):
    """Footer never repeats a non-deadline ('deadline none; all 10
    courses are self-paced' on every slide)."""
    d = clean(deadline)
    if d and d.upper() not in ("OPEN NOW", "SELF-PACED", "NO DEADLINE",
                               "NOT ANNOUNCED") \
            and not d.lower().startswith("none"):
        return f"deadline {d.lower()}"
    if cover and d.upper() in ("SELF-PACED", "NO DEADLINE"):
        return "self-paced · no deadline"
    return "insurab.com"

def _clamp_words(text, n):
    t = clean(text)
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(" ,;·-")

def blob_html(hook):
    """Blob text is clamped to fit: a long deadline sentence must
    never overflow the blob over the subline/footer."""
    date = clean(hook.get("date", ""))
    m = re.match(r"(\d{1,2} \w{3})\s*(\d{4})?", date)
    big_obj = hook.get("big") or {}
    if clean(hook.get("date_label", "")).lower() == "deadlines":
        small, big = "deadlines", date.lower()
        sub = _clamp_words(f"{big_obj.get('value','')} "
                           f"{big_obj.get('label','')}".strip(), 30)
    elif m:
        small, big = "applications close", m.group(1).lower()
        typ = clean(hook.get("pill", "")).split("·")[-1].strip().lower()
        sub = _clamp_words((typ + " " + (m.group(2) or "")).strip(), 30)
    elif date.upper() in ("SELF-PACED", "NO DEADLINE") or \
            date.lower().startswith("none"):
        small, big = "start anytime", "self-paced"
        sub = _clamp_words(f"{big_obj.get('value','')} "
                           f"{big_obj.get('label','')}".strip()
                           or clean(hook.get("pill", "")), 30)
    else:
        small = "applications"
        big = date.lower() if 0 < len(date) <= 14 else "open now"
        sub = _clamp_words(clean(hook.get("pill", "")), 30)
    fs = 48 if len(big) >= 10 else 60 if len(big) >= 8 else \
        72 if len(big) >= 6 else 84
    return (f'<div class="blob"><div class="b-small">{esc(small)}</div>'
            f'<div class="b-date" style="font-size:{fs}px">{esc(big)}.</div>'
            f'<div class="b-sub">{esc(sub)}</div></div>')


def cert_html(hook):
    prog = clean(hook.get("pill", "")).split("·")[0].strip()
    return ('<div class="cert"><div class="c-small">certificate</div>'
            '<div class="c-name">Your Name</div><div class="c-line"></div>'
            f'<div class="c-prog">{esc(prog.lower())}</div>'
            '<div class="c-note">imagine your name here</div>'
            '<div class="seal">INSURAB</div></div>')


def sticker_html(big, side=None):
    if not big:
        return ""
    # v13: cover badge is static on the TEXT side, never over the
    # photo, and replaces the big number (no duplicate fact)
    val = big.get("value", "")
    fs = 34 if len(val) > 7 else 42 if len(val) > 5 else 52
    return (f'<div class="sticker sticker-cover"><b style="font-size:{fs}px">{esc(val)}</b>'
            f'<span>{esc(big.get("label",""))}</span></div>')


# ---------- v19 flag + confetti cover decor (offline, no emoji) ----------
def _stripes(*colors):
    h = 80 / len(colors)
    return "".join(f'<rect x="0" y="{i*h:.1f}" width="120" height="{h+1:.1f}" fill="{c}"/>'
                   for i, c in enumerate(colors))
def _vstripes(*colors):
    w = 120 / len(colors)
    return "".join(f'<rect x="{i*w:.1f}" y="0" width="{w+1:.1f}" height="80" fill="{c}"/>'
                   for i, c in enumerate(colors))
FLAGS = {
 "japan": ("JP", '<rect width="120" height="80" fill="#fff"/><circle cx="60" cy="40" r="17" fill="#bc002d"/>'),
 "usa": ("US", _stripes("#b22234","#fff","#b22234","#fff","#b22234","#fff","#b22234")
         + '<rect width="52" height="38" fill="#3c3b6e"/>'
         + "".join(f'<circle cx="{8+x*11}" cy="{8+y*10}" r="2.4" fill="#fff"/>' for y in range(3) for x in range(4))),
 "united states": None, "america": None,
 "uk": ("GB", '<rect width="120" height="80" fill="#012169"/><path d="M0 0L120 80M120 0L0 80" stroke="#fff" stroke-width="15"/><path d="M0 0L120 80M120 0L0 80" stroke="#C8102E" stroke-width="6"/><path d="M60 0V80M0 40H120" stroke="#fff" stroke-width="25"/><path d="M60 0V80M0 40H120" stroke="#C8102E" stroke-width="15"/>'),
 "canada": ("CA", _vstripes("#d80621","#fff","#d80621") + '<path d="M60 18l5 12 10-4-6 10 9 3-11 6 2 12-9-7-9 7 2-12-11-6 9-3-6-10 10 4z" fill="#d80621"/>'),
 "germany": ("DE", _stripes("#000","#dd0000","#ffcc00")),
 "france": ("FR", _vstripes("#0055a4","#fff","#ef4135")),
 "qatar": ("QA", '<rect width="120" height="80" fill="#fff"/><path d="M34 0h86v80H34l14-8-14-8 14-8-14-8 14-8-14-8 14-8-14-8 14-8z" fill="#8a1538"/>'),
 "korea": ("KR", '<rect width="120" height="80" fill="#fff"/><path d="M60 22a18 18 0 0 1 0 36 9 9 0 0 1 0-18 9 9 0 0 0 0-18z" fill="#cd2e3a"/><path d="M60 58a18 18 0 0 1 0-36 9 9 0 0 1 0 18 9 9 0 0 0 0 18z" fill="#0047a0"/>'),
 "south korea": None,
 "china": ("CN", '<rect width="120" height="80" fill="#de2910"/><path d="M24 12l3 9h9l-7 6 3 9-8-6-8 6 3-9-7-6h9z" fill="#ffde00"/>'),
 "australia": ("AU", '<rect width="120" height="80" fill="#00247d"/><circle cx="30" cy="58" r="6" fill="#fff"/><circle cx="88" cy="22" r="4" fill="#fff"/><circle cx="98" cy="42" r="4" fill="#fff"/><circle cx="84" cy="60" r="4" fill="#fff"/>'),
 "turkey": ("TR", '<rect width="120" height="80" fill="#e30a17"/><circle cx="48" cy="40" r="20" fill="#fff"/><circle cx="54" cy="40" r="16" fill="#e30a17"/><path d="M82 30l3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1z" fill="#fff"/>'),
 "malaysia": ("MY", _stripes("#cc0001","#fff","#cc0001","#fff","#cc0001","#fff","#cc0001") + '<rect width="56" height="40" fill="#010066"/><circle cx="22" cy="20" r="10" fill="#fc0"/><circle cx="26" cy="20" r="9" fill="#010066"/>'),
 "europe": ("EU", '<rect width="120" height="80" fill="#003399"/>' + "".join(
    f'<circle cx="{60+24*__import__("math").cos(a)}" cy="{40+24*__import__("math").sin(a)}" r="3.4" fill="#ffcc00"/>'
    for a in [i*0.524 for i in range(12)])),
 "uae": ("AE", _stripes("#00732f","#fff","#000") + '<rect width="34" height="80" fill="#ff0000"/>'),
 "saudi arabia": ("SA", '<rect width="120" height="80" fill="#165d31"/><rect x="22" y="34" width="76" height="7" rx="3" fill="#fff"/><rect x="34" y="50" width="52" height="4" rx="2" fill="#fff"/>'),
 "netherlands": ("NL", _stripes("#ae1c28","#fff","#21468b")),
 "italy": ("IT", _vstripes("#009246","#fff","#ce2b37")),
 "spain": ("ES", _stripes("#aa151b","#f1bf00","#f1bf00","#aa151b")),
 "sweden": ("SE", '<rect width="120" height="80" fill="#006aa7"/><path d="M34 0v80M0 40h120" stroke="#fecc00" stroke-width="15"/>'),
 "norway": ("NO", '<rect width="120" height="80" fill="#ba0c2f"/><path d="M34 0v80M0 40h120" stroke="#fff" stroke-width="22"/><path d="M34 0v80M0 40h120" stroke="#00205b" stroke-width="11"/>'),
 "finland": ("FI", '<rect width="120" height="80" fill="#fff"/><path d="M34 0v80M0 40h120" stroke="#002f6c" stroke-width="15"/>'),
 "denmark": ("DK", '<rect width="120" height="80" fill="#c8102e"/><path d="M34 0v80M0 40h120" stroke="#fff" stroke-width="13"/>'),
 "ireland": ("IE", _vstripes("#169b62","#fff","#ff883e")),
 "new zealand": ("NZ", '<rect width="120" height="80" fill="#00247d"/><circle cx="88" cy="24" r="4" fill="#cc142b"/><circle cx="98" cy="44" r="4" fill="#cc142b"/><circle cx="84" cy="62" r="4" fill="#cc142b"/>'),
 "singapore": ("SG", _stripes("#ef3340","#fff") + '<circle cx="26" cy="20" r="11" fill="#fff"/><circle cx="31" cy="20" r="10" fill="#ef3340"/>'),
 "hungary": ("HU", _stripes("#ce2939","#fff","#477050")),
 "poland": ("PL", _stripes("#fff","#dc143c")),
 "switzerland": ("CH", '<rect width="120" height="80" fill="#da291c"/><path d="M52 18h16v14h14v16H68v14H52V48H38V32h14z" fill="#fff"/>'),
 "austria": ("AT", _stripes("#ed2939","#fff","#ed2939")),
 "belgium": ("BE", _vstripes("#000","#fdda24","#ef3340")),
}
FLAGS["united states"] = FLAGS["usa"]; FLAGS["america"] = FLAGS["usa"]
FLAGS["south korea"] = FLAGS["korea"]

def flag_html(country, big=False):
    """Offline SVG flag in a circle badge (no emoji, no flagcdn).
    Unknown country -> no flag, never a wrong one."""
    entry = FLAGS.get((country or "").strip().lower())
    if not entry:
        return ""
    code, inner = entry
    svg = (f'<svg viewBox="0 0 120 80" preserveAspectRatio="xMidYMid meet" '
           f'role="img" aria-label="{esc(country)} flag">{inner}</svg>')
    if big:
        return (f'<div class="flag-wrap"><div class="flag-big">{svg}</div>'
                f'<div class="flag-name">{esc(country.lower())}'
                f'<span>study there.</span></div></div>')
    return f'<span class="flag-badge" title="{esc(country)}">{svg}</span>'

def confetti_html(seed=""):
    """More decoration: confetti dots/rings/bars/triangles sprinkled
    deterministically, accent + gold, behind text (z-index 2)."""
    rng = int(hashlib.sha256((seed or "insurab").encode()).hexdigest(), 16)
    shapes = []
    kinds = ["dot", "ring", "bar", "tri", "dot", "ring"]
    for k in range(8):
        rng = (rng * 1103515245 + 12345) % (2 ** 31)
        x, y = rng % 92 + 2, (rng >> 7) % 88 + 4
        size = 14 + (rng >> 13) % 26
        kind = kinds[k % len(kinds)]
        color = "__ACCENT__" if k % 2 else "#ffd23f"
        style = f"left:{x}%;top:{y}%;width:{size}px;height:{size}px;opacity:.32;"
        if kind == "ring":
            style += f"border-color:{color}"
        elif kind == "tri":
            style += f"border-bottom-color:{color}"
        else:
            style += f"background:{color}"
        if kind == "bar":
            style += f"width:{size * 2}px"
        shapes.append(f'<i class="{kind}" style="{style}"></i>')
    return '<div class="confetti">' + "".join(shapes) + "</div>"

def eyebrow_html(hook, country=""):
    """Programme pill + small flag circle (flag sometimes big via
    decor=3; small flag rides the eyebrow when country is known)."""
    pill = f'<div class="eyebrow">{esc(clean(hook.get("pill", "")))}</div>'
    flag = flag_html(country)
    return f'<div class="eyebrow-row">{pill}{flag}</div>' if flag else pill


def cover_slide(f, content, i, n, graphic, country, variant, side="right", decor=0, cover_variant=0):
    hook = content["slides"][0]
    title = hook_html(content, country)
    sub = clean(hook.get("sub", ""))
    big = hook.get("big") or {}
    big_cls = "bignum big-long" if len(clean(big.get("value", ""))) > 3 else "bignum"
    bignum = (f'<div class="{big_cls}"><b>{esc(big.get("value",""))}</b>'
              f'<span>{esc(big.get("label",""))}</span></div>') if big else ""
    img = graphic or ""
    # v11: heading top corner, half page clear photo/decor, low text.
    # Decor replaces the big-number block so cover is not text everywhere.
    decor_html = ""
    if decor == 0:
        decor_html, bignum = blob_html(hook), ""
    elif decor == 1:
        decor_html, bignum = cert_html(hook), ""
    elif decor == 2:
        decor_html, bignum = sticker_html(big, side), ""
    elif decor == 3:  # v19 flag sometimes, big circle + country
        decor_html, bignum = flag_html(country, big=True) or sticker_html(big, side), ""
    # v29 arch + certificate cards are a rotating variant only
    # (cover_variant 0, roughly 1 in 3), not every opportunity.
    cert_cards = certificate_cards_html(f) if cover_variant == 0 else ""
    if cert_cards:
        decor_html, bignum = cert_cards, ""
    deadline = clean(hook.get("date", ""))
    foot_left = foot_left_for(deadline, cover=True)
    warning = (f'<div class="warning">{esc(clean(hook.get("warning","")))}</div>'
               if hook.get("warning") else "")
    hook_text = (hook.get("hook") or {}).get("text") or hook.get("pill", "")
    lines = hook_plain_lines(hook_text)
    plain_len = len(clean(re.sub(r"<[^>]+>", "", title)))
    h1_class = "hook-xlong" if plain_len > 46 else \
        "hook-long" if plain_len > 34 else ""
    inner = f"""{head(i, n, variant, "")}
{eyebrow_html(hook, country)}
<h1 class="{h1_class}" data-hook-lines="{len(lines)}" style="--hook-size:{hook_font_size(hook_text, base=142, width=620) if cover_variant == 0 else hook_font_size(hook_text)}px">{title}</h1>
<div class="sub">{subline_mix_html(sub) if cover_variant == 0 else esc(sub)}</div>{scribble_svg()}{warning}{decor_html}{bignum}
{foot(foot_left, i, n)}"""
    cover_cls = "cover-v29 arch-variant-0" if cover_variant == 0 else "cover-classic"
    return (f'<section class="slide hero {cover_cls} side-{side} v{variant}" data-cover-variant="{cover_variant}">'
            f'{confetti_html(f.get("Title",""))}{img}{_wrap(variant, inner)}</section>')


_ROW_ICONS = [
    (r"credential|certificate|certification|badge|diploma", "M12 3l2.4 4.9 5.4.8-3.9 3.8.9 5.4L12 15.4 7.2 17.9l.9-5.4L4.2 8.7l5.4-.8z"),  # award
    (r"^not covered|not covered:|not eligible|excluded", "M6 6l12 12M18 6L6 18"),  # x only explicit
    (r"open to learners|open online|anyone online|international learners", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M3 12h18M12 3c2.5 2.6 3.8 5.7 3.8 9S14.5 18.4 12 21c-2.5-2.6-3.8-5.7-3.8-9S9.5 5.6 12 3z"),
    (r"level|beginner|intermediate|advanced", "M5 20V10M12 20V4M19 20v-8"),
    (r"how to join|start here|sign-up|sign up|register", "M5 12h13M13 6l6 6-6 6"),
    (r"trusted providers|providers include", "M3 21h18M5 21V9l7-5 7 5v12M10 21v-6h4v6"),
    (r"travel|flight|airfare|plane|ticket", "M2 12l20-7-6 7 6 7z M8 12h8"),  # plane-ish
    (r"housing|accommodation|room|rent|dorm", "M4 11l8-7 8 7M6 10v10h12V10"),  # house
    (r"stipend|allowance|salary|money|grant|tuition|fee|funding|waiver|scholarship|award|€|\$|£|¥",
     "M12 3v18M16 6c-.8-1.2-2.2-2-4-2-2.4 0-4 1.3-4 3.2C8 11.5 16 10 16 14.3 16 16.4 14.2 18 12 18c-1.9 0-3.4-.9-4.2-2.3"),
    (r"degree|bachelor|master|phd|study|student|enrol|university|academic",
     "M2 9l10-5 10 5-10 5z M6 11v5c0 1.7 2.7 3 6 3s6-1.3 6-3v-5"),
    (r"research|lab|field|science|marine|ocean", "M10 3h4M11 3v6l-5 9a2 2 0 0 0 1.8 3h8.4A2 2 0 0 0 18 18l-5-9V3"),
    (r"international|national|countries|global|citizen", "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M3 12h18M12 3c2.5 2.6 3.8 5.7 3.8 9S14.5 18.4 12 21c-2.5-2.6-3.8-5.7-3.8-9S9.5 5.6 12 3z"),
    (r"document|transcript|cv|essay|letter|application", "M7 3h7l4 4v14H7z M14 3v4h4M10 12h5M10 16h5"),
]
def row_icon(text):
    """v17 emoji-free inline SVG icon per row type."""
    t = text.lower()
    for pat, path in _ROW_ICONS:
        if re.search(pat, t):
            return (f'<svg class="ricon" viewBox="0 0 24 24" fill="none" '
                    f'stroke="currentColor" stroke-width="1.9" '
                    f'stroke-linecap="round" stroke-linejoin="round">'
                    f'<path d="{path}"/></svg>')
    return ('<svg class="ricon" viewBox="0 0 24 24" fill="none" '
            'stroke="currentColor" stroke-width="2.2" stroke-linecap="round" '
            'stroke-linejoin="round"><path d="M4 12.5l5 5L20 6.5"/></svg>')



def short_desc(text, words=13):
    """Low-text inner rows: first complete clause, never cut mid-phrase.
    Full detail stays in caption/article."""
    t=clean(text)
    if len(t.split())<=words: return t
    clause=re.split(r"(?<=[.!?])\s+|;\s+|\s+—\s+",t)[0].strip()
    if 4<=len(clause.split())<=words:
        return clause if clause.endswith((".", "!", "?")) else clause+"."
    return t  # verified line kept whole rather than truncated

def select_inner_rows(rows, limit=3):
    """One idea per slide: max 3 rows, not-covered always kept."""
    rows=list(rows or [])
    if len(rows)<=limit: return rows
    keep=rows[:limit]
    nc=[r for r in rows if "not covered" in clean(r.get("b","")).lower()]
    if nc and nc[0] not in keep: keep[-1]=nc[0]
    return keep

def stat_band_html(s, note=""):
    big=s.get("big") or {}
    value=clean(str(big.get("value",""))); label=clean(str(big.get("label","")))
    # v30: different stat per inner slide, all from verified rows
    if s.get("kind")=="eligibility":
        docs=s.get("documents") or []
        if docs: value, label = str(len(docs)), "documents to prepare"
        else:
            verb="join" if "join" in clean(s.get("accent","")).lower() else "apply"
            value, label = str(len(s.get("rows",[]))), f"checks before you {verb}"
    elif s.get("kind")=="dates":
        rows=s.get("rows",[])
        dl=next((r for r in rows if "deadline" in clean(r.get("b","")).lower()), rows[0] if rows else {})
        m=re.search(r"\d{1,2} [A-Z][a-z]{2} 20\d{2}", clean(dl.get("s","")))
        if m: value, label = m.group(0), clean(s.get("stat_label") or dl.get("b","deadline")).lower()
        elif rows: value, label = "anytime", "self-paced, no deadline"
    if not value: return ""
    cls="stat-long" if len(value)>9 else ""
    return (f'<div class="stat-band"><b class="{cls}">{esc(value)}</b>'
            f'<span>{esc(label)}</span>'
            + (f'<div class="stat-note">{esc(note)}</div>' if note else "")
            + '</div>')

def inner_title_html(s):
    plain=clean(s.get("plain","")).lower(); accent=clean(s.get("accent","")).lower()
    return f'<h2>{esc(plain)} <span class="serif">{esc(accent)}</span></h2>{scribble_svg()}'

def rows_slide(s, i, n, deadline, variant, graphic=None, side="right", mini=""):
    plain = clean(s.get("plain", "")).lower()
    accent = clean(s.get("accent", "")).lower()
    body = ""
    rows_list = select_inner_rows(s.get("rows", []))
    for idx, r in enumerate(rows_list):  # every row, incl. not-covered
        desc = short_desc(r.get("s", ""))
        wide = " row-wide" if variant == 2 and len(rows_list) == 3 and idx == 2 else ""
        num = esc(clean(r.get("n", "")) or f"{idx+1:02d}")
        body += (f'<div class="row tint{idx % 4}{wide}">'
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
    strip = stat_band_html(s, "details in caption") if s.get("kind")=="funding" else stat_band_html(s)
    inner = f"""{head(i, n, variant, s.get("tag", ""), inner=True)}
{inner_title_html(s)}{strip}
<div class="rows ruled{" has-docs" if docs else ""}">{body}</div>{docs}
{foot(foot_left_for(deadline), i, n)}"""
    cls = f"slide inner-v30 v{variant}" + (" inner-cream" if variant == 1 else "")
    return f'<section class="{cls}">{mini}{inner}</section>'


def dates_slide(s, i, n, deadline, variant, graphic=None, side="right", mini=""):
    body = ""
    for idx, r in enumerate(select_inner_rows(s.get("rows", []))):
        hot = "hot" if r.get("tag", ["", ""])[1].lower() == "deadline" else ""
        body += (f'<div class="row date-row tint{idx % 4} {hot}"><div>'
                 f'<div class="dlabel">{esc(clean(r.get("b", "")))}</div>'
                 f'<div class="when">{esc(clean(r.get("s", "")))}</div>'
                 + (f'<div class="dnote">{esc(clean(r["note"]))}</div>'
                    if r.get("note") else "")
                 + f'</div></div>')
    save = (f'<div class="saveprompt">{esc(s["save"])}</div>'
            if s.get("save") else "")
    if s.get("warning"):
        save = f'<div class="warning">{esc(clean(s["warning"]))}</div>' + save
    inner = f"""{head(i, n, variant, s.get("tag", "Deadlines"), inner=True)}
{inner_title_html(s)}{stat_band_html(s, "save this")}
<div class="rows date-rows ruled">{body}</div>{save}
{foot(foot_left_for(deadline), i, n)}"""
    cls = f"slide inner-v30 v{variant}" + (" inner-cream" if variant == 1 else "")
    return f'<section class="{cls}">{mini}{inner}</section>'


def cta_slide(s, i, n, graphic, variant, side="right"):
    kw = clean(s.get("keyword", "INSURAB")).upper()
    path = clean(s.get("path", ""))
    img = graphic or ""
    kw_size = 70 if len(kw) > 9 else 82 if len(kw) > 6 else 92
    inner = f"""{head(i, n, variant, "")}
<div class="eyebrow">{esc(clean(s.get("cta_eyebrow", "get the link")))}</div>
<div class="big">{esc(clean(s.get("cta_heading", "comment")))} <span class="serif">below.</span></div>{scribble_svg()}
<div class="kw" style="font-size:{kw_size}px">&ldquo;{esc(kw)}&rdquo;</div>
<div class="cta-card"><p>We will send you the link.</p>
<div class="path">insurab.com{esc(path)}</div>
<div class="cta-save">save this post &#8599;</div></div>
{foot("insurab.com", i, n)}"""
    return (f'<section class="slide hero cta side-{side} v{variant}">'
            f'<div class="cta-shape"></div><div class="cta-ring"></div>'
            f'{confetti_html(kw)}{img}{_wrap(variant, inner)}</section>')


def render_visual_carousel(f, content, outdir, country="", url=""):
    os.makedirs(outdir, exist_ok=True)
    variant = variant_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    # v27: new curated palette per opportunity; slight variation
    # on every slide, cream/handle/logo brand stays consistent.
    palette = palette_for(url or f.get("ArticleUrl", ""), f.get("Title", ""), "carousel")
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
    f["_variant"] = variant
    cover_variant = cover_variant_for(url or f.get("ArticleUrl", ""), f.get("Title", ""), "carousel")
    f["_cover_variant"] = cover_variant
    cover_graphic = designed_graphic_html(kind, "right" if cover_variant == 0 else side, country, arch=(cover_variant == 0))
    cta_graphic = designed_graphic_html(kind, cta_side, country, cta=True, label="GET THE LINK")
    print(f"carousel v29 cover_variant={cover_variant} arch-graphic={kind} palette={palette['name']} slide_accents={slide_accents(palette)} decor={decor} variant={variant} accent={accent} highlight={hl} graphic_side={side} cta_side={cta_side} people_photos=none")
    slides = content["slides"]
    n = len(slides)
    deadline = clean(slides[0].get("date", ""))
    sections = []
    for i, s in enumerate(slides, 1):
        if s["type"] == "hook":
            sections.append(cover_slide(f, content, i, n, cover_graphic,
                                        country, variant, side, decor,
                                        cover_variant))
        elif s["type"] == "dates":
            sections.append(dates_slide(s, i, n, deadline, variant,
                                        mini=mini_graphic_html(kind, "dates", country)))
        elif s["type"] == "cta":
            sections.append(cta_slide(s, i, n, cta_graphic, variant, cta_side))
        else:
            ctx = "eligibility" if i == 3 else "benefits"
            sections.append(rows_slide(s, i, n, deadline, variant,
                                       mini=mini_graphic_html(kind, ctx, country)))
    css = (CSS.replace("__FONTS__", file_url(os.path.join(ASSETS, "fonts")))
              .replace("__CREAM__", CREAM).replace("__INK__", INK)
              .replace("__HL__", "var(--hl)").replace("__ACCENT__", "var(--accent)"))
    body_html = "".join(apply_palette_to_section(sec, palette, idx)
                        for idx, sec in enumerate(sections))
    html = (f"<!doctype html><html><head><meta charset='utf-8'>"
            f"<style>{css}</style></head><body>{body_html}</body></html>")
    html_path = os.path.join(outdir, "carousel-v16.html")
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
        # v12 visual overlap QA: measure real boxes; auto-compact a
        # slide once, then record any remaining overlap as QA FAIL.
        overlap_js = """() => {
          const pairs = [['.rows','.docs'],['.docs','.foot'],
            ['.rows','.foot'],['.head','h1'],['.head','h2'],
            ['.head','.eyebrow'],['h2','.rows'],['.saveprompt','.foot'],
            ['.warning','.foot'],['.bigstrip','.foot'],
            ['.blob','.sub'],['.blob','.foot'],['.blob','h1'],
            ['.cert','.sub'],['.cert','.foot'],
            ['.sticker-cover','.sub'],['.sticker-cover','.foot'],['.cert-cards','.sub'],['.cert-cards','.foot'],['.cert-cards','.arch-graphic'],['.arch-graphic','h1'],['.arch-graphic','.sub'],['.arch-graphic','.eyebrow'],['.arch-graphic','.head'],['.designed-graphic','.sub'],['.designed-graphic','h1'],['.designed-graphic','.foot'],['.designed-graphic','.blob'],['.designed-graphic','.cert'],['.designed-graphic','.sticker-cover'],['.designed-graphic','p'],['.designed-graphic','.path'],['.designed-graphic','.kw'],['.designed-graphic','.big'],['.designed-graphic','.cta-card'],['.cta-card','.foot'],['.kw','.cta-card'],['.mini-graphic','h2'],['.mini-graphic','.rows'],['.mini-graphic','.head'],['.mini-graphic','.foot'],['.mini-graphic','.docs'],['.stat-band','.rows'],['.stat-band','.foot'],['h2','.stat-band'],['.mini-graphic','.stat-band']];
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
              sl.querySelectorAll('.docs,.foot,.saveprompt,.warning,.bigstrip').forEach(el => {
                const rb = el.getBoundingClientRect();
                const ox = Math.min(rr.right, rb.right) - Math.max(rr.left, rb.left);
                const oy = Math.min(rr.bottom, rb.bottom) - Math.max(rr.top, rb.top);
                if (ox > 4 && oy > 4) bad.push(`slide${i+1}:row/${el.className}`);
              });
              if (rw.scrollHeight > rw.clientHeight + 4)
                bad.push(`slide${i+1}:row-content-overflow`);
              // v18: heading/body first letters clear of stripe+icon
              rw.querySelectorAll('.rtext h3,.rtext p,.date-row .when').forEach(t => {
                const tr = t.getBoundingClientRect();
                if (tr.left < rr.left + 56)
                  bad.push(`slide${i+1}:card-text-clipped`);
              });
              const ic = rw.querySelector('.n');
              if (ic) {
                const ir = ic.getBoundingClientRect();
                if (ir.left < rr.left + 24)
                  bad.push(`slide${i+1}:card-icon-clipped`);
              }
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
        page.evaluate(HOOK_AUTOFIT_JS)  # hook-autofit measured fit
        bad = page.evaluate(overlap_js)
        if bad:
            print(f"visual overlap QA: {bad} - compacting slides")
            page.evaluate("""() => document.querySelectorAll('.slide')
                             .forEach(s => s.classList.add('compact'))""")
            page.wait_for_timeout(300)
            page.evaluate(HOOK_AUTOFIT_JS)
            bad = page.evaluate(overlap_js)
        f["_visual_qa"] = bad
        print(f"visual overlap QA: {'FAIL ' + str(bad) if bad else 'PASS'}")
        els = page.query_selector_all(".slide")
        for i, el in enumerate(els, 1):
            path = os.path.join(outdir, f"post-{i}.png")
            el.screenshot(path=path)
            files.append(path)
        browser.close()
    return files
