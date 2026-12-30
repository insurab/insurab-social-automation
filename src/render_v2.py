"""Insurab carousel v2 ('Departure' design), approved 22 Dec 2026.

Used by /carousel and /carousel2. Takes the verified content that
create_post.build_content() already made (same facts, same QA) and
draws 5 slides 1080x1350 with Playwright Chromium:

- tight heavy Inter Display headings + one Lora italic accent word
- one palette per opportunity (country/subject), slight slide variation
- per-opportunity decoration motif (China clouds, Japan waves, EU stars,
  AI circuits, Gulf star pattern, laurel, globe/route for lists)
- cover graphic by type: boarding pass (scholarship/fellowship/internship),
  certificate cards (courses), marked month calendar (deadline lists)
- /carousel2: cream and deep slides alternate; /carousel: cream every slide
- @opportunities.arena left, Insurab logo right (Khalid 28 Dec: only his Insurab logo), no badge
- visual QA in the browser: overflow, clipping, text/graphic overlap,
  footer overlap, hook > 3 lines. Any failure raises with the exact
  slide and element, so the preview is never sent.
"""
import base64, hashlib, html, os, re, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")

# ---------------------------------------------------------------- palettes
# paper, ink, deep, acc, gold, tint  (no purple, no pastel-only palettes)
PALETTES = {
    "lacquer": dict(paper="#F5EFE4", ink="#1E1513", deep="#741612", acc="#B4261C", gold="#EDBE5A", tint="#F4DCD2"),
    "navy":    dict(paper="#F2F0EA", ink="#0D1726", deep="#0E2747", acc="#1F4FB8", gold="#F2B544", tint="#DCE5F6"),
    "teal":    dict(paper="#F1F0EA", ink="#10201F", deep="#0D3B3C", acc="#0B7A70", gold="#C9EE6A", tint="#D6ECE6"),
    "forest":  dict(paper="#F3F0E6", ink="#12201A", deep="#123D2C", acc="#1D7A4C", gold="#E9C46A", tint="#DCEBDF"),
    "indigo":  dict(paper="#F4F0E8", ink="#141826", deep="#1B2550", acc="#C23B32", gold="#F0C063", tint="#F3DDD7"),
    "royal":   dict(paper="#F1F1EC", ink="#0F1530", deep="#13256B", acc="#2A4BD7", gold="#FFCC33", tint="#DDE3FA"),
    "terra":   dict(paper="#F6F0E6", ink="#22160F", deep="#5A2A14", acc="#C2562B", gold="#F0B95B", tint="#F5DECF"),
    "ocean":   dict(paper="#EFF2F1", ink="#0C1C24", deep="#0B3448", acc="#0F6E99", gold="#F5C04F", tint="#D5E8F0"),
    "burgundy": dict(paper="#F5EFE8", ink="#1F1216", deep="#5C1428", acc="#A3223F", gold="#E8B85C", tint="#F2DCE0"),
}
# Sister colour used when the last preview had the same colour.
PALETTE_ALT = {"lacquer": "terra", "terra": "burgundy", "burgundy": "lacquer",
               "teal": "ocean", "ocean": "teal", "navy": "indigo",
               "indigo": "royal", "royal": "navy", "forest": "teal"}
COUNTRY_STYLE = {  # country -> (palette, motif)
    "china": ("lacquer", "cloud"), "japan": ("indigo", "wave"), "korea": ("ocean", "wave"),
    "south korea": ("ocean", "wave"), "taiwan": ("lacquer", "cloud"), "hong kong": ("lacquer", "cloud"),
    "singapore": ("burgundy", "laurel"), "malaysia": ("ocean", "laurel"), "thailand": ("burgundy", "laurel"),
    "saudi arabia": ("forest", "star8"), "uae": ("forest", "star8"), "united arab emirates": ("forest", "star8"),
    "qatar": ("burgundy", "star8"), "turkey": ("lacquer", "star8"), "türkiye": ("lacquer", "star8"),
    "oman": ("forest", "star8"), "kuwait": ("forest", "star8"), "bahrain": ("burgundy", "star8"),
    "egypt": ("terra", "star8"), "morocco": ("terra", "star8"), "jordan": ("terra", "star8"),
    "germany": ("navy", "stars"), "france": ("royal", "stars"), "italy": ("forest", "stars"),
    "spain": ("terra", "stars"), "netherlands": ("ocean", "stars"), "belgium": ("navy", "stars"),
    "sweden": ("royal", "stars"), "finland": ("ocean", "stars"), "norway": ("navy", "stars"),
    "denmark": ("burgundy", "stars"), "austria": ("burgundy", "stars"), "switzerland": ("lacquer", "laurel"),
    "hungary": ("forest", "stars"), "poland": ("burgundy", "stars"), "czech republic": ("navy", "stars"),
    "portugal": ("forest", "stars"), "ireland": ("forest", "stars"), "europe": ("royal", "stars"),
    "uk": ("navy", "laurel"), "united kingdom": ("navy", "laurel"), "usa": ("navy", "laurel"),
    "united states": ("navy", "laurel"), "canada": ("lacquer", "laurel"), "australia": ("ocean", "laurel"),
    "new zealand": ("teal", "laurel"), "south africa": ("terra", "laurel"), "kenya": ("terra", "laurel"),
    "nigeria": ("forest", "laurel"), "india": ("terra", "laurel"), "pakistan": ("forest", "laurel"),
}
PALETTE_ORDER = list(PALETTES)

# Subject of the opportunity -> its own designed motif (Khalid's rule:
# every graphic relates to the subject). Checked on title, level and host
# only, in this order, so a passing word in the body cannot trigger it.
SUBJECTS = (
    ("medical", r"\b(medic\w*|health|nursing|pharma\w*|clinical|biomedical|hospital|surgery|dental|public health)\b"),
    ("scales", r"\b(law|legal|human rights|justice|judicial|llm)\b"),
    ("gear", r"\b(engineer\w*|robotic\w*|mechanical|electrical|civil engineering|aerospace|manufacturing)\b"),
    ("chart", r"\b(business|mba|finance|economics?|entrepreneur\w*|management|marketing|accounting|banking)\b"),
    ("leaf", r"\b(climate|environment\w*|sustainab\w*|renewable|energy|agricultur\w*|green|biodiversity|ocean)\b"),
    ("atom", r"\b(research|science|scientific|physics|chemistry|biology|biotech\w*|laboratory|lab|stem|cern)\b"),
)
SUBJECT_PALETTE = {"medical": "ocean", "scales": "burgundy", "gear": "navy", "chart": "forest",
                   "leaf": "teal", "atom": "indigo"}

def subject_of(f):
    blob = " ".join(str(f.get(k, "")) for k in ("Title", "TitleTail", "Level", "Host")).lower()
    for motif, rx in SUBJECTS:
        if re.search(rx, blob):
            return motif
    return None

def choose_style(f, country, meta, url):
    title = (f.get("Title", "") + " " + f.get("TitleTail", "")).lower()
    if meta.get("is_list"):
        pal, motif = "navy", "globe"
    elif re.search(r"\b(ai|data|coding|python|machine learning|cyber|software|cloud computing)\b", title):
        pal, motif = "teal", "circuit"
    elif subject_of(f):
        motif = subject_of(f)
        pal = SUBJECT_PALETTE[motif]
    elif re.search(r"\berasmus\b|\beuropean\b|\beu\b", title):
        pal, motif = "royal", "stars"
    elif (country or "").lower() in COUNTRY_STYLE:
        pal, motif = COUNTRY_STYLE[country.lower()]
    else:
        roll = int(hashlib.sha256((url or f.get("Title", "")).encode()).hexdigest(), 16)
        pal = PALETTE_ORDER[roll % len(PALETTE_ORDER)]
        motif = "laurel" if meta.get("type") not in ("courses", "course") else "circuit"
    if meta.get("is_course") and motif not in ("circuit",):
        motif = "circuit" if "ai" in title.split() else motif
    # Never the same colour two previews in a row: keep the motif (China
    # keeps its clouds) but switch to a sister colour.
    if meta.get("avoid_palette") == pal:
        pal = PALETTE_ALT[pal]
    p = dict(PALETTES[pal]); p["name"] = pal
    p["line_light"] = _rgba(p["ink"], .13)
    return p, motif

def _rgba(hex_, a):
    h = hex_.lstrip("#"); r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{a})"

# ------------------------------------------------------------------- icons
ICON = {
 "cap": '<path d="M22 10 12 5 2 10l10 5 10-5z"/><path d="M6 12.2V17c3.5 2.6 8.5 2.6 12 0v-4.8"/><path d="M22 10v6"/>',
 "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9v12h14V9"/><path d="M10 21v-6h4v6"/>',
 "coins": '<rect x="2" y="6" width="20" height="13" rx="2.5"/><path d="M2 10.5h20"/><path d="M16.5 15h1.5"/>',
 "plane": '<path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2z"/>',
 "shield": '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><path d="M12 8.5v6M9 11.5h6"/>',
 "globe": '<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15 15 0 0 1 0 20 15 15 0 0 1 0-20z"/>',
 "lang": '<path d="M4 5h9M8.5 3v2M6 5c.8 3.5 3 6 6 7.5M11 5c-.8 3.5-3 6-6 7.5"/><path d="m13 21 4-9 4 9M14.5 18h5"/>',
 "calendar": '<rect x="3" y="4" width="18" height="18" rx="2.5"/><path d="M16 2v4M8 2v4M3 10h18"/>',
 "passport": '<rect x="4" y="2" width="16" height="20" rx="2.5"/><circle cx="12" cy="10" r="3.2"/><path d="M8.5 17h7"/>',
 "fee": '<circle cx="12" cy="12" r="10"/><path d="M15 9.2c-.6-1-1.7-1.6-3-1.6-1.7 0-3 .9-3 2.2 0 3 6 1.6 6 4.4 0 1.3-1.3 2.2-3 2.2-1.4 0-2.6-.6-3.1-1.7M12 6v1.6M12 16.4V18"/><path d="M4.5 4.5l15 15"/>',
 "check": '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
 "x": '<path d="M6 6l12 12M18 6 6 18"/>',
 "bookmark": '<path d="M19 21l-7-4.5L5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z"/>',
 "send": '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4z"/>',
 "chat": '<path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 8.6 8.6 0 0 1-3.8-.9L3 21l1.9-5.7A8.5 8.5 0 1 1 21 11.5z"/>',
 "link": '<path d="M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7"/><path d="M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7"/>',
 "clock": '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
 "flag": '<path d="M4 22V4c4-2 8 2 12 0v10c-4 2-8-2-12 0"/>',
 "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
 "doc": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h6"/>',
 "award": '<circle cx="12" cy="9" r="6"/><path d="M8.5 14 7 22l5-3 5 3-1.5-8"/>',
 "flask": '<path d="M9 2h6M10 2v6L4.5 18.5A2 2 0 0 0 6.3 21h11.4a2 2 0 0 0 1.8-2.5L14 8V2"/><path d="M7 15h10"/>',
 "briefcase": '<rect x="2" y="7" width="20" height="14" rx="2.5"/><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2M2 13h20"/>',
}
def icon(name, size=40, stroke=2, color="currentColor"):
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{stroke}" stroke-linecap="round" stroke-linejoin="round">{ICON.get(name, ICON["check"])}</svg>')

def row_icon(text, negative=False):
    t = (text or "").lower()
    if negative:
        return "x"
    for keys, name in (
                       (("tuition", "degree", "academic", "study"), "cap"),
                       (("housing", "accommodation", "dorm", "room"), "home"),
                       (("stipend", "allowance", "monthly", "salary", "money", "grant", "paid", "funding"), "coins"),
                       (("insurance", "medical", "health"), "shield"),
                       (("flight", "travel", "airfare", "ticket"), "plane"),
                       (("language", "english", "hsk", "ielts", "toefl", "chinese-taught", "english-taught", "taught"), "lang"),
                       (("age", "under "), "user"),
                       (("passport", "citizen", "nationality", "country", "countries"), "passport"),
                       (("fee",), "fee"),
                       (("certificate", "badge", "credential"), "award"),
                       (("research", "lab"), "flask"),
                       (("experience", "work", "job", "career"), "briefcase"),
                       (("document", "letter", "transcript", "plan", "cv"), "doc"),
                       (("deadline", "date", "closes"), "calendar")):
        if any(k in t for k in keys):
            return name
    return "check"

# ----------------------------------------------------------------- motifs
import math as _m
def _spiral(cx, cy, r, turns, start, sign=1, n=90):
    pts = []
    for k in range(n + 1):
        t = k / n; a = start + sign * t * turns * 2 * _m.pi; rr = r * (1 - 0.82 * t)
        pts.append((cx + rr * _m.cos(a), cy + rr * _m.sin(a)))
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts)

def _star(cx, cy, r1, r2, n=5, rot=-90):
    pts = []
    for k in range(n * 2):
        r = r1 if k % 2 == 0 else r2; a = _m.radians(rot + k * 180 / n)
        pts.append(f"{cx + r * _m.cos(a):.1f},{cy + r * _m.sin(a):.1f}")
    return " ".join(pts)

MOTIF = {
 "medical": '<g fill="none" stroke="C" stroke-width="6" stroke-linejoin="round" stroke-linecap="round"><path d="M80 20h40v40h40v40h-40v40H80v-40H40V60h40z"/><path d="M6 175h54l12-26 16 46 14-36 10 16h82"/></g>',
 "gear": '<g fill="none" stroke="C" stroke-width="5" stroke-linejoin="round"><polygon points="128.0,90.0 141.2,99.7 139.0,109.2 122.8,111.8 118.8,118.2 123.8,133.8 116.4,140.2 101.8,132.8 94.8,135.7 89.7,151.2 80.0,152.0 72.5,137.4 65.2,135.7 51.9,145.2 43.6,140.2 46.1,123.9 41.2,118.2 24.8,118.1 21.0,109.2 32.6,97.5 32.0,90.0 18.8,80.3 21.0,70.8 37.2,68.2 41.2,61.8 36.2,46.2 43.6,39.8 58.2,47.2 65.2,44.3 70.3,28.8 80.0,28.0 87.5,42.6 94.8,44.3 108.1,34.8 116.4,39.8 113.9,56.1 118.8,61.8 135.2,61.9 139.0,70.8 127.4,82.5"/><circle cx="80" cy="90" r="20"/><polygon points="187.0,158.0 195.3,165.4 193.1,172.5 182.1,174.1 178.5,178.5 179.1,189.6 172.5,193.1 163.7,186.4 158.0,187.0 150.6,195.3 143.5,193.1 141.9,182.1 137.5,178.5 126.4,179.1 122.9,172.5 129.6,163.7 129.0,158.0 120.7,150.6 122.9,143.5 133.9,141.9 137.5,137.5 136.9,126.4 143.5,122.9 152.3,129.6 158.0,129.0 165.4,120.7 172.5,122.9 174.1,133.9 178.5,137.5 189.6,136.9 193.1,143.5 186.4,152.3"/><circle cx="158" cy="158" r="12"/></g>',
 "chart": '<g fill="none" stroke="C" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><path d="M20 185h170"/><path d="M45 185v-40M85 185v-70M125 185v-55M165 185v-100"/><path d="M30 120 75 80l35 22 70-70"/><path d="M150 30h30v30"/></g>',
 "scales": '<g fill="none" stroke="C" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><path d="M100 22v150M62 178h76M38 52h124"/><circle cx="100" cy="22" r="7"/><path d="M38 52 16 112h44zM162 52l-22 60h44z"/><path d="M16 112a22 12 0 0 0 44 0M140 112a22 12 0 0 0 44 0"/></g>',
 "leaf": '<g fill="none" stroke="C" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><path d="M28 178C28 92 84 42 178 34c-4 92-58 144-150 144z"/><path d="M28 178C78 128 118 90 160 52"/><circle cx="52" cy="48" r="20"/><path d="M52 14v10M52 72v10M18 48h10M76 48h10"/></g>',
 "atom": '<g fill="none" stroke="C" stroke-width="5"><ellipse cx="100" cy="100" rx="88" ry="32"/><ellipse cx="100" cy="100" rx="88" ry="32" transform="rotate(60 100 100)"/><ellipse cx="100" cy="100" rx="88" ry="32" transform="rotate(120 100 100)"/></g><circle cx="100" cy="100" r="13" fill="C"/>',
 "cloud": ('<g fill="none" stroke="C" stroke-width="7" stroke-linecap="round" stroke-linejoin="round">'
           f'<path d="{_spiral(105,95,52,1.35,_m.pi*0.95,1)}"/><path d="{_spiral(162,112,30,1.25,_m.pi*0.1,-1)}"/>'
           f'<path d="{_spiral(48,118,24,1.2,_m.pi*1.9,-1)}"/><path d="M24 150 C60 150 70 150 105 150 S170 150 196 142"/>'
           '<path d="M53 95 C53 120 30 150 24 150"/></g>'),
 "wave": '<g fill="none" stroke="C" stroke-width="5">' + "".join(
           f'<path d="M{x-50} {y} a50 50 0 0 1 100 0"/><path d="M{x-34} {y} a34 34 0 0 1 68 0"/><path d="M{x-18} {y} a18 18 0 0 1 36 0"/>'
           for y in (60, 110, 160, 210) for x in ((0, 100, 200) if y % 100 == 10 else (50, 150))) + '</g>',
 "stars": '<g fill="C">' + "".join(
           f'<polygon points="{_star(100 + 78 * _m.cos(_m.radians(a)), 100 + 78 * _m.sin(_m.radians(a)), 13, 5.5)}"/>'
           for a in range(0, 360, 30)) + '</g>',
 "circuit": ('<g fill="none" stroke="C" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><path d="M10 40h60l30 30h70"/>'
             '<path d="M10 100h40l30-30"/><path d="M10 160h90l30-30h40l20 20"/><path d="M100 70v90"/><path d="M170 70v-40"/></g>'
             '<g fill="C"><circle cx="170" cy="70" r="11"/><circle cx="170" cy="30" r="9"/><circle cx="190" cy="150" r="11"/>'
             '<circle cx="100" cy="160" r="9"/><circle cx="50" cy="100" r="9"/></g>'),
 "globe": ('<g fill="none" stroke="C" stroke-width="5"><circle cx="100" cy="100" r="88"/><ellipse cx="100" cy="100" rx="40" ry="88"/>'
           '<path d="M12 100h176M28 55h144M28 145h144"/><path d="M-10 190C40 80 150 40 230 30" stroke-dasharray="4 14" stroke-width="7" stroke-linecap="round"/></g>'),
 "star8": ('<g fill="none" stroke="C" stroke-width="5" stroke-linejoin="round">'
           f'<polygon points="{_star(100,100,90,68,8,-90)}"/><rect x="45" y="45" width="110" height="110"/>'
           '<rect x="45" y="45" width="110" height="110" transform="rotate(45 100 100)"/><circle cx="100" cy="100" r="30"/></g>'),
 "laurel": ('<g fill="none" stroke="C" stroke-width="5" stroke-linecap="round"><path d="M100 185C45 170 22 120 34 60"/>'
            '<path d="M100 185C155 170 178 120 166 60"/>' + "".join(
            f'<ellipse cx="{x}" cy="{y}" rx="9" ry="20" transform="rotate({r} {x} {y})"/>'
            for x, y, r in ((40, 70, -20), (36, 102, -35), (46, 133, -50), (66, 158, -65), (160, 70, 20), (164, 102, 35), (154, 133, 50), (134, 158, 65)))
            + '</g>'),
}
STRIP = {
 "medical": '<path d="M10 6h6v6h6v6h-6v6h-6v-6H4v-6h6z" transform="scale(.75) translate(4 -1)" fill="C"/>',
 "gear": '<circle cx="13" cy="11" r="5" fill="none" stroke="C" stroke-width="2.4" stroke-dasharray="2.2 1.8"/>',
 "chart": '<path d="M5 17V12M11 17V8M17 17V10" stroke="C" stroke-width="2.4" stroke-linecap="round"/>',
 "scales": '<path d="M13 4v13M7 7h12" stroke="C" stroke-width="2" stroke-linecap="round"/>',
 "leaf": '<path d="M6 17C6 10 10 6 19 5c0 7-4 12-13 12z" fill="C"/>',
 "atom": '<ellipse cx="13" cy="11" rx="8" ry="3" fill="none" stroke="C" stroke-width="1.6"/><circle cx="13" cy="11" r="2" fill="C"/>',
 "cloud": '<path d="M2 14h8v-8h8v8h8" fill="none" stroke="C" stroke-width="2"/>',
 "wave": '<path d="M0 16a6.5 6.5 0 0 1 13 0a6.5 6.5 0 0 1 13 0" fill="none" stroke="C" stroke-width="2"/>',
 "stars": f'<polygon points="{_star(13, 11, 6, 2.6)}" fill="C"/>',
 "circuit": '<circle cx="13" cy="10" r="3" fill="C"/><path d="M0 10h7M19 10h7" stroke="C" stroke-width="2"/>',
 "globe": '<circle cx="13" cy="10" r="5" fill="none" stroke="C" stroke-width="2"/><path d="M8 10h10" stroke="C" stroke-width="2"/>',
 "star8": f'<polygon points="{_star(13, 11, 7, 4, 8)}" fill="none" stroke="C" stroke-width="1.6"/>',
 "laurel": '<ellipse cx="13" cy="11" rx="3" ry="6" transform="rotate(30 13 11)" fill="C"/>',
}

# ------------------------------------------------------------- text tools
def _cased_words(f, country):
    """Proper-case dictionary from verified sources (title, host, country)."""
    # Title/TitleTail are Title Case ("Up to Full Tuition"), so only their
    # acronyms/mixed-case words count (CNY, PhD, UBC). Proper nouns come from
    # sentence-case text, where a capital mid-sentence means a real name.
    words = {}
    for w in re.findall(r"[A-Za-z][A-Za-z'’\-]*", html.unescape(" ".join(str(f.get(k, "")) for k in ("Title", "TitleTail")))):
        if len(w) > 1 and (w.isupper() or any(c.isupper() for c in w[1:])):
            words.setdefault(w.lower(), w)
    sent = ". ".join(str(f.get(k, "")) for k in ("Intro", "Host", "Level", "What it covers", "Who can apply"))
    sent = re.sub(r"(^|[.!?:]\s+)[A-Z]\w*", " ", html.unescape(sent))  # drop sentence-start words
    src = sent + " " + (country or "")
    common = {"month", "months", "year", "years", "week", "weeks", "day", "days", "scholarship", "scholarships",
              "fellowship", "fellowships", "internship", "internships", "course", "courses", "program", "programme",
              "programs", "programmes", "study", "free", "funded", "fully", "apply", "deadline", "deadlines", "guide",
              "certificate", "certificates", "checked", "verified", "paid", "vs", "up", "per", "open", "closing",
              "government", "award", "awards", "grant", "grants", "students", "student", "online", "summer"}
    for w in re.findall(r"[A-Za-z][A-Za-z'’\-]*", html.unescape(src)):
        if any(c.isupper() for c in w) and w.lower() not in common and w.lower() not in ("the", "a", "an", "and", "of", "in", "for", "to", "with"):
            words.setdefault(w.lower(), w)
    for w in ("AI", "PhD", "MBA", "MSc", "MA", "BA", "IELTS", "TOEFL", "HSK", "GRE", "GMAT", "UN", "EU", "USA", "UK", "CNY",
              "JPY", "EUR", "USD", "GBP", "KRW", "SGD", "CHF", "HUF", "AED", "SAR", "QAR", "CV", "STEM", "NGO", "January",
              "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December",
              "Jan", "Feb", "Mar", "Apr", "Jun", "Jul", "Aug", "Sep", "Sept", "Oct", "Nov", "Dec", "English", "Chinese"):
        words.setdefault(w.lower(), w)
    return words

def proper_case(text, words):
    """'[[CNY 3,500]] a month. scholarship in china.' -> 'CNY 3,500 a month. Scholarship in China.'"""
    def fix(m):
        w = m.group(0); return words.get(w.lower(), w)
    t = re.sub(r"[A-Za-z][A-Za-z'’\-]*", fix, text or "")
    t = re.sub(r"(^|[.!?]\s+)(\[\[)?([a-z])", lambda m: m.group(1) + (m.group(2) or "") + m.group(3).upper(), t.strip())
    return t

def accent_html(text):
    """[[accent]] or *accent* -> italic serif accent; rest escaped."""
    parts = re.split(r"(\[\[.*?\]\]|\*[^*]+\*)", text or "")
    out = ""
    for p in parts:
        if p.startswith("[[") and p.endswith("]]"):
            out += f"<em>{html.escape(p[2:-2])}</em>"
        elif len(p) > 2 and p.startswith("*") and p.endswith("*"):
            out += f"<em>{html.escape(p[1:-1])}</em>"
        else:
            out += html.escape(p)
    return out

def un(s):
    return html.unescape(s or "")

MON = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
def parse_day(text):
    m = re.search(r"\b(\d{1,2})(?:\s*[–-]\s*\d{1,2})?\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\.?\s+(20\d{2})", text or "", re.I)
    if not m:
        return None
    try:
        return datetime.date(int(m.group(3)), MON[m.group(2)[:3].lower()], int(m.group(1)))
    except ValueError:
        return None

# -------------------------------------------------------------------- CSS
def _font_face():
    def data(path, mime):
        with open(path, "rb") as fh:
            return f"data:{mime};base64," + base64.b64encode(fh.read()).decode()
    inter = data(os.path.join(ASSETS, "fonts", "Inter.ttf"), "font/ttf")
    lora = data(os.path.join(ASSETS, "fonts", "Lora-Italic.ttf"), "font/ttf")
    return (f"@font-face{{font-family:'IV';src:url({inter}) format('truetype');font-weight:100 900;}}"
            f"@font-face{{font-family:'LV';src:url({lora}) format('truetype');font-weight:400 700;font-style:italic;}}")

CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1350px;overflow:hidden}
body{font-family:'IV',sans-serif;font-variation-settings:'opsz' 14;-webkit-font-smoothing:antialiased;}
.s{position:relative;width:1080px;height:1350px;padding:64px 76px 60px;display:flex;flex-direction:column;overflow:hidden}
.s>*{position:relative;z-index:1}
.light{background:var(--paper);color:var(--ink)}
.dark{background:var(--deep);color:var(--paper)}
.top{display:flex;justify-content:space-between;align-items:center;height:64px;flex:none}
.handle{font-weight:700;font-size:27px;letter-spacing:-.2px}
.logo{height:68px;width:auto;display:block}
.kick{display:flex;align-items:center;gap:18px;font-weight:700;font-size:22px;letter-spacing:4.5px;text-transform:uppercase;color:var(--acc)}
.dark .kick{color:var(--gold)}
.kick:before{content:"";width:46px;height:2px;background:currentColor;opacity:.8;flex:none}
h1,h2{font-family:'IV';font-variation-settings:'opsz' 32;font-weight:900;letter-spacing:-3.5px;line-height:.98;word-spacing:8px}
h1 em,h2 em{font-family:'LV';font-style:italic;font-weight:600;letter-spacing:-1.5px;color:var(--acc);font-variation-settings:normal}
.dark h1 em,.dark h2 em{color:var(--gold)}
h2{font-size:104px}
.sub{text-wrap:pretty;font-size:33px;line-height:1.38;font-weight:500;opacity:.86;letter-spacing:-.2px}
.foot{margin-top:auto;margin-bottom:8px;display:flex;align-items:center;justify-content:space-between;height:52px;flex:none;font-weight:700;font-size:23px;letter-spacing:2px}
.dots{display:flex;gap:9px}.dots i{width:16px;height:6px;border-radius:3px;background:currentColor;opacity:.22}.dots i.on{width:46px;opacity:1;background:var(--acc)}
.dark .dots i.on{background:var(--gold)}
.swipe{display:flex;align-items:center;gap:10px}
.swipe .arr{width:44px;height:44px;border-radius:50%;display:grid;place-items:center;background:var(--acc);color:#fff}
.dark .swipe .arr{background:var(--gold);color:var(--deep)}
.band{display:grid;border-top:2px solid var(--line);border-bottom:2px solid var(--line)}
.band>div{padding:28px 10px 24px;text-align:center;border-left:2px solid var(--line)}
.band>div:first-child{border-left:0}
.band .n{font-family:'IV';font-variation-settings:'opsz' 32;font-weight:900;font-size:66px;letter-spacing:-2.5px;line-height:1;white-space:nowrap}
.band .n small{font-size:30px;letter-spacing:0;margin-right:6px;font-weight:800;opacity:.8}
.band .l{margin-top:12px;font-weight:700;font-size:20px;letter-spacing:3px;text-transform:uppercase;opacity:.75}
.rows{display:flex;flex-direction:column}
.row{display:grid;grid-template-columns:76px 1fr auto;align-items:center;gap:26px;padding:26px 0;border-bottom:2px solid var(--line)}
.row:first-child{border-top:2px solid var(--line)}
.row .ic{width:76px;height:76px;border-radius:22px;display:grid;place-items:center;background:var(--tint);color:var(--acc)}
.dark .row .ic{background:rgba(255,255,255,.09);color:var(--gold)}
.row .t{font-weight:800;font-size:35px;letter-spacing:-.6px;line-height:1.12;text-wrap:balance}
.row .d{text-wrap:pretty;font-weight:500;font-size:25px;opacity:.74;margin-top:6px;line-height:1.3}
.tag{font-weight:800;font-size:20px;letter-spacing:2.4px;text-transform:uppercase;padding:11px 16px;border-radius:10px;white-space:nowrap;background:var(--tint);color:var(--acc)}
.dark .tag{background:rgba(255,255,255,.1);color:var(--gold)}
.tag.no{background:transparent;border:2px solid currentColor;opacity:.75;color:inherit}
.chips{display:flex;flex-wrap:wrap;gap:12px}
.chip{display:flex;align-items:center;gap:10px;font-weight:700;font-size:23px;padding:12px 18px;border-radius:14px;background:var(--tint);color:var(--ink)}
.dark .chip{background:rgba(255,255,255,.09);color:var(--paper)}
.note{text-wrap:pretty;font-family:'LV';font-style:italic;font-size:26px;line-height:1.4;opacity:.82}
.tl{display:flex;flex-direction:column;position:relative;padding-left:52px}
.tl:before{content:"";position:absolute;left:13px;top:22px;bottom:22px;width:2px;background:currentColor;opacity:.25}
.st{position:relative;padding:13px 0}
.st:before{content:"";position:absolute;left:-49px;top:21px;width:24px;height:24px;border-radius:50%;border:3px solid var(--k);background:var(--bg)}
.st.key:before{background:var(--k)}
.st .dt{font-weight:800;font-size:30px;letter-spacing:.3px;color:var(--k);text-wrap:balance}
.st .ev{font-weight:600;font-size:27px;line-height:1.25;margin-top:4px;text-wrap:pretty}
.st .ev span{display:block;font-weight:500;font-size:22px;opacity:.7;margin-top:3px}
.box{border:2px solid var(--line);border-radius:22px;padding:22px 28px;display:flex;gap:20px;align-items:flex-start;font-size:26px;line-height:1.38;text-wrap:pretty}
.box b{color:var(--k)}
.pill{display:inline-flex;align-items:center;gap:22px;background:var(--acc);color:#fff;border-radius:30px;padding:22px 42px 22px 36px;font-family:'IV';font-variation-settings:'opsz' 32;font-weight:900;font-size:110px;letter-spacing:2px;line-height:1;white-space:nowrap}
.save{display:flex;align-items:center;gap:14px;font-weight:800;font-size:25px;letter-spacing:2.5px;text-transform:uppercase;color:var(--k)}
"""

# ------------------------------------------------------------- the renderer
class V2:
    def __init__(self, f, content, country, url, style, meta):
        self.f, self.c, self.country, self.url, self.style, self.meta = f, content, country, url, style, meta
        self.P, self.motif = choose_style(f, country, meta, url)
        self.words = _cased_words(f, country)
        self.logo = {}
        for k, fn in (("navy", "insurab-logo-so.png"), ("white", "insurab-logo-white-so.png")):
            with open(os.path.join(ASSETS, fn), "rb") as fh:
                self.logo[k] = "data:image/png;base64," + base64.b64encode(fh.read()).decode()
        self.fonts = _font_face()

    def theme(self, i):
        if self.style == "carousel2":
            return "dark" if i in (1, 3) else "light"
        return "light"

    def pc(self, s):
        return proper_case(un(s), self.words)

    # ---- frame
    def deco(self, cls):
        P = self.P; col = P["gold"] if cls == "dark" else P["acc"]
        art = MOTIF[self.motif].replace('"C"', f'"{col}"'); strip = STRIP[self.motif].replace('"C"', f'"{col}"')
        return (f'<svg style="position:absolute;z-index:0;right:-70px;bottom:120px;width:560px;height:560px;opacity:{.10 if cls == "dark" else .075};transform:rotate(-8deg)" viewBox="0 0 200 200">{art}</svg>'
                f'<svg style="position:absolute;z-index:0;left:-40px;top:250px;width:300px;height:300px;opacity:{.06 if cls == "dark" else .05};transform:rotate(12deg)" viewBox="0 0 200 200">{art}</svg>'
                f'<svg style="position:absolute;z-index:0;left:0;bottom:0;width:1080px;height:22px;opacity:.55" viewBox="0 0 1080 22" preserveAspectRatio="none">'
                f'<defs><pattern id="st" width="26" height="22" patternUnits="userSpaceOnUse">{strip}</pattern></defs><rect width="1080" height="22" fill="url(#st)"/></svg>')

    def frame(self, i, n, cls, inner, swipe=True):
        P = self.P
        dots = "".join(f'<i class="{"on" if k == i else ""}"></i>' for k in range(n))
        right = ('<div class="swipe">SWIPE<span class="arr">&rarr;</span></div>' if swipe
                 else '<div class="swipe">INSURAB.COM</div>')
        line = P["line_light"] if cls == "light" else "rgba(255,255,255,.16)"
        k = P["acc"] if cls == "light" else P["gold"]
        bg = P["paper"] if cls == "light" else P["deep"]
        return f"""<!doctype html><html><head><meta charset="utf-8"><style>{self.fonts}
:root{{--paper:{P['paper']};--ink:{P['ink']};--deep:{P['deep']};--acc:{P['acc']};--gold:{P['gold']};--tint:{P['tint']};--line:{line};--k:{k};--bg:{bg}}}
{CSS}</style></head><body><div class="s {cls}">{self.deco(cls)}
<div class="top"><div class="handle">@opportunities.arena</div><img class="logo" src="{self.logo['white' if cls == 'dark' else 'navy']}" alt="Insurab"></div>
{inner}
<div class="foot"><div>{i + 1:02d} / {n:02d}</div><div class="dots">{dots}</div>{right}</div>
</div></body></html>"""

    def badge(self, name, cls):
        P = self.P
        ring = "rgba(255,255,255,.18)" if cls == "dark" else P["line_light"]
        fill = P["gold"] if cls == "dark" else P["acc"]
        fg = P["deep"] if cls == "dark" else "#fff"
        return (f'<div data-gfx style="position:relative;width:190px;height:190px;flex:none;margin-bottom:6px">'
                f'<div style="position:absolute;inset:0;border-radius:50%;border:2px dashed {ring}"></div>'
                f'<div style="position:absolute;inset:26px;border-radius:50%;background:{fill};display:grid;place-items:center;transform:rotate(-8deg)">{icon(name, 74, 2, fg)}</div>'
                f'<div style="position:absolute;right:6px;top:14px;width:22px;height:22px;border-radius:50%;background:{fill};opacity:.45"></div></div>')

    def title_block(self, s, cls, gfx):
        plain = self.pc(s.get("plain", "")).strip()
        plain = plain[:1].upper() + plain[1:]
        acc = un(s.get("accent", "")).strip()
        words = plain.split()
        # 2 balanced lines: "What do / you get?"
        cut = len(words) if len(words) <= 2 else (len(words) + 1) // 2
        l1, l2 = " ".join(words[:cut]), " ".join(words[cut:])
        t = f"{html.escape(l1)}<br>{html.escape(l2)} <em>{html.escape(acc)}</em>" if l2 else f"{html.escape(l1)}<br><em>{html.escape(acc)}</em>"
        kick = html.escape(un(s.get("tag", "")))
        return (f'<div style="margin-top:52px" class="kick">{kick}</div>'
                f'<div style="display:flex;justify-content:space-between;align-items:flex-end;margin-top:24px"><h2 data-txt>{t}</h2>{self.badge(gfx, cls)}</div>')

    # ---- cover graphics
    def boarding_pass(self):
        P, f, m = self.P, self.f, self.meta
        many = re.search(r"\b(\d+\s+(?:regions|countries|continents|locations|cities))\b",
                         un(f.get("Title", "") + " " + f.get("TitleTail", "")), re.I)
        to = (self.country or (many.group(1) if many else "") or "Abroad").upper()
        raw = un(f.get("Level", "")).lower()
        parts = [a for k, a in (("bachelor", "BA"), ("master", "MA"), ("phd", "PhD"), ("doctor", "PhD")) if k in raw]
        parts = list(dict.fromkeys(parts))
        lvl = un(m.get("level", ""))
        lvl_s = " · ".join(parts) if parts else (lvl.replace("Bachelor's", "BA").replace("Bachelor’s", "BA").replace("Master's", "MA").replace("Master’s", "MA"))
        fields = []
        if lvl_s and len(lvl_s) <= 16:
            fields.append(("LEVEL", lvl_s))
        dl = un(m.get("deadline", ""))
        if "varies" in un(f.get("Deadline", "")).lower()[:12]:
            dl = "Varies"
        if dl and len(dl) <= 13:
            fields.append(("DEADLINE", dl.title() if dl.isupper() else dl))
        tp = un(m.get("type", ""))
        if tp.lower() in ("bachelor's", "bachelor’s", "master's", "master’s", "phd"):
            # level is shown in LEVEL; TYPE uses the article's own word
            _t = un(f.get("Title", "") + " " + f.get("TitleTail", "") + " " + f.get("Level", "")).lower()
            tp = ("research program" if "research" in _t and "program" in _t
                  else "program" if re.search(r"\bprogram(me)?\b", _t) else "opportunity")
        tp = tp[:1].upper() + tp[1:]
        if tp:
            fields.append(("TYPE", tp))
        big = self.c["slides"][0].get("big") or {}
        stub_v = html.escape(un(big.get("value", "")))
        if not re.search(r"\d", un(big.get("value", ""))):
            big = {"value": "", "label": ""}
            stub_v = icon("cap", 86, 1.8, "#fff")
        if not stub_v.startswith("<svg") and len(stub_v) > 6 and " " in stub_v:
            stub_v = stub_v.replace(" ", "<br>", 1)
        stub_k = html.escape(un(big.get("label", "")).upper())
        if dl == "Varies" and "days" in stub_k.lower():
            stub_k = html.escape("DAYS TO " + un(m.get("deadline", "")).upper())
        to_size = 56 if len(to) <= 9 else 44 if len(to) <= 13 else 34
        cells = "".join(f'<div><div style="font-weight:700;font-size:17px;letter-spacing:2.4px;opacity:.55">{html.escape(k)}</div>'
                        f'<div style="font-weight:800;font-size:26px;margin-top:5px;letter-spacing:-.3px;white-space:nowrap">{html.escape(v)}</div></div>' for k, v in fields)
        return f"""
<div data-gfx style="position:relative;margin-top:auto;margin-bottom:34px;transform:rotate(-3deg);transform-origin:left bottom">
 <div style="display:grid;grid-template-columns:1fr 210px;background:#fff;border-radius:30px;box-shadow:0 30px 60px -20px rgba(0,0,0,.28);overflow:hidden;border:2px solid {P['line_light']}">
  <div style="padding:30px 36px 28px;color:{P['ink']}">
   <div style="display:flex;justify-content:space-between;align-items:center;font-weight:800;font-size:19px;letter-spacing:3px;color:{P['acc']}">
     <span>{html.escape(tp.upper() if tp else 'OPPORTUNITY')} PASS</span><span style="color:{P['ink']};opacity:.5">INSURAB</span></div>
   <div style="display:flex;align-items:center;gap:22px;margin:18px 0 20px">
     <div><div style="font-weight:700;font-size:19px;letter-spacing:2.5px;opacity:.55">FROM</div>
          <div style="font-variation-settings:'opsz' 32;font-weight:900;font-size:56px;letter-spacing:-1.5px">YOU</div></div>
     <div style="flex:1;display:flex;align-items:center;gap:10px;color:{P['acc']}">
        <div style="flex:1;border-top:3px dashed {P['acc']};opacity:.5"></div>{icon('plane', 50, 2, P['acc'])}<div style="flex:1;border-top:3px dashed {P['acc']};opacity:.5"></div></div>
     <div style="text-align:right"><div style="font-weight:700;font-size:19px;letter-spacing:2.5px;opacity:.55">TO</div>
          <div style="font-variation-settings:'opsz' 32;font-weight:900;font-size:{to_size}px;letter-spacing:-1.5px;color:{P['acc']};white-space:nowrap">{html.escape(to)}</div></div>
   </div>
   <div style="display:grid;grid-template-columns:repeat({max(1, len(fields))},1fr);gap:18px;border-top:2px dashed {P['line_light']};padding-top:18px">{cells}</div>
  </div>
  <div style="position:relative;background:{P['acc']};color:#fff;padding:30px 26px;display:flex;flex-direction:column;justify-content:space-between">
   <div style="position:absolute;left:-1px;top:0;bottom:0;border-left:4px dotted {P['paper']}"></div>
   <div style="font-weight:700;font-size:16px;letter-spacing:2.2px;opacity:.85;line-height:1.3">{stub_k}</div>
   <div style="font-variation-settings:'opsz' 32;font-weight:900;font-size:{48 if len(un(big.get('value',''))) <= 6 else 40}px;line-height:1.02;letter-spacing:-1px">{stub_v}</div>
   <div style="height:58px;background:repeating-linear-gradient(90deg,#fff 0 3px,transparent 3px 6px,#fff 6px 7px,transparent 7px 11px,#fff 11px 15px,transparent 15px 18px);opacity:.9"></div>
  </div>
 </div>
</div>"""

    def cover_facts(self):
        """Same verified facts the boarding pass uses, for the other covers."""
        f, m = self.f, self.meta
        many = re.search(r"\b(\d+\s+(?:regions|countries|continents|locations|cities))\b",
                         un(f.get("Title", "") + " " + f.get("TitleTail", "")), re.I)
        place = (self.country or (many.group(1) if many else "") or "Abroad")
        raw = un(f.get("Level", "")).lower()
        parts = list(dict.fromkeys(a for k, a in (("bachelor", "BA"), ("master", "MA"),
                                                  ("phd", "PhD"), ("doctor", "PhD")) if k in raw))
        lvl = " · ".join(parts)
        dl = un(m.get("deadline", ""))
        if "varies" in un(f.get("Deadline", "")).lower()[:12]:
            dl = "Varies"
        dl = dl.title() if dl.isupper() else dl
        tp = un(m.get("type", ""))
        if tp.lower() in ("bachelor's", "bachelor’s", "master's", "master’s", "phd"):
            _t = un(f.get("Title", "") + " " + f.get("TitleTail", "") + " " + f.get("Level", "")).lower()
            tp = ("research program" if "research" in _t and "program" in _t
                  else "program" if re.search(r"\bprogram(me)?\b", _t) else "opportunity")
        money = un(m.get("money", ""))
        mm = re.match(r"^((?:[A-Z]{3}|[$€£¥]|S\$|A\$|HK\$|US\$)\s?[\d,.]+)\s*(.*)$", money)
        days = m.get("days")
        return dict(place=place, level=lvl if len(lvl) <= 16 else "", deadline=dl if len(dl) <= 13 else "",
                    type=tp[:1].upper() + tp[1:], money=mm.group(1) if mm else "",
                    money_lab=(mm.group(2) if mm else "") or "", days=days if (days is not None and days >= 0 and dl != "Varies") else None)

    def award_letter(self):
        """Official-looking award letter card with a seal (no invented wording:
        only type, place, level, deadline, money from the article)."""
        P, c = self.P, self.cover_facts()
        rows = [(k, v) for k, v in (("LEVEL", c["level"]), ("DEADLINE", c["deadline"]),
                                     ("FUNDING", (c["money"] + " " + c["money_lab"]).strip()))
                if v and len(v) <= 22][:3]
        cells = "".join(f'<div><div style="font-weight:700;font-size:16px;letter-spacing:2.4px;opacity:.55">{k}</div>'
                        f'<div style="font-weight:800;font-size:25px;margin-top:5px;white-space:nowrap">{html.escape(v)}</div></div>'
                        for k, v in rows)
        seal_v = str(c["days"]) if c["days"] is not None else ""
        seal = (f'<div style="font-variation-settings:\'opsz\' 32;font-weight:900;font-size:50px;line-height:1">{seal_v}</div>'
                f'<div style="font-weight:800;font-size:13px;letter-spacing:2px;margin-top:4px">DAYS LEFT</div>'
                if seal_v else icon("award", 64, 2, P["deep"]))
        place = html.escape(c["place"].upper())
        psize = 50 if len(place) <= 10 else 40 if len(place) <= 14 else 32
        return f"""
<div data-gfx style="position:relative;margin-top:auto;margin-bottom:40px;width:900px;transform:rotate(2deg);transform-origin:left bottom">
 <div style="position:absolute;left:26px;right:-14px;top:18px;bottom:-14px;background:{P['tint']};border-radius:26px"></div>
 <div style="position:relative;background:#fff;border-radius:26px;border:2px solid {P['line_light']};box-shadow:0 30px 60px -22px rgba(0,0,0,.3);padding:34px 40px 30px;color:{P['ink']};overflow:hidden">
  <div style="position:absolute;left:0;top:0;bottom:0;width:14px;background:{P['acc']}"></div>
  <div style="font-weight:800;font-size:18px;letter-spacing:3px;color:{P['acc']}">{html.escape(c['type'].upper() or 'OPPORTUNITY')} · AWARD DETAILS</div>
  <div style="font-variation-settings:'opsz' 32;font-weight:900;font-size:{psize}px;letter-spacing:-1.2px;margin-top:10px;white-space:nowrap">STUDY IN {place}</div>
  <div style="height:3px;background:repeating-linear-gradient(90deg,{P['line_light']} 0 10px,transparent 10px 18px);margin:20px 230px 20px 0"></div>
  <div style="display:grid;grid-template-columns:repeat({max(1, len(rows))},auto);justify-content:start;gap:44px;padding-right:230px">{cells}</div>
  <div style="position:absolute;right:40px;top:50%;transform:translateY(-50%) rotate(-8deg);width:178px;height:178px;border-radius:50%;background:{P['gold']};color:{P['deep']};display:flex;flex-direction:column;align-items:center;justify-content:center;box-shadow:0 0 0 8px #fff,0 0 0 11px {P['gold']}">{seal}</div>
 </div>
</div>"""

    def stamps(self):
        """Passport with three round entry stamps."""
        P, c = self.P, self.cover_facts()
        def stamp(top, label, value, rot, x, y, col, sz=250):
            vs = 54 if len(value) <= 5 else 40 if len(value) <= 8 else 30 if len(value) <= 11 else 25
            return (f'<div style="position:absolute;left:{x}px;top:{y}px;width:{sz}px;height:{sz}px;border-radius:50%;'
                    f'border:6px double {col};color:{col};transform:rotate({rot}deg);display:flex;flex-direction:column;'
                    f'align-items:center;justify-content:center;text-align:center;background:rgba(255,255,255,.55)">'
                    f'<div style="font-weight:800;font-size:17px;letter-spacing:2.6px">{html.escape(top)}</div>'
                    f'<div style="font-variation-settings:\'opsz\' 32;font-weight:900;font-size:{vs}px;line-height:1.02;margin:6px 10px">{html.escape(value)}</div>'
                    f'<div style="font-weight:800;font-size:15px;letter-spacing:2.2px">{html.escape(label)}</div></div>')
        st = []
        place = c["place"].upper()
        st.append(("STUDY IN", place if len(place) <= 13 else c["place"].split()[0].upper(), "ENTRY"))
        if c["days"] is not None:
            st.append(("ONLY", str(c["days"]), "DAYS LEFT"))
        elif c["deadline"]:
            st.append(("DEADLINE", c["deadline"], "APPLY"))
        if c["level"]:
            st.append(("LEVEL", c["level"], "APPROVED"))
        elif c["money"]:
            st.append(("STIPEND", c["money"], c["money_lab"].upper()[:12]))
        cols = [P["acc"], P["deep"], P["acc"]]
        pos = [(290, 0, -12), (470, 140, 9), (670, 10, -5)]
        html_st = "".join(stamp(t, l, v, pos[k][2], pos[k][0], pos[k][1], cols[k]) for k, (t, v, l) in enumerate(st[:3]))
        return f"""
<div data-gfx style="position:relative;margin-top:auto;margin-bottom:24px;height:400px;width:928px">
 <div style="position:absolute;left:0;top:40px;width:270px;height:340px;border-radius:20px 26px 26px 20px;background:{P['deep']};color:{P['gold']};box-shadow:0 26px 50px -20px rgba(0,0,0,.4);transform:rotate(-6deg);display:flex;flex-direction:column;align-items:center;justify-content:center;gap:16px">
  <div style="position:absolute;left:16px;top:0;bottom:0;border-left:2px solid rgba(255,255,255,.18)"></div>
  <div style="font-weight:800;font-size:17px;letter-spacing:4px">PASSPORT</div>
  {icon('globe', 104, 1.4, P['gold'])}
  <div style="font-weight:700;font-size:13px;letter-spacing:3px;opacity:.8">INSURAB</div>
 </div>
 {html_st}
</div>"""

    def fact_tiles(self):
        """Three clean fact tiles: money, days left, level."""
        P, c = self.P, self.cover_facts()
        tiles = []
        if c["money"]:
            tiles.append(("coins", c["money"], c["money_lab"] or "amount"))
        if c["days"] is not None:
            tiles.append(("clock", str(c["days"]), "days left"))
        elif c["deadline"]:
            tiles.append(("calendar", c["deadline"], "deadline"))
        if c["level"]:
            tiles.append(("cap", c["level"], "level"))
        if len(tiles) < 3:
            pl = c["place"]
            tiles.append(("globe", pl if len(pl) <= 12 else pl.split()[0], "destination"))
        tiles = tiles[:3]
        out = ""
        for k, (ic, v, lab) in enumerate(tiles):
            vs = 66 if len(v) <= 6 else 52 if len(v) <= 9 else 40 if len(v) <= 12 else 32
            hot = k == 0
            bg, fg = (P["acc"], "#fff") if hot else ("#fff", P["ink"])
            out += (f'<div style="background:{bg};color:{fg};border-radius:30px;padding:34px 30px 38px;border:2px solid {P["line_light"]};'
                    f'box-shadow:0 24px 46px -24px rgba(0,0,0,.3);transform:translateY({[0,26,8][k]}px) rotate({[-2,1.5,-1][k]}deg)">'
                    f'<div style="width:76px;height:76px;border-radius:22px;background:{"rgba(255,255,255,.18)" if hot else P["tint"]};display:grid;place-items:center">'
                    f'{icon(ic, 42, 2, "#fff" if hot else P["acc"])}</div>'
                    f'<div style="font-variation-settings:\'opsz\' 32;font-weight:900;font-size:{vs}px;letter-spacing:-1px;margin-top:30px;white-space:nowrap">{html.escape(v)}</div>'
                    f'<div style="font-weight:700;font-size:19px;letter-spacing:2.2px;margin-top:8px;opacity:.7;text-transform:uppercase">{html.escape(lab)}</div></div>')
        return (f'<div data-gfx style="position:relative;margin-top:auto;margin-bottom:60px;display:grid;'
                f'grid-template-columns:repeat({len(tiles)},1fr);gap:22px;width:928px">{out}</div>')

    def pick_cover(self):
        """Rotate cover graphics by article; never repeat the last preview's."""
        opts = ["pass", "letter", "stamps", "tiles"]
        roll = int(hashlib.sha256(((self.url or self.f.get("Title", "")) + "|cover").encode()).hexdigest(), 16)
        order = opts[roll % 4:] + opts[:roll % 4]
        avoid = self.meta.get("avoid_cover")
        for name in order:
            if name != avoid:
                return name
        return order[0]

    def certificates(self):
        P, f = self.P, self.f
        cards = []
        for it in (f.get("CourseList") or []):
            cred = un(it.get("credential", "")).lower()
            if not cred.startswith("yes"):
                continue
            lab = ("FREE BADGE" if "badge" in cred else "FREE CREDENTIAL" if "credential" in cred else "FREE CERTIFICATE")
            sub = " · ".join(x for x in (un(it.get("provider", "")), un(it.get("time", ""))) if x and len(x) < 26)
            cards.append((lab, un(it.get("course", "")), sub))
            if len(cards) == 3:
                break
        if not cards:
            host = re.split(r"\s*[(,]", un(f.get("Host", "")))[0].strip()
            if len(host) > 44:
                host = host[:44].rsplit(" ", 1)[0]
            cards = [("FREE COURSE", un(f.get("Title", "")), host)]
        html_cards = ""
        for k, (lab, name, sub) in enumerate(cards):
            rot = [-5, 2, -3][k]; x = [0, 316, 632][k]; y = [40, 0, 56][k]
            cw = 400 if len(cards) == 1 else 296  # one course: room for the full name
            html_cards += f"""<div data-gfx style="position:absolute;left:{x}px;top:{y}px;width:{cw}px;height:280px;background:#fff;border-radius:22px;border:2px solid {P['line_light']};box-shadow:0 26px 50px -22px rgba(0,0,0,.3);transform:rotate({rot}deg);padding:26px 26px;color:{P['ink']}">
 <div style="font-weight:800;font-size:16px;letter-spacing:3px;color:{P['acc']}">{html.escape(lab)}</div>
 <div style="font-variation-settings:'opsz' 32;font-weight:900;font-size:29px;letter-spacing:-.6px;margin-top:14px;line-height:1.08;text-wrap:balance">{html.escape(name)}</div>
 <div style="font-weight:600;font-size:19px;opacity:.6;margin-top:8px;margin-right:78px;text-wrap:balance">{html.escape(sub)}</div>
 <div style="position:absolute;left:26px;right:120px;bottom:34px;height:3px;background:{P['line_light']}"></div><div style="position:absolute;left:26px;right:170px;bottom:52px;height:3px;background:{P['line_light']}"></div>
 <div style="position:absolute;right:22px;bottom:20px;width:70px;height:70px;border-radius:50%;background:{P['gold']};display:grid;place-items:center;color:{P['deep']};box-shadow:0 0 0 6px {P['gold']}55">{icon('check', 38, 3)}</div></div>"""
        return f'<div style="position:relative;margin-top:auto;margin-bottom:30px;height:350px;width:928px">{html_cards}</div>'

    def calendar(self):
        P, m = self.P, self.meta
        dates = [d for d in m.get("list_dates") or [] if d]
        if not dates:
            return self.boarding_pass()
        year, month = dates[0].year, dates[0].month
        marked = sorted({d.day for d in dates if (d.year, d.month) == (year, month)})
        first = datetime.date(year, month, 1)
        nxt = datetime.date(year + (month == 12), month % 12 + 1, 1)
        ndays = (nxt - first).days
        cells = "".join('<div></div>' for _ in range(first.weekday()))
        for d in range(1, ndays + 1):
            on = d in marked
            st = (f"background:{P['acc']};color:#fff;font-weight:900" if on else f"color:{P['ink']};opacity:.45;font-weight:600")
            cells += f'<div style="height:42px;border-radius:12px;display:grid;place-items:center;font-size:23px;{st}">{d}</div>'
        hdr = "".join(f'<div style="text-align:center;font-weight:800;font-size:17px;letter-spacing:2px;opacity:.5;color:{P["ink"]}">{x}</div>' for x in "MTWTFSS")
        n_dead = len(dates)
        return f"""<div data-gfx style="position:relative;margin-top:auto;margin-bottom:22px;align-self:flex-end;width:600px;transform:rotate(3deg);transform-origin:right bottom">
 <div style="background:#fff;border-radius:28px;border:2px solid {P['line_light']};box-shadow:0 30px 60px -24px rgba(0,0,0,.3);overflow:hidden">
  <div style="background:{P['acc']};color:#fff;padding:20px 30px;display:flex;justify-content:space-between;align-items:center">
   <div style="font-variation-settings:'opsz' 32;font-weight:900;font-size:40px;letter-spacing:-1px">{first.strftime('%B %Y')}</div>
   <div style="font-weight:800;font-size:19px;letter-spacing:3px;opacity:.9">{n_dead} DEADLINES</div></div>
  <div style="padding:14px 22px 18px;display:grid;grid-template-columns:repeat(7,1fr);gap:5px">{hdr}{cells}</div></div>
 <div style="position:absolute;left:-60px;top:30px;width:110px;height:110px;border-radius:50%;background:{P['gold']};display:grid;place-items:center;color:{P['deep']};transform:rotate(-10deg);box-shadow:0 14px 30px -12px rgba(0,0,0,.35)">{icon('clock', 56, 2.2)}</div></div>"""

    # ---- slides
    def s_cover(self, s, i, n):
        hook = s.get("hook") or {}
        text = self.pc(hook.get("text") or s.get("pill", ""))
        sub = self.pc(s.get("sub", "") or hook.get("sub", ""))
        warn = un(s.get("warning", ""))
        if "varies" in un(self.f.get("Deadline", "")).lower()[:12]:
            sub = re.sub(r"^Apply by [^.]+\.\s*", "Deadlines vary by channel. ", sub)
        if self.meta.get("is_list"):
            gfx = self.calendar()
        elif self.meta.get("is_course"):
            gfx = self.certificates()
        else:
            self.cover_name = self.pick_cover()
            gfx = {"pass": self.boarding_pass, "letter": self.award_letter,
                   "stamps": self.stamps, "tiles": self.fact_tiles}[self.cover_name]()
        size = 134 if len(re.sub(r"\[\[|\]\]", "", text)) <= 44 else 120
        inner = (f'<div style="margin-top:52px" class="kick">{html.escape(un(s.get("pill", "")))}</div>'
                 f'<h1 data-txt id="fit" style="font-size:{size}px;margin-top:28px;text-wrap:balance">{accent_html(text)}</h1>'
                 f'<p data-txt class="sub" style="margin-top:30px;max-width:880px">{html.escape(sub)}</p>'
                 + (f'<p data-txt class="sub" style="margin-top:12px;font-weight:800;color:var(--acc);opacity:1">{html.escape(warn)}</p>' if warn else "")
                 + gfx)
        return self.frame(i, n, self.theme(i), inner)

    def band_cells(self, kind):
        m, cells = self.meta, []
        big = (self.c["slides"][0].get("big") or {})
        def add(nv, lab):
            if nv and lab and all(nv != c[0] for c in cells):
                cells.append((nv, lab))
        if kind == "funding":
            if m.get("is_course"):
                tot, cred = m.get("course_counts") or (None, None)
                if tot: add(str(tot), "Free courses")
                if cred: add(str(cred), "Free cert or badge")
                add("Self-paced" if m.get("deadline") == "SELF-PACED" else "", "No deadline")
            elif m.get("is_list"):
                add(un(big.get("value", "")), un(big.get("label", "")))
                if m.get("days") is not None and m["days"] >= 0: add(str(m["days"]), "Days to first")
            else:
                money = un(m.get("money", ""))
                mm = re.match(r"^((?:[A-Z]{3}|[$€£¥])\s?[\d,.]+(?:\s?(?:million|m|k))?)\s*(.*)$", money)
                if mm: add(mm.group(1), mm.group(2) or "Amount")
                if m.get("days") is not None and m["days"] >= 0: add(str(m["days"]), "Days to " + un(m.get("deadline", "")))
                if not cells: add(un(big.get("value", "")), un(big.get("label", "")))
        return cells[:3]

    def band_html(self, cells):
        out = ""
        for nv, lab in cells:
            mm = re.match(r"^([A-Z]{3}|[$€£¥])\s?(.+)$", nv)
            n_html = (f"<small>{html.escape(mm.group(1))}</small>{html.escape(mm.group(2))}" if mm else html.escape(nv))
            fs = "" if len(nv) <= 9 else ' style="font-size:52px"'
            out += f'<div><div class="n"{fs}>{n_html}</div><div class="l">{html.escape(lab)}</div></div>'
        return f'<div class="band" style="grid-template-columns:repeat({len(cells)},1fr)">{out}</div>'

    def rows_html(self, rows):
        out = ""
        for r in rows:
            b, d = self.pc(r.get("b", "")), un(r.get("s", ""))
            tag = r.get("tag")
            lab = un(tag[1]) if isinstance(tag, (list, tuple)) and len(tag) > 1 else ""
            no = "not covered" in (b + " " + lab).lower() or "not eligible" in b.lower()
            if lab and not no and (lab.lower() in b.lower() or b.lower() in lab.lower()):
                lab = ""  # a tag that only repeats the row title adds nothing
            tag_html = f'<div class="tag{" no" if no else ""}">{html.escape(lab)}</div>' if lab else "<div></div>"
            out += (f'<div class="row"><div class="ic">{icon(row_icon(b + " " + d, no), 40, 2.1)}</div>'
                    f'<div><div class="t">{html.escape(b)}</div><div class="d">{html.escape(d)}</div></div>{tag_html}</div>')
        return f'<div class="rows">{out}</div>'

    def pick_rows(self, rows):
        rows = list(rows or [])
        if len(rows) <= 3:
            return rows
        nc = [r for r in rows if "not covered" in (un(r.get("b", "")) + " " + str(r.get("tag", ""))).lower()]
        keep = [r for r in rows if r not in nc][:3 - (1 if nc else 0)]
        return keep + nc[:1]

    def list_rows_html(self, rows, cls):
        out = ""
        today = self.meta.get("today")
        for r in rows:
            b, d = un(r.get("b", "")), un(r.get("s", ""))
            dt = parse_day(d)
            big, small = (str(dt.day), dt.strftime("%b").upper()) if dt else ("·", "")
            days = (dt - today).days if (dt and today) else None
            tag = f"{days} days" if days is not None and days >= 0 else ("Closed" if days is not None else "")
            desc = re.sub(r"^Closes\s+\d{1,2}\s+\w+\s+20\d{2}[^,]*,?\s*", "", d).strip()
            desc = desc[:1].upper() + desc[1:]
            tint = "rgba(255,255,255,.09)" if cls == "dark" else "var(--tint)"
            out += f"""<div style="display:grid;grid-template-columns:118px 1fr auto;gap:24px;align-items:center;padding:18px 0;border-bottom:2px solid var(--line)">
 <div style="text-align:center;border-radius:18px;padding:10px 0;background:{tint}">
   <div style="font-variation-settings:'opsz' 32;font-weight:900;font-size:44px;line-height:1;letter-spacing:-1px;color:var(--k)">{html.escape(big)}</div>
   <div style="font-weight:800;font-size:16px;letter-spacing:2.5px;margin-top:5px;opacity:.8">{html.escape(small)}</div></div>
 <div style="min-width:0"><div style="font-weight:800;font-size:30px;letter-spacing:-.5px;line-height:1.15;text-wrap:balance">{html.escape(b)}</div>
   <div style="font-weight:500;font-size:22px;opacity:.74;margin-top:5px;line-height:1.3;text-wrap:pretty">{html.escape(desc)}</div></div>
 {f'<div class="tag">{html.escape(tag)}</div>' if tag else '<div></div>'}</div>"""
        return f'<div style="border-top:2px solid var(--line)">{out}</div>'

    def s_rows(self, s, i, n):
        cls = self.theme(i)
        kind = s.get("kind")
        if self.meta.get("is_list") and kind == "funding":
            inner = (self.title_block(s, cls, "clock")
                     + f'<div style="margin-top:34px">{self.list_rows_html(s.get("rows", [])[:4], cls)}</div>')
            return self.frame(i, n, cls, inner)
        gfx = "coins" if kind == "funding" else "passport"
        if self.meta.get("is_course"):
            gfx = "award" if kind == "funding" else "user"
        inner = self.title_block(s, cls, gfx)
        if kind == "funding":
            cells = self.band_cells("funding")
            if cells:
                inner += f'<div style="margin-top:40px">{self.band_html(cells)}</div>'
            inner += f'<div style="margin-top:32px">{self.rows_html(self.pick_rows(s.get("rows")))}</div>'
        else:
            docs = [un(d) for d in (s.get("documents") or [])
                    if un(d).strip().lower().rstrip(".") not in ("if applicable", "other documents", "others", "etc", "other")][:4]
            inner += f'<div style="margin-top:40px">{self.rows_html(self.pick_rows(s.get("rows"))[:3])}</div>'
            if docs:
                chips = "".join(f'<div class="chip">{icon("doc", 26, 2.2)}{html.escape(d)}</div>' for d in docs)
                inner += (f'<div style="margin-top:28px;font-weight:800;font-size:21px;letter-spacing:3.5px;text-transform:uppercase;opacity:.7">Documents you need</div>'
                          f'<div class="chips" style="margin-top:14px">{chips}</div>')
            elif s.get("how_first"):
                hf = s["how_first"]
                inner += f'<p class="note" style="margin-top:26px">{html.escape(self.pc(hf.get("b", "")))}: {html.escape(un(hf.get("s", "")))}</p>'
        return self.frame(i, n, cls, inner)

    def s_dates(self, s, i, n):
        cls = self.theme(i); m = self.meta
        inner = self.title_block(s, cls, "calendar")
        days = m.get("days")
        if m.get("deadline") == "SELF-PACED":
            chip, chip_l = "SELF-PACED", "No deadline is listed. Start any time."
        elif days is not None and days >= 0:
            if m.get("is_list"):
                chip_l = "to the next deadline."
            elif "varies" in un(self.f.get("Deadline", "")).lower()[:12]:
                chip_l = f"to {un(m.get('deadline', ''))}, one example route. Dates vary by channel."
            else:
                chip_l = f"left to apply. Deadline: {un(m.get('deadline', ''))}."
            chip = f"{days} DAYS"
        else:
            chip, chip_l = "", ""
        if chip:
            inner += (f'<div style="display:flex;align-items:center;gap:22px;margin-top:30px">'
                      f'<div style="background:var(--k);color:{self.P["deep"] if cls == "dark" else "#fff"};border-radius:18px;padding:14px 24px;font-variation-settings:\'opsz\' 32;font-weight:900;font-size:44px;letter-spacing:-1px;white-space:nowrap">{html.escape(chip)}</div>'
                      f'<div style="font-size:26px;font-weight:600;opacity:.85;line-height:1.3;text-wrap:pretty">{html.escape(chip_l)}</div></div>')
        rows = s.get("rows", [])[:5 if m.get("is_list") else 4]
        if m.get("is_list"):
            inner += f'<div style="margin-top:26px">{self.list_rows_html(rows, cls)}</div>'
        else:
            steps = ""
            for k, r in enumerate(rows):
                tag = r.get("tag") or ["", ""]
                key = "deadline" in str(tag).lower()
                note = un(r.get("note", ""))
                steps += (f'<div class="st{" key" if key else ""}"><div class="dt">{html.escape(un(r.get("s", "")))}</div>'
                          f'<div class="ev">{html.escape(self.pc(r.get("b", "")))}{f"<span>{html.escape(note)}</span>" if note else ""}</div></div>')
            inner += f'<div class="tl" style="margin-top:24px">{steps}</div>'
        warn = un(s.get("warning", ""))
        if warn:
            inner += f'<div class="box" style="margin-top:20px">{icon("flag", 34, 2.2, self.P["gold"] if cls == "dark" else self.P["acc"])}<div><b>{html.escape(warn)}</b></div></div>'
        save = un(s.get("save", "")) or "Save this post for later."
        inner += f'<div class="save" style="margin-top:20px">{icon("bookmark", 32, 2.4)}{html.escape(save.rstrip("."))}</div>'
        return self.frame(i, n, cls, inner)

    def s_cta(self, s, i, n):
        P = self.P; cls = self.theme(i)
        kw = un(s.get("keyword", "")).upper()
        path = "insurab.com" + un(s.get("path", "")).rstrip("/")
        text = un(s.get("cta_text", "")) or "We will send you the link."
        # long keywords (COMMONWEALTH, 12) hit the chat graphic at 74px
        pill_fs = 110 if len(kw) <= 5 else 92 if len(kw) <= 8 else 74 if len(kw) <= 10 else 52
        path_fs = 29 if len(path) <= 46 else 24 if len(path) <= 56 else 20
        inner = f"""
<div data-gfx style="position:absolute;right:28px;top:430px;width:270px;height:270px">
  <div style="position:absolute;inset:0;border-radius:50%;background:var(--tint)"></div>
  <div style="position:absolute;left:26px;top:44px;width:196px;height:150px;border-radius:34px 34px 34px 8px;background:var(--acc);display:grid;place-items:center;transform:rotate(-6deg);box-shadow:0 24px 40px -18px rgba(0,0,0,.35)">
    <div style="display:flex;gap:16px">{''.join('<i style="width:24px;height:24px;border-radius:50%;background:#fff;display:block"></i>' for _ in range(3))}</div></div>
  <div style="position:absolute;right:0;top:0;width:92px;height:92px;border-radius:50%;background:var(--gold);display:grid;place-items:center;transform:rotate(8deg)">{icon('send', 46, 2.2, P['deep'])}</div>
</div>
<div style="margin-top:52px" class="kick">Get the link</div>
<h2 data-txt style="font-size:150px;margin-top:24px;letter-spacing:-5px;width:fit-content">Comment<br><em>below.</em></h2>
<div style="margin-top:46px"><div data-txt class="pill" style="font-size:{pill_fs}px">{icon('chat', 70, 2.4, '#fff')}{html.escape(kw)}</div></div>
<p data-txt style="margin-top:34px;font-weight:800;font-size:46px;letter-spacing:-1px">{html.escape(text)}</p>
<div style="margin-top:auto">
  <div style="display:flex;align-items:center;gap:22px;background:#fff;color:{P['ink']};border:2px solid var(--line);border-radius:26px;padding:26px 30px;box-shadow:0 24px 50px -24px rgba(0,0,0,.25)">
    <div style="width:70px;height:70px;border-radius:20px;background:var(--tint);color:var(--acc);display:grid;place-items:center;flex:none">{icon('link', 36, 2.3)}</div>
    <div style="min-width:0"><div style="font-weight:700;font-size:20px;letter-spacing:2.5px;opacity:.55">FULL DETAILS ON</div>
    <div class="nowrap" style="font-weight:800;font-size:{path_fs}px;letter-spacing:-.4px;margin-top:4px;white-space:nowrap;line-height:1.2">{html.escape(path)}</div></div></div>
  <div style="display:flex;gap:16px;margin-top:22px">
    <div style="display:flex;align-items:center;gap:12px;background:var(--deep);color:var(--paper);border-radius:16px;padding:18px 24px;font-weight:800;font-size:24px;letter-spacing:2px">{icon('bookmark', 28, 2.4)}SAVE THIS POST</div>
    <div style="display:flex;align-items:center;gap:12px;border:2px solid currentColor;border-radius:16px;padding:16px 24px;font-weight:800;font-size:24px;letter-spacing:2px">{icon('send', 28, 2.4)}SEND TO A FRIEND</div></div>
</div>"""
        return self.frame(i, n, cls, inner, swipe=False)

    def pages(self):
        slides = self.c["slides"]; n = len(slides); out = []
        for i, s in enumerate(slides):
            t = s.get("type")
            if t == "hook": out.append(self.s_cover(s, i, n))
            elif t == "rows": out.append(self.s_rows(s, i, n))
            elif t == "dates": out.append(self.s_dates(s, i, n))
            elif t == "cta": out.append(self.s_cta(s, i, n))
            else: raise RuntimeError(f"v2: unknown slide type {t!r}")
        return out

QA_JS = """
() => {
  const out = [];
  const h = document.getElementById('fit');
  if (h) { let fs = parseFloat(getComputedStyle(h).fontSize);
    const lh = () => parseFloat(getComputedStyle(h).fontSize) * 0.98;
    while (h.getBoundingClientRect().height > lh() * 3 + 6 && fs > 84) { fs -= 2; h.style.fontSize = fs + 'px'; }
    const lines = Math.round(h.getBoundingClientRect().height / lh());
    if (lines > 3) out.push('FAIL hook-lines: hook needs ' + lines + ' lines at ' + fs + 'px (max 3)');
    out.push('info hook ' + fs + 'px, ' + lines + ' lines'); }
  const S = document.querySelector('.s').getBoundingClientRect();
  document.querySelectorAll('.s *').forEach(el => {
    if (el.closest('svg[style*=absolute]') || el.closest('[style*=rotate]')) return;
    const r = el.getBoundingClientRect();
    if (r.width && (r.right > S.right + 1 || r.left < S.left - 1)) out.push('FAIL overflow-x: ' + (el.className||el.tagName) + ' "' + (el.textContent||'').trim().slice(0,40) + '"');
    if (el.children.length === 0 && el.scrollWidth > el.clientWidth + 2 && getComputedStyle(el).whiteSpace === 'nowrap') out.push('FAIL clipped: "' + (el.textContent||'').trim().slice(0,40) + '"');
  });
  const T=[...document.querySelectorAll('[data-txt]')].map(e=>[e,e.getBoundingClientRect()]);
  const G=[...document.querySelectorAll('[data-gfx]')].map(e=>[e,e.getBoundingClientRect()]);
  for (const [te,t] of T) for (const [ge,g] of G) { if (te.contains(ge)||ge.contains(te)) continue;
    const ox=Math.min(t.right,g.right)-Math.max(t.left,g.left), oy=Math.min(t.bottom,g.bottom)-Math.max(t.top,g.top);
    if (ox>2&&oy>2) out.push('FAIL text-graphic overlap: "' + (te.textContent||'').trim().slice(0,30) + '" ' + Math.round(ox)+'x'+Math.round(oy)+'px'); }
  const gl=[...document.querySelectorAll('[data-gfx]')];
  for (let a=0;a<gl.length;a++) for (let b=a+1;b<gl.length;b++){
    if (gl[a].parentElement!==gl[b].parentElement) continue;
    const r1=gl[a].getBoundingClientRect(), r2=gl[b].getBoundingClientRect();
    const ox=Math.min(r1.right,r2.right)-Math.max(r1.left,r2.left), oy=Math.min(r1.bottom,r2.bottom)-Math.max(r1.top,r2.top);
    if (ox>12&&oy>12) out.push('FAIL graphics overlap '+Math.round(ox)+'x'+Math.round(oy)+'px'); }
  const foot = document.querySelector('.foot').getBoundingClientRect();
  const kids = [...document.querySelector('.s').children].filter(e => !e.classList.contains('foot') && getComputedStyle(e).position !== 'absolute');
  const last = Math.max(...kids.map(e => e.getBoundingClientRect().bottom));
  if (last > foot.top - 8) out.push('FAIL footer overlap: content ends ' + Math.round(last - foot.top + 8) + 'px into footer');
  out.push('info gap above footer ' + Math.round(foot.top - last) + 'px');
  return out;
}"""

def render_v2(f, content, outdir, country, url, style, meta):
    """Render 5 slides; raise RuntimeError naming the exact failing slide
    and element when visual QA fails (preview is then never sent)."""
    from playwright.sync_api import sync_playwright
    v = V2(f, content, country, url, style, meta)
    pages = v.pages()
    f["_graphic"] = {"motif": v.motif, "palette": v.P["name"],
                     "cover": getattr(v, "cover_name", "")}
    f["_rendered"] = True
    files, fails = [], []
    print(f"v2 render style={style} palette={v.P['name']} motif={v.motif} "
          f"cover={'calendar' if meta.get('is_list') else 'certificates' if meta.get('is_course') else getattr(v, 'cover_name', '?')}")
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=1)
        for i, h in enumerate(pages, 1):
            with open(os.path.join(outdir, f"v2-slide-{i}.html"), "w") as fh:
                fh.write(h)
            pg.set_content(h); pg.wait_for_timeout(200)
            qa = pg.evaluate(QA_JS)
            for line in qa:
                print(f"  v2 QA slide {i}: {line}")
                if line.startswith("FAIL"):
                    fails.append(f"slide {i}: {line[5:]}")
            path = os.path.join(outdir, f"post-{i}.png")
            pg.screenshot(path=path); files.append(path)
        b.close()
    if fails:
        raise RuntimeError("v2 visual QA FAILED, preview not sent:\n  " + "\n  ".join(fails))
    return files
