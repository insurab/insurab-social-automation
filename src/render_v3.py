"""Insurab carousel v3 (30 Dec 2026), used by /carousel.

What changed from v2 (Khalid, 30 Dec 2026):
- Khalid sends the cover picture with /carousel (like /photo). It is cut
  out (isnet) and blended into the slide, or soft-blended when a clean
  cut is not possible. No picture -> a clean type-only cover.
- A new hook every post: surprise / news-style first, money last. The
  hook pattern AND the cover layout (A paper, B bold colour, C orbit)
  never repeat the last preview's (Worker /last-style).
- Slide structure is built from the post's own verified facts: two-award
  cards, a funded-seats slide, a fee or stipend number slide, a
  nomination slide, a timeline, only when the facts exist (5-7 slides).
- Only the Insurab logo. No word Free/article/guide. No official links.
- Facts come only from create_post (verified content rows + article
  facts). Visual QA in the browser; any failure raises and blocks the
  preview, with the exact slide and element.
"""
import base64, hashlib, html, io, os, re, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.join(HERE, "assets")
FONTS = os.path.join(ASSETS, "fonts")
LOGO_FILES = {"dark": "insurab-logo-so.png", "white": "insurab-logo-white-so.png"}
MODEL_URL = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx"
BANNED = re.compile(r"\b(free|articles?|guides?)\b", re.I)
LINKY = re.compile(r"https?://|www\.|\b[a-z0-9-]+\.(?:org|gov|edu|net|int|com|io|ac\.[a-z]{2})\b", re.I)
LAYOUTS = ("a", "b", "c")   # a paper, b bold colour, c orbit

# paper, ink, deep, acc, soft (accent on dark), tint
PALETTES = {
    "maroon": dict(paper="#F1E9DC", ink="#2B0F18", deep="#4A0E22", acc="#8A1538", soft="#F1BFA6", tint="#EAD7CF"),
    "swiss":  dict(paper="#EDF1F4", ink="#10233A", deep="#10233A", acc="#C8202F", soft="#FF8C8F", tint="#DCE4EC"),
    "navy":   dict(paper="#EEF0F3", ink="#0E1A2B", deep="#0F2440", acc="#1F4FB8", soft="#9CC0FF", tint="#DCE4F3"),
    "forest": dict(paper="#EEF0E8", ink="#132219", deep="#123D2C", acc="#1D7A4C", soft="#BFE3B3", tint="#DCE9DD"),
    "teal":   dict(paper="#ECF1EF", ink="#0F2221", deep="#0D3B3C", acc="#0B7A70", soft="#A9E6D9", tint="#D5EAE5"),
    "terra":  dict(paper="#F4EDE4", ink="#25160E", deep="#4F2412", acc="#B5501F", soft="#F6C38F", tint="#F0DCCB"),
    "lacquer": dict(paper="#F4EEE6", ink="#22130F", deep="#5E1410", acc="#B4261C", soft="#F5B9A4", tint="#F1DAD1"),
    "ocean":  dict(paper="#EDF2F3", ink="#0C1C24", deep="#0B3448", acc="#0F6E99", soft="#9FD6EE", tint="#D5E8F0"),
    "ink":    dict(paper="#F2EFEA", ink="#16161A", deep="#1B1B22", acc="#3A55D4", soft="#AFC0FF", tint="#E1E4F2"),
}
SISTER = {"maroon": "terra", "terra": "lacquer", "lacquer": "maroon", "swiss": "lacquer",
          "navy": "ocean", "ocean": "teal", "teal": "forest", "forest": "teal", "ink": "navy"}
COUNTRY_PAL = {
    "qatar": "maroon", "bahrain": "maroon", "switzerland": "swiss", "turkey": "lacquer", "türkiye": "lacquer",
    "china": "lacquer", "taiwan": "lacquer", "canada": "lacquer", "japan": "lacquer", "singapore": "lacquer",
    "uae": "forest", "united arab emirates": "forest", "saudi arabia": "forest", "oman": "forest",
    "pakistan": "forest", "italy": "forest", "ireland": "forest", "portugal": "forest", "hungary": "forest",
    "nigeria": "forest", "uk": "navy", "united kingdom": "navy", "usa": "navy", "united states": "navy",
    "germany": "ink", "europe": "navy", "france": "navy", "belgium": "ink", "netherlands": "ocean",
    "finland": "ocean", "sweden": "ocean", "norway": "navy", "denmark": "lacquer", "korea": "ocean",
    "south korea": "ocean", "australia": "ocean", "new zealand": "teal", "malaysia": "ocean",
    "thailand": "maroon", "india": "terra", "egypt": "terra", "morocco": "terra", "jordan": "terra",
    "spain": "terra", "south africa": "terra", "kenya": "terra", "austria": "maroon", "poland": "maroon",
}
COUNTRY_NAMES = sorted(COUNTRY_PAL, key=len, reverse=True)
CITIES = ["abu dhabi", "dubai", "sharjah", "doha", "riyadh", "jeddah", "istanbul", "london", "paris",
          "berlin", "munich", "tokyo", "seoul", "beijing", "shanghai", "hong kong", "geneva", "zurich",
          "vienna", "amsterdam", "toronto", "vancouver", "new york", "boston", "sydney", "melbourne",
          "kyoto", "budapest", "milan", "rome", "madrid", "barcelona", "lisbon", "brussels", "osaka",
          "singapore", "kuala lumpur", "bangkok", "baku", "cairo", "oxford", "cambridge"]
DISPLAY = {"uk": "the UK", "usa": "the USA", "uae": "the UAE", "united states": "the USA",
           "united kingdom": "the UK", "united arab emirates": "the UAE", "netherlands": "the Netherlands",
           "south korea": "Korea", "türkiye": "Türkiye", "turkey": "Türkiye", "new york": "New York",
           "hong kong": "Hong Kong", "abu dhabi": "Abu Dhabi", "kuala lumpur": "Kuala Lumpur",
           "saudi arabia": "Saudi Arabia", "new zealand": "New Zealand", "south africa": "South Africa"}

def un(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", str(s or "")))
    return re.sub(r"\s+", " ", s).replace("\u2019", "’").strip()

def esc(s):
    return html.escape(un(s))

def disp(place):
    p = (place or "").lower().strip()
    return DISPLAY.get(p, " ".join(w.capitalize() for w in p.split()))

def bare(place):
    return re.sub(r"^the\s+", "", disp(place))

def _data(path, mime):
    with open(path, "rb") as fh:
        return f"data:{mime};base64," + base64.b64encode(fh.read()).decode()

def font_css():
    out = []
    for fam, fn, w, st in (("I", "Inter.ttf", "100 900", "normal"),
                           ("N", "NotoSerifDisplay-BoldItalic.ttf", "400 900", "italic"),
                           ("P", "Poppins-ExtraBold.ttf", "800", "normal"),
                           ("P", "Poppins-Bold.ttf", "700", "normal"),
                           ("P", "Poppins-SemiBold.ttf", "600", "normal"),
                           ("P", "Poppins-Medium.ttf", "500", "normal")):
        out.append(f"@font-face{{font-family:'{fam}';src:url({_data(os.path.join(FONTS, fn), 'font/ttf')}) "
                   f"format('truetype');font-weight:{w};font-style:{st}}}")
    return "".join(out)

# ----------------------------------------------------------- the picture
def _model_path():
    p = os.environ.get("V3_MODEL") or os.path.expanduser("~/.u2net/isnet-general-use.onnx")
    if os.path.exists(p) and os.path.getsize(p) > 50_000_000:
        return p
    try:
        import urllib.request
        os.makedirs(os.path.dirname(p), exist_ok=True)
        urllib.request.urlretrieve(MODEL_URL, p + ".part")
        os.replace(p + ".part", p)
        return p
    except Exception as exc:
        print(f"v3: cut-out model not available ({exc}); soft blend instead")
        return None

def _mask(im):
    import numpy as np, onnxruntime as ort
    mp = _model_path()
    if not mp:
        return None
    s = ort.InferenceSession(mp, providers=["CPUExecutionProvider"])
    from PIL import Image
    x = np.asarray(im.resize((1024, 1024), Image.LANCZOS), dtype=np.float32) / 255 - .5
    o = s.run(None, {s.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0]
    o = (o - o.min()) / max(1e-6, o.max() - o.min())
    return np.asarray(Image.fromarray((o * 255).astype("uint8")).resize(im.size, Image.LANCZOS),
                      dtype=np.float32) / 255

def prepare_picture(path):
    """Return dict(uri, mode, box=(l,t,r,b) of opaque part as 0-1 fractions)
    or None. 'cut' = subject cut out with a soft bottom fade; 'blend' =
    the photo itself, faded in at the top and left (never a framed box)."""
    if not path or not os.path.exists(path):
        return None
    import numpy as np
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    im.thumbnail((1600, 1600))
    w, h = im.size
    mode, alpha = "blend", None
    try:
        m = _mask(im)
    except Exception as exc:
        print(f"v3: cut-out failed ({exc}); soft blend instead")
        m = None
    if m is not None:
        fg = float((m > .5).mean())
        soft = float(((m > .15) & (m < .85)).mean()) / max(fg, 1e-6)
        ys, xs = np.where(m > .5)
        tall = (ys.max() - ys.min()) / h if len(ys) else 0
        print(f"v3 picture: fg={fg:.2f} soft={soft:.2f} tall={tall:.2f}")
        if .06 < fg < .72 and soft < .3 and tall > .35:
            mode, alpha = "cut", m
    if mode == "cut":
        ys, xs = np.where(alpha > .5)
        t, b = max(0, ys.min() - 8), min(h, ys.max() + 8)
        l, r = max(0, xs.min() - 8), min(w, xs.max() + 8)
        a = alpha.copy()
        yy = np.arange(h)[:, None]
        if b >= h - 12:                      # subject touches the bottom: fade it out
            a *= np.clip((b - yy) / max(1, .2 * (b - t)), 0, 1)
        img = np.dstack([np.asarray(im), (a * 255).astype("uint8")])[t:b, l:r]
    else:
        # crop to a 1:0.92 window around the centre, fade top and left
        tw = min(w, int(h / .92)); th = min(h, int(tw * .92))
        l0, t0 = (w - tw) // 2, (h - th) // 2
        arr = np.asarray(im)[t0:t0 + th, l0:l0 + tw]
        yy = np.linspace(0, 1, th)[:, None]; xx = np.linspace(0, 1, tw)[None]
        a = np.clip(yy / .38, 0, 1) * np.clip(xx / .3, 0, 1) * np.clip((1 - yy) / .06, 0, 1)
        img = np.dstack([arr, (np.clip(a, 0, 1) * 255).astype("uint8")])
    out = Image.fromarray(img)
    out.thumbnail((1300, 1300))
    arr = np.asarray(out)[:, :, 3]
    ys, xs = np.where(arr > 110)
    H, W = arr.shape
    box = (xs.min() / W, ys.min() / H, (xs.max() + 1) / W, (ys.max() + 1) / H) if len(ys) else (0, 0, 1, 1)
    buf = io.BytesIO(); out.save(buf, "PNG", optimize=True)
    return {"uri": "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode(),
            "mode": mode, "box": box, "ratio": W / H}

# --------------------------------------------------------------- facts
class Facts:
    """Every word on the slides comes from here (article facts and the
    verified content rows) or from fixed template words."""
    def __init__(self, f, content, meta):
        self.f, self.c, self.m = f, content, meta
        cp = meta["cp"]
        self.cp = cp
        def _nf(t):
            t = cp._no_free(t)
            return t[:1].upper() + t[1:] if t[:1].islower() and not t.startswith(("e.g", "iOS")) else t
        self.no_free = _nf
        self.title = un(f.get("Title", ""))
        self.blob = un(" ".join([f.get("Title", ""), f.get("TitleTail", ""), f.get("Intro", ""),
                                 f.get("What it covers", ""), f.get("Who can apply", ""),
                                 f.get("How to apply", ""), f.get("Deadline", ""), f.get("Status", "")]
                                + list(f.get("Benefits", [])) + list(f.get("Eligibility", []))
                                + [un(x) for x in f.get("IntroParas", [])]))
        self.low = self.blob.lower()
        # positive benefit text only: "Not covered: ... health insurance" and
        # "does not mention ... insurance" never count as a benefit
        pos = [un(b) for b in f.get("Benefits", []) if not re.match(r"(?i)\s*not (covered|included)", un(b))]
        pos.append(un(f.get("What it covers", "")))
        sents = re.split(r"(?<=[.;])\s+", " ".join(pos))
        self.pos = " ".join(s for s in sents if not re.search(
            r"(?i)not covered|does not (?:mention|cover|include|state)|not mention|no (?:housing|insurance|stipend)|excluded|without", s)).lower()
        self.is_list = bool(meta.get("is_list"))
        self.is_course = bool(meta.get("is_course"))
        self.kind = self._kind()
        self.country = self._country()
        self.city = self._city()
        self.place = self.city or self.country
        self.host = self._host()
        self.levels = self._levels()
        self.name = self._name()
        self.dates = self._deadline_dates()
        self.fully = cp._ff(" ".join([f.get("Title", ""), f.get("TitleTail", ""), f.get("What it covers", "")]
                                      + list(f.get("Benefits", []))))
        self.tuition = bool(re.search(r"full tuition|tuition waiver|tuition (?:fees? )?(?:is |are )?(?:covered|waived|paid)|"
                                      r"pays (?:your |the )?(?:full )?tuition|covers (?:full |the )?tuition|100% tuition|tuition fees?:", self.pos))
        self.tuition_partial = bool(re.search(r"partial", self.low)) and self.tuition
        self.money = un(meta.get("money", "")) if not self._money_range() else ""
        self.nominated = self._nomination()
        self.seats = self._seats()
        self.fee = self._fee()
        self.no_ielts = bool(re.search(r"no ielts|without ielts|ielts (?:is )?not required|no english (?:language )?test|"
                                       r"no ielts, toefl|not need ielts|do not need ielts|does not require ielts", self.low))
        self.all_nat = bool(re.search(r"all nationalities|all countries|any country|any nationality|every country|open to applicants from all", self.low))
        self.course_counts = meta.get("course_counts")

    # -- basic facts
    def _kind(self):
        t = un(self.m.get("type", "")).lower()
        if self.is_course:
            return "courses"
        if self.is_list:
            return "list"
        for k in ("internship", "fellowship", "conference", "summer school", "exchange", "scholarship", "course"):
            if k in t:
                return k
        tl = self.title.lower()
        for k, word in (("summit", "summit"), ("forum", "forum"), ("program", "program"), ("camp", "camp")):
            if word in tl:
                return k
        return "scholarship" if t in ("master's", "phd", "bachelor's") else "program"

    def _country(self):
        if self.is_list:
            return ""
        raw = un(self.f.get("Host", ""))
        many = len([x for x in re.split(r",|\band\b", re.sub(r"\([^)]*\)", "", raw)) if x.strip()]) >= 3
        for src in ((self.title,) if many else (self.title, raw)):
            found = [c for c in COUNTRY_NAMES if re.search(rf"\b{re.escape(c)}\b", src, re.I)]
            found = [c for c in found if not any(c != d and c in d for d in found)]
            if len(found) == 1:
                return found[0]
            if len(found) > 1:
                return ""   # several countries (Amgen: Asia, Europe, the US and Canada)
        if many:
            return ""
        c = un(self.m.get("country", "")).lower()
        return c if c in COUNTRY_PAL else ""

    def _city(self):
        if self.is_list:
            return ""
        raw = un(self.f.get("Host", ""))
        many = len([x for x in re.split(r",|\band\b", re.sub(r"\([^)]*\)", "", raw)) if x.strip()]) >= 3
        src = (self.title + ("" if many else " | " + raw)).lower()
        for c in CITIES:
            if re.search(rf"\b{re.escape(c)}\b", src):
                return c
        return ""

    def _host(self):
        h = un(self.f.get("Host", ""))
        if not h and self.kind in ("course", "courses"):
            m = re.match(r"([A-Z][\w&.-]+(?:\s+[A-Z][\w&.-]+)?)\s+(?:Free|Online|Introduction|Cybersecurity|AI|Courses?|"
                         r"Social|Digital|Data|Python)\b", self.title)
            h = m.group(1) if m else ""
        h = re.split(r",|\s+\(|\s+with\s+|\s+in\s+(?=[A-Z])|\s+managed|\s+run by", h)[0].strip(" .")
        h = re.sub(r"\s+(Inc|Ltd|LLC|Foundation Inc)\.?$", "", h).strip()
        if len(h) > 34:
            ac = re.search(r"\(([A-Z][A-Za-z0-9&.-]{1,9})\)", un(self.f.get("Host", "")))
            h = ac.group(1) if ac and len(ac.group(1)) >= 3 else h
        if h.lower() in COUNTRY_PAL or h.lower() in CITIES or re.search(r"(?i)^(?:the )?government", h):
            return ""   # a country is a place, not an organisation that announces
        raw = un(self.f.get("Host", ""))
        if len([x for x in re.split(r",|\band\b", re.sub(r"\([^)]*\)", "", raw)) if x.strip()]) >= 3 or re.search(r"(?i)and more|and others", raw):
            return ""  # several providers or universities: never name only the first one
        return h if 3 <= len(h) <= 34 and not re.search(r"(?i)government of|ministry", h) else ""

    def _levels(self):
        src = (un(self.f.get("Level", "")) + " " + self.title).lower()
        out = [n for k, n in (("bachelor", "Bachelor’s"), ("undergraduate", "Bachelor’s"),
                              ("master", "Master’s"), ("phd", "PhD"), ("doctor", "PhD")) if k in src]
        return list(dict.fromkeys(out))

    def _name(self):
        t = re.split(r"\s+\|\s+|\s+[–-]\s+", self.title)[0]
        t = re.sub(r"\s+in\s+(?:the\s+)?[A-Z][\w ]+$", "", t).strip()
        t = re.sub(r"(?i)\s*\((?:fully funded|no fee)[^)]*\)", "", t)
        return self.no_free(t) if len(t) <= 52 else self.no_free(t[:52].rsplit(" ", 1)[0])

    def _deadline_dates(self):
        """All dates in the Deadline fact. A range ('15 January to 28 February
        2027, set by each programme') gives the earliest as the real first
        deadline, so no 'days left' is ever counted from the last date."""
        txt = un(self.f.get("Deadline", ""))
        txt = re.sub(r"\(.*?\)", " ", txt)
        out = []
        for d, mo, y in re.findall(r"\b(\d{1,2})\s+([A-Z][a-z]+)\s*(20\d\d)?", txt):
            if mo.lower() in self.cp.MONTHS:
                out.append([int(d), self.cp.MONTHS[mo.lower()], int(y) if y else None])
        last_y = next((x[2] for x in reversed(out) if x[2]), None)
        res = []
        for d, mo, y in out:
            try:
                res.append(datetime.date(y or last_y, mo, d))
            except Exception:
                pass
        today = self.m.get("today")
        res = sorted(set(res))
        if today:
            res = [d for d in res if d >= today]   # never "Apply by" a closed cycle's date
        if re.search(r"(?i)not yet announced|expected|tied to|each (?:university|admission|programme|program|funder)'?s? deadline", txt) \
                and not re.search(r"(?i)\bto\b.*20\d\d.*set by each", txt):
            res = []   # no single real deadline to show
        return res

    def _money_range(self):
        return bool(re.search(r"[\d,]{3,}\s*(?:to|–|-)\s*[\d,]{3,}|up to|depending on|varies", self.pos))

    def _nomination(self):
        t = (un(self.f.get("How to apply", "")) + " " + self.low).lower()
        if re.search(r"department nominates|departments nominate|nominated by (?:the |your )?department", t):
            return "department"
        if re.search(r"university nominates|nominated by (?:the |your )?(?:home )?university", t):
            return "university"
        return ""

    def _seats(self):
        m = re.search(r"\b(\d[\d,]*)\s+(?:fully\s+)?funded\s+(?:seats|places|spots)(?:\s+out\s+of\s+(\d[\d,]*))?", self.low)
        if not m:
            return None
        total = m.group(2)
        if not total:
            t = re.search(rf"{re.escape(m.group(1))}\s+of\s+(?:the\s+)?(\d[\d,]*)\s+seats", self.low)
            total = t.group(1) if t else None
        return (m.group(1), total)

    def _fee(self):
        m = re.search(r"((?:usd|us\$|\$|qr|qar|eur|€|£|gbp|aed|sar)\s?[\d,]+(?:\.\d+)?)\s+(?:non-refundable\s+)?"
                      r"((?:universal\s+)?(?:evaluation|application|registration|processing|participation)\s+fee)", self.low)
        if not m:
            return None
        amount = m.group(1).upper().replace("US$", "USD ").replace("QAR", "QR")
        amount = re.sub(r"^(USD|QR|EUR|GBP|AED|SAR)(\d)", r"\1 \2", amount)
        return {"amount": amount, "name": m.group(2),
                "refund": bool(re.search(r"non-refundable|not refundable", self.low)),
                "even": bool(re.search(r"even if you are not selected", self.low))}

    # -- display helpers
    def level_text(self):
        L = self.levels
        return " and ".join([", ".join(L[:-1]), L[-1]]) if len(L) > 2 else " and ".join(L)

    def deadline_short(self):
        if not self.dates:
            d = un(self.m.get("deadline", ""))
            return d if re.match(r"^\d{1,2}\s+[A-Z][a-z]{2}\b.*20\d\d", d) else ""
        a, b = self.dates[0], self.dates[-1]
        if len(self.dates) > 1 and re.search(r"(?i)\bto\b|–|set by each|varies by|depending", un(self.f.get("Deadline", ""))):
            return f"{a.day} {a.strftime('%b')} – {b.day} {b.strftime('%b %Y')}"
        return f"{a.day} {a.strftime('%b %Y')}"

    def days(self):
        if not self.dates:
            return None
        return (self.dates[0] - self.m["today"]).days

    def kind_word(self, plural=False):
        k = {"summer school": "summer school", "program": "program", "camp": "camp", "summit": "summit",
             "forum": "forum", "list": "scholarship"}.get(self.kind, self.kind)
        if plural:
            return {"summer school": "summer schools", "courses": "courses", "exchange": "exchanges"}.get(k, k + "s")
        return {"courses": "course list"}.get(k, k)

# ---------------------------------------------------------------- hooks
def wrap(text, n=21, most=3):
    words, lines = text.split(), [""]
    for w in words:
        if lines[-1] and len(lines[-1]) + 1 + len(w) > n:
            lines.append(w)
        else:
            lines[-1] = (lines[-1] + " " + w).strip()
    return lines if len(lines) <= most else []

def hook_options(F):
    """(code, [lines], accent words, sub) built only from verified facts.
    Surprise / news first, money last. Codes are a-z, <= 9 letters."""
    o = []
    P = disp(F.place) if F.place else ""
    Pb = bare(F.place) if F.place else ""
    kw = F.kind_word()
    lv = F.level_text()
    if F.is_list:
        hk = (F.c["slides"][0].get("hook") or {})
        txt = un(re.sub(r"\[\[|\]\]", "", hk.get("text", "")))
        m = re.match(r"(\d+)\s+(\w+)\s+close in\s+([a-z]+)", txt, re.I)
        if m:
            o.append(("listnum", [f"{m.group(1)} {m.group(2)}", f"close in {m.group(3).capitalize()}."],
                      [m.group(1)], un(hk.get("sub", ""))))
        elif re.match(r"\d+\s+\w+", txt):
            n, w = re.match(r"(\d+)\s+(\w+)", txt).groups()
            o.append(("listsoon", [f"{n} {w}", "closing soon."], [n], un(hk.get("sub", ""))))
        return o
    if F.is_course and F.course_counts and F.course_counts[0]:
        total, cred = F.course_counts
        prov = F.host
        if total:
            o.append(("coursenum", [f"{total} online courses.", "Pick one today." if not cred else
                                    f"{cred} with a certificate."], [str(total)],
                      (f"From {prov}. " if prov else "") + "All self-paced." * bool(re.search(r"self-paced", F.low))))
            if prov and False:
                pass
            if prov:
                o.append(("coursenews", [f"{prov} is", f"offering {total} courses."], [prov.split()[0]],
                          "Online, at no cost to you." if re.search(r"no cost|no fee|at no charge|free", F.low) else ""))
        return o
    if F.is_course:
        if F.m.get("single_course") and Pb:
            o.append(("courseplace", [f"{Pb} is offering", "an online course."], [Pb],
                      "Certificate included." if "certificate" in F.pos else F.name + "."))
        if F.host and F.m.get("single_course"):
            hl = wrap(F.host + " is", 21, 2)
            if hl:
                o.append(("coursenew", hl + ["offering an", "online course."], [F.host.split()[0]],
                          "Certificate included." if "certificate" in F.pos else F.name + "."))
            hl = wrap(F.host, 21, 2)
            if hl:
                o.append(("courselaunch", hl + ["has launched", "an online course."], ["has launched"], F.name + "."))
        elif F.host:
            hl = wrap(F.host + " is", 21, 2)
            if hl:
                o.append(("coursenews", hl + ["offering online", "courses."], [F.host.split()[0]], F.name + "."))
        if F.m.get("single_course"):
            il = wrap(re.sub(r"\s+20\d\d$", "", F.name).strip(), 21, 3)
            if il:
                o.append(("isopen", il + ["is now open."], ["now open."], "Certificate included." if "certificate" in F.pos else ""))
        return o
    if not Pb and F.host and len(F.host) <= 18 and not F.is_course:
        o.append(("calling", [f"{F.host}", "is calling."], ["is calling."],
                  F.name + "." if F.name.lower() != F.host.lower() else ""))
    if F.host and F.kind in ("course",) or (F.m.get("single_course") and F.host):
        cert = "certificate" in F.pos
        hl = wrap(F.host + " is offering", 21, 2)
        if hl:
            o.append(("coursenew", hl + ["an online course."], [F.host.split()[0]],
                      "Certificate included." if cert else F.name + "."))
    if F.host and F.kind in ("scholarship", "fellowship", "internship", "exchange", "summer school") and not F.is_course:
        hl = wrap(F.host, 21, 2)
        art = "an" if F.kind_word()[:1] in "aeiou" else "a"
        if hl:
            o.append(("announced", hl + ["has announced", f"{art} {F.kind_word()}."], ["has announced"],
                      " ".join(x for x in [f"For {lv}." if lv else "", f"Apply by {F.deadline_short()}." if F.deadline_short() else ""] if x)))
    if Pb:
        sub = " ".join(x for x in [
            (f"{lv} {F.kind_word(True)}" if lv and F.kind == "scholarship" else F.name) +
            (f" at {F.host}." if F.host and F.host.lower() not in F.name.lower() and lv and F.kind == "scholarship"
             and re.search(r"(?i)universit|institute|college|school|academy", F.host) else "."),
        ] if x)
        o.append(("calling", [f"{Pb} is", "calling."], ["calling."], sub))
    if F.nominated and F.country:
        who = "Your department nominates you." if F.nominated == "department" else "Your university nominates you."
        o.append(("noform", [f"This {bare(F.country)}", f"{kw} has", "no form."], ["no form."],
                  (f"You apply for a {lv}. " if lv else "You apply for admission. ") + who))
    if F.seats and Pb:
        o.append(("seats", [f"{Pb} has", f"{F.seats[0]} funded", "seats."], [f"{F.seats[0]} funded"],
                  "One could be yours."))
    if len(F.levels) == 1 and F.place and (F.tuition or F.fully):
        ben = "Fully funded." if F.fully else ("Tuition waived." if not F.tuition_partial else "Tuition covered.")
        if F.tuition_partial and not F.fully:
            ben = ""
        if ben:
            o.append(("yours", [f"Your {F.levels[0]}.", f"In {Pb}.", ben], [f"{Pb}."],
                      F.name + "."))
    if F.host and F.kind in ("scholarship", "fellowship", "internship"):
        o.append(("news", [f"{F.host} is", f"offering {F.kind_word(True)}."], [F.host.split()[0]],
                  " ".join(x for x in [f"For {lv}." if lv else "", f"Apply by {F.deadline_short()}." if F.deadline_short() else ""] if x)))
    if F.no_ielts and F.all_nat and Pb:
        o.append(("anyone", [f"{Pb}.", "Any country.", "No IELTS."], ["No IELTS."], F.name + "."))
    if F.money and Pb and re.search(r"a (month|year|week)$", F.money):
        verb = {"internship": "Intern", "fellowship": "Research", "conference": "Go"}.get(F.kind, "Study")
        o.append(("moneylast", [f"{verb} in {Pb}.", f"Get {F.money}."], [F.money], F.name + "."))
    d = F.days()
    if d is not None and 2 <= d <= 7 and Pb:
        o.append(("lastcall", [f"{d} days left", f"for {Pb}’s", f"{kw}."], [f"{d} days"], F.name + "."))
    nm = re.sub(r"\s+20\d\d(?:[/–-]\d{2,4})?$", "", F.name).strip()
    il = wrap(nm, 21, 3)
    if il and F.kind not in ("courses", "list"):
        o.append(("isopen", il + [("are" if re.search(r"(?i)\b(scholarships|courses|programs|programmes|awards|grants|fellowships|internships|summits)\b", nm) else "is") + " now open."], ["now open."],
                  (f"Apply by {F.deadline_short()}." if F.deadline_short() else "")))
    nl = wrap(F.name + ".", 21, 2)
    if nl:
        o.append(("open", ["Applications", "are open for"] + nl, ["open"],
                  (f"Apply by {F.deadline_short()}." if F.deadline_short() else "")))
    return o

def pick(options, avoid, seed):
    options = [o for o in options if max(len(x) for x in o[1] if x) <= 21] or \
              [o for o in options if max(len(x) for x in o[1] if x) <= 26]
    if not options:
        return None
    # plain "Applications are open" / "... is now open" only when no
    # surprise or news hook (other than the last post's) can be written
    strong = [o for o in options if o[0] not in ("open", "isopen") and o[0] != avoid]
    if strong:
        options = strong
    roll = int(hashlib.sha256(seed.encode()).hexdigest(), 16)
    order = options[roll % len(options):] + options[:roll % len(options)]
    for x in order:
        if x[0] != avoid:
            return x
    return order[0]

# ---------------------------------------------------------------- render
CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:1080px;height:1350px;overflow:hidden}
.s{position:relative;width:1080px;height:1350px;overflow:hidden;padding:72px 76px;-webkit-font-smoothing:antialiased}
.light{background:var(--paper);color:var(--ink)}.dark{background:var(--deep);color:#F7F2EA}.bold{background:var(--acc);color:#fff}
.top{display:flex;justify-content:space-between;align-items:center;height:74px;position:relative;z-index:4}
.top img{height:70px;width:auto}.h{font-weight:600;font-size:26px;letter-spacing:.1px}
.eyebrow{margin-top:54px;font-weight:700;font-size:24px;letter-spacing:3px;text-transform:uppercase;opacity:.8;position:relative;z-index:3}
h1{font-weight:800;line-height:1.0;position:relative;z-index:3;white-space:nowrap}
.ed h1{font-family:'I';font-variation-settings:'opsz' 32;letter-spacing:-.045em}
.ed h1 em{font-family:'N';font-style:italic;font-weight:700;letter-spacing:-.02em;color:var(--acc)}
.mo h1{font-family:'P';letter-spacing:-.035em;line-height:1.04}
.mo h1 em{font-style:normal;color:var(--acc)}
.dark h1 em,.bold h1 em{color:var(--soft)}
.sub{font-size:36px;line-height:1.38;font-weight:500;margin-top:30px;position:relative;z-index:3;max-width:900px;text-wrap:pretty}
.ft{position:absolute;left:76px;right:76px;bottom:60px;display:flex;justify-content:space-between;align-items:flex-end;font-size:25px;line-height:1.36;z-index:4;font-weight:500}
.ft b{font-weight:700}
.arr{width:120px;height:2px;background:currentColor;position:relative;margin-bottom:16px;flex:none}
.arr:after{content:'';position:absolute;right:0;top:-8px;width:16px;height:16px;border-right:2px solid;border-top:2px solid;transform:rotate(45deg)}
.pic{position:absolute;z-index:2;display:block}
.orb{position:absolute;z-index:1;border-radius:50%;background:var(--acc)}
.rows{margin-top:52px}
.r{display:grid;grid-template-columns:1fr;gap:6px;border-top:2px solid var(--line);padding:24px 0}
.r:last-child{border-bottom:2px solid var(--line)}
.r b{font-size:41px;letter-spacing:-.02em;font-weight:700;line-height:1.15}
.r span{font-size:30px;line-height:1.32;opacity:.78}
.ed .r span{font-family:'I'}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:22px;margin-top:52px}
.grid>div{border-radius:24px;padding:30px 30px 32px;background:var(--card)}
.grid b{display:block;font-weight:800;font-size:36px;letter-spacing:-.02em;line-height:1.12}
.grid span{display:block;font-size:26px;line-height:1.3;margin-top:10px;opacity:.8}
.cards{display:grid;grid-template-columns:1fr 1fr;gap:24px;margin-top:56px}
.k{border-radius:26px;padding:42px 36px 40px}
.k small{font-size:24px;font-weight:600;opacity:.8;letter-spacing:.5px}
.k h3{font-size:50px;letter-spacing:-.03em;line-height:1.04;margin:14px 0 22px;font-weight:800}
.k p{font-size:30px;line-height:1.3;padding:18px 0;border-top:2px solid var(--kl)}
.tl{margin-top:56px}
.t{display:grid;grid-template-columns:260px 1fr;gap:28px;padding:30px 0;border-top:2px solid var(--line);align-items:center}
.t:last-child{border-bottom:2px solid var(--line)}
.t b{font-size:62px;font-weight:800;letter-spacing:-.04em;white-space:nowrap}
.t span{font-size:32px;line-height:1.3}
.big{font-weight:800;letter-spacing:-.06em;line-height:.92;white-space:nowrap}
.chips{display:flex;flex-wrap:wrap;gap:12px;margin-top:26px}
.chips i{font-style:normal;font-size:24px;font-weight:600;padding:12px 18px;border-radius:12px;background:var(--card)}
.dots{display:grid;gap:12px;margin-top:58px}.dots i{aspect-ratio:1;border-radius:50%;background:currentColor;opacity:.18}.dots i.on{background:var(--soft);opacity:1}
.kw{display:inline-block;background:var(--acc);color:#fff;border-radius:12px;padding:4px 18px;font-weight:700;letter-spacing:1px}
.bold .kw,.dark .kw{background:#fff;color:var(--acc)}
"""

class V3:
    def __init__(self, f, content, meta):
        self.F = Facts(f, content, meta)
        self.c, self.meta = content, meta
        F = self.F
        seed = meta.get("url") or F.title
        avoid_pal, avoid_cov = meta.get("avoid_palette"), meta.get("avoid_cover") or ""
        last_layout, last_hook = (avoid_cov[:1], avoid_cov[1:]) if avoid_cov[:1] in LAYOUTS else ("", "")
        pal = COUNTRY_PAL.get(F.country, None)
        if not pal:
            roll = int(hashlib.sha256((seed + "|pal").encode()).hexdigest(), 16)
            pal = list(PALETTES)[roll % len(PALETTES)]
        if pal == avoid_pal:
            pal = SISTER.get(pal, "navy")
        self.pal = pal
        self.P = dict(PALETTES[pal])
        roll = int(hashlib.sha256((seed + "|layout").encode()).hexdigest(), 16)
        lays = [x for x in LAYOUTS if x != last_layout]
        self.layout = lays[roll % len(lays)]
        self.hook = pick(hook_options(F), last_hook, seed + "|hook")
        if not self.hook:
            raise RuntimeError("v3: no hook can be written from this post's verified facts")
        # fonts: editorial (Inter + serif italic) for degree/fellowship
        # posts, modern (Poppins) for events, internships, courses; layout
        # B flips it so two posts in a row rarely share both.
        ed = F.kind in ("scholarship", "fellowship", "list")
        self.font = ("ed" if ed else "mo") if self.layout != "b" else ("mo" if ed else "ed")
        self.code = self.layout + self.hook[0]
        self.logo = {k: _data(os.path.join(ASSETS, v), "image/png") for k, v in LOGO_FILES.items()}
        self.pic = prepare_picture(meta.get("photo"))
        self.fonts = font_css()
        self.texts = []

    # -- frame
    def page(self, cls, inner, foot_left="", arrow=True):
        P = self.P
        line = "rgba(0,0,0,.16)" if cls == "light" else "rgba(255,255,255,.2)"
        card = "#FFFFFF" if cls == "light" else "rgba(255,255,255,.09)"
        logo = self.logo["dark" if cls == "light" else "white"]
        return f"""<!doctype html><html><head><meta charset="utf-8"><style>{self.fonts}
:root{{--paper:{P['paper']};--ink:{P['ink']};--deep:{P['deep']};--acc:{P['acc']};--soft:{P['soft']};--tint:{P['tint']};--line:{line};--card:{card};--kl:rgba(255,255,255,.22)}}
body{{font-family:{'I' if self.font == 'ed' else 'P'}}}
{CSS}</style></head><body><div class="s {cls} {self.font}">
<div class="top"><div class="h">@opportunities.arena</div><img src="{logo}" alt="Insurab"></div>
{inner}
<div class="ft"><div data-ft>{foot_left}</div>{'<div class="arr"></div>' if arrow else ''}</div>
</div></body></html>"""

    def h1(self, lines, accents, size, extra=""):
        out = []
        for ln in lines:
            t = esc(ln)
            for a in accents:
                ea = esc(a)
                if ea and ea in t:
                    t = t.replace(ea, f"<em>{ea}</em>", 1)
                    break
            out.append(t)
        return f'<h1 data-txt data-fit style="font-size:{size}px;{extra}">' + "<br>".join(out) + "</h1>"

    def picture(self, width, right=0, bottom=0, extra=""):
        if not self.pic:
            return ""
        b = self.pic["box"]
        return (f'<img class="pic" data-pic data-ratio="{self.pic["ratio"]:.4f}" data-box="{b[0]:.3f},{b[1]:.3f},{b[2]:.3f},{b[3]:.3f}" '
                f'src="{self.pic["uri"]}" style="right:{right}px;bottom:{bottom}px;width:{width}px;{extra}">')

    # -- slides
    def cover(self, n):
        F, (code, lines, acc, sub) = self.F, self.hook
        name = esc(F.name)
        dl = F.deadline_short()
        lay = self.layout
        if lay == "b":
            cls = "bold"
            w = 860 if (self.pic and self.pic["mode"] == "cut") else 940
            pic = self.picture(w, 0, -30, "-webkit-mask:linear-gradient(#000 80%,transparent 98%)")
            foot = f"<b>Apply by {esc(dl)}</b>" if dl and not F.is_list else f"<b>{name}</b>"
            size = 150
        elif lay == "c":
            cls = "light"
            pic = '<div class="orb" style="right:-130px;bottom:150px;width:640px;height:640px"></div>' + self.picture(780, 0, 0)
            foot = (f"<b>{name}</b>" + (f"<br>Closes {esc(dl)}" if dl and not F.is_list else ""))
            size = 122
        else:
            cls = "light"
            pic = self.picture(800, 0, -30)
            foot = f"<b>{name}</b>"
            size = 128
        if not self.pic:
            pic = ('<div class="orb" style="right:-220px;bottom:-200px;width:820px;height:820px;opacity:.95"></div>'
                   if lay != "b" else
                   '<div class="orb" style="right:-220px;bottom:-200px;width:820px;height:820px;background:rgba(255,255,255,.12)"></div>')
        inner = self.h1(lines, acc, size, "margin-top:58px") + (f'<div class="sub" data-txt>{esc(sub)}</div>' if sub else "") + pic
        return self.page(cls, inner, foot, arrow=not self.pic or lay == "b")

    def s_insight(self):
        F = self.F
        if F.nominated:
            who = "Your department" if F.nominated == "department" else "Your university"
            inner = (self.h1(["You apply for", "admission."], ["admission."], 132, "margin-top:150px")
                     + self.h1(["Then they", "nominate you."], ["nominate you."], 132, "margin-top:64px")
                     + f'<div class="sub" data-txt style="margin-top:64px">{who} picks the scholarship candidates from admitted students.</div>')
            return ("dark", inner, "")
        if F.seats and F.seats[1]:
            fund, total = F.seats
            try:
                ni, nt = int(fund.replace(",", "")), int(total.replace(",", ""))
            except ValueError:
                ni = nt = 0
            if 0 < ni < nt <= 400:
                cols = 25 if nt > 150 else 20 if nt > 60 else 10
                dots = "".join(f'<i class="{"on" if k < ni else ""}"></i>' for k in range(nt))
                crit = ""
                m = re.search(r"(?:panel|committee)\s+scores[^.]{0,40}?criteria:\s*([^.]+)\.", F.low)
                if m:
                    crit = f"A panel scores {m.group(1).strip()}."
                inner = (self.h1([f"{total} seats.", f"{fund} are funded."], [f"{fund} are funded."], 110, "margin-top:58px")
                         + f'<div class="dots" style="grid-template-columns:repeat({cols},1fr)">{dots}</div>'
                         + (f'<div class="sub" data-txt style="margin-top:48px">{esc(crit)}</div>' if crit else ""))
                return ("dark", inner, "")
        return None

    def rows_of(self, kind):
        for s in self.c["slides"]:
            if s.get("kind") == kind:
                return [r for r in s.get("rows", []) if un(r.get("b")) and un(r.get("s"))
                        and not BANNED.search(self.F.no_free(un(r.get("b")) + " " + un(r.get("s"))))], s
        return [], {}

    def s_benefits(self):
        F = self.F
        rows, s = self.rows_of("funding")
        if not rows:
            return None
        neg = [r for r in rows if re.match(r"(?i)not covered|not included", un(r["b"]))]
        pos = [r for r in rows if r not in neg]
        foot = ""
        if neg:
            foot = "Not covered: " + esc(F.no_free(un(neg[0]["s"])))
            if len(foot) > 120:
                foot = foot[:117].rsplit(" ", 1)[0] + "…"
        if F.is_list:
            head = self.h1(["Which one", "is yours?"], ["is yours?"], 118)
            body = '<div class="rows">' + "".join(
                f'<div class="r"><b data-txt>{esc(F.no_free(un(r["b"])))}</b><span data-txt>{esc(F.no_free(un(r["s"])))}</span></div>' for r in pos[:4]) + "</div>"
            return ("light", head + body, foot)
        awards = [r for r in pos if re.search(r"(?i)scholarship|award|grant|fellowship", un(r["b"]))]
        if len(awards) == 2:
            P = self.P
            cards = ""
            for i, r in enumerate(awards):
                hot = i == 0
                style = (f"background:{P['acc']};color:#fff" if hot else "background:#fff;color:" + P["ink"] + ";--kl:rgba(0,0,0,.12)")
                cards += (f'<div class="k" style="{style}"><small>Option {i + 1}</small>'
                          f'<h3 data-txt>{esc(F.no_free(un(r["b"])))}</h3><p data-txt>{esc(F.no_free(un(r["s"])))}</p></div>')
            head = self.h1(["Two awards.", "Know which."], ["Know which."], 116)
            return ("light", head + f'<div class="cards">{cards}</div>', foot)
        variants = [(["What you", "get."], ["get."]), (["What it", "covers."], ["covers."])]
        roll = int(hashlib.sha256((F.title + "|ben").encode()).hexdigest(), 16)
        lines, acc = variants[roll % 2]
        head = self.h1(lines, acc, 120)
        if len(pos) >= 3 and max(len(un(r["s"])) for r in pos) <= 70:
            body = '<div class="grid">' + "".join(
                f'<div><b data-txt>{esc(F.no_free(un(r["b"])))}</b><span data-txt>{esc(F.no_free(un(r["s"])))}</span></div>' for r in pos[:4]) + "</div>"
        else:
            body = '<div class="rows">' + "".join(
                f'<div class="r"><b data-txt>{esc(F.no_free(un(r["b"])))}</b><span data-txt>{esc(F.no_free(un(r["s"])))}</span></div>' for r in pos[:3]) + "</div>"
        return ("light", head + body, foot)

    def s_number(self):
        F = self.F
        if F.fee:
            fe = F.fee
            amt = fe["amount"]
            say = f"The {fe['name']} to apply."
            if fe["even"]:
                say = "You pay this fee even if you are not selected."
            note = " ".join(x for x in [f"It is the {fe['name']}" + (" and it is not refundable." if fe["refund"] else "."),
                                        ] if x)
            inner = (f'<div class="sub" data-txt style="margin-top:200px;font-weight:600">Know this before you apply</div>'
                     f'<h1 data-txt data-fit class="big" style="font-size:200px;margin-top:18px">{esc(amt)}</h1>'
                     + self.h1([say], [], 74, "margin-top:26px;line-height:1.12;white-space:normal")
                     + f'<div class="sub" data-txt style="margin-top:40px">{esc(note)}</div>')
            return ("bold", inner, "")
        if F.money and re.search(r"a (month|year|week)$", F.money):
            val, per = re.match(r"(.+?)\s+(a (?:month|year|week))$", F.money).groups()
            sent = next((s for s in re.split(r"(?<=[.;])\s+", F.pos) if val.lower().replace(" ", "") in s.replace(" ", "")), "")
            lab = "Monthly stipend" if "stipend" in sent and "month" in per else ("Allowance" if "allowance" in sent else "You receive")
            inner = (f'<div class="sub" data-txt style="margin-top:200px;font-weight:600">{lab}</div>'
                     f'<h1 data-txt data-fit class="big" style="font-size:210px;margin-top:18px">{esc(val)}</h1>'
                     + self.h1([per + "."], [per + "."], 96, "margin-top:20px"))
            return ("light", inner + self.picture(560, 0, -20), "")
        return None

    def s_elig(self):
        F = self.F
        rows, s = self.rows_of("eligibility")
        if not rows:
            return None
        variants = [(["Do you", "qualify?"], ["qualify?"]), (["Who can", "apply?"], ["apply?"]), (["Is this", "for you?"], ["for you?"])]
        roll = int(hashlib.sha256((F.title + "|elig").encode()).hexdigest(), 16)
        lines, acc = variants[roll % 3]
        docs = [un(d) for d in (s.get("documents") or [])
                if un(d).strip().lower().rstrip(".") not in ("if applicable", "other documents", "others", "etc", "other")
                and not BANNED.search(F.no_free(un(d)))][:4]
        body = '<div class="rows">' + "".join(
            f'<div class="r"><b data-txt>{esc(F.no_free(un(r["b"])))}</b><span data-txt>{esc(F.no_free(un(r["s"])))}</span></div>' for r in rows[:3]) + "</div>"
        if docs:
            body += ('<div class="sub" data-txt style="margin-top:34px;font-size:24px;font-weight:700;letter-spacing:2px;text-transform:uppercase;opacity:.7">Documents you need</div>'
                     + '<div class="chips">' + "".join(f"<i data-txt>{esc(F.no_free(d))}</i>" for d in docs) + "</div>")
        return ("light", self.h1(lines, acc, 120) + body, "")

    def s_dates(self):
        F = self.F
        rows, s = self.rows_of("dates")
        items = []
        for r in rows:
            m = re.search(r"\b(\d{1,2})\s+([A-Z][a-z]{2})[a-z]*\s+(20\d\d)", un(r["s"]))
            if m:
                items.append((f"{m.group(1)} {m.group(2)}", m.group(3), F.no_free(un(r["b"]))))
        if len(items) < 2:
            return None
        items = items[:4]
        years = {y for _, y, _ in items}
        body = '<div class="tl">' + "".join(
            f'<div class="t"><b data-txt style="color:{"var(--soft)" if i == 0 else "inherit"}">{esc(d)}</b><span data-txt>{esc(e)}</span></div>'
            for i, (d, y, e) in enumerate(items)) + "</div>"
        foot = f"All dates are in {years.pop()}." if len(years) == 1 else ""
        n = len(items)
        word = {2: "Two", 3: "Three", 4: "Four"}[n]
        return ("dark", self.h1([f"{word} dates.", "Mark them."], ["Mark them."], 120) + body, foot)

    def s_cta(self, n):
        F = self.F
        kw = esc(self.c.get("keyword", ""))
        P = F.place
        if P and not F.is_list:
            lines, acc = [f"{bare(P)} is", "waiting."], ["waiting."]
        else:
            lines, acc = ["Ready to", "apply?"], ["apply?"]
        inner = (self.h1(lines, acc, 148, "margin-top:84px")
                 + f'<div class="sub" data-txt style="margin-top:50px">Comment <span class="kw">{kw}</span> and we will<br>send you the link.</div>'
                 + self.picture(720, 0, -20))
        return self.page("light", inner, "<b>Save this post</b><br>and send it<br>to a friend.", arrow=False)

    def pages(self):
        plan = []
        ins = self.s_insight()
        if ins: plan.append(ins)
        for fn in (self.s_benefits, self.s_number, self.s_elig, self.s_dates):
            x = fn()
            if x: plan.append(x)
        n = len(plan) + 2
        out = [self.cover(n)]
        self.kinds = ["cover"]
        for cls, inner, foot in plan:
            out.append(self.page(cls, inner, foot))
            self.kinds.append("benefits" if "What you" in inner or "What it" in inner or "Two awards" in inner else "other")
        out.append(self.s_cta(n)); self.kinds.append("cta")
        return out

QA_JS = """
() => {
  const out = [], S = document.querySelector('.s').getBoundingClientRect();
  // auto-fit headings: widest line must fit 928px, total height reasonable
  document.querySelectorAll('[data-fit]').forEach(h => {
    let fs = parseFloat(getComputedStyle(h).fontSize), guard = 0;
    while ((h.scrollWidth > h.clientWidth + 1 || h.getBoundingClientRect().right > 1080 - 76) && fs > 56 && guard++ < 80) { fs -= 3; h.style.fontSize = fs + 'px'; }
  });
  const foot = document.querySelector('.ft').getBoundingClientRect();
  const fl = document.querySelector('[data-ft]').getBoundingClientRect();
  const T = [...document.querySelectorAll('[data-txt]')];
  // picture: shrink until its opaque part clears every text block
  const pic = document.querySelector('[data-pic]');
  const opaque = () => { if (!pic) return null; const r = pic.getBoundingClientRect(), b = pic.dataset.box.split(',').map(Number);
      return {l: r.left + r.width*b[0], t: r.top + r.height*b[1], r: r.left + r.width*b[2], b: r.top + r.height*b[3]}; };
  const hits = (o) => T.filter(e => { const t = e.getBoundingClientRect();
      if (!t.width || !t.height) return false;
      return Math.min(t.right, o.r) - Math.max(t.left, o.l) > 4 && Math.min(t.bottom, o.b) - Math.max(t.top, o.t) > 4; });
  const H = document.querySelector('h1[data-fit]');
  if (pic) { const b = pic.dataset.box.split(',').map(Number), ratio = parseFloat(pic.dataset.ratio);
    const tb = Math.max(...T.map(e => e.getBoundingClientRect().bottom));
    const off = parseFloat(pic.style.bottom) || 0;
    const hmax = (1350 + off - tb - 22) / Math.max(0.2, 1 - b[1]);
    if (pic.getBoundingClientRect().height > hmax) pic.style.width = Math.max(120, hmax * ratio) + 'px'; }
  const shrinkPic = (min) => { let g = 0; while (hits(opaque()).length && pic.getBoundingClientRect().width * 0.94 >= min && g++ < 40) { pic.style.width = (pic.getBoundingClientRect().width * 0.94) + 'px'; } };
  if (pic) { shrinkPic(520);
    let g2 = 0; while (H && hits(opaque()).length && parseFloat(getComputedStyle(H).fontSize) > 96 && g2++ < 20) { H.style.fontSize = (parseFloat(getComputedStyle(H).fontSize) * 0.94) + 'px'; }
    shrinkPic(430);
    let w = pic.getBoundingClientRect().width, o2 = opaque();
    if (o2.b - o2.t < 340) {   // no room: drop the picture on this slide, a colour shape instead
      out.push('info picture dropped on this slide (' + Math.round(o2.b - o2.t) + 'px tall)');
      const orb = document.createElement('div'); orb.className = 'orb';
      orb.style.cssText = 'right:-260px;bottom:-260px;width:760px;height:760px;opacity:.9' + (document.querySelector('.s').classList.contains('bold') ? ';background:rgba(255,255,255,.12)' : '');
      pic.replaceWith(orb);
    } else {
      // footer text that would sit on the photo is hidden (never text on a busy photo)
      const fe = document.querySelector('[data-ft]'), fr = fe.getBoundingClientRect();
      if (fr.width && Math.min(fr.right, o2.r) - Math.max(fr.left, o2.l) > 4 && Math.min(fr.bottom, o2.b) - Math.max(fr.top, o2.t) > 4) {
        fe.style.visibility = 'hidden'; out.push('info footer text hidden (on the picture)'); }
    }
    if (document.querySelector('[data-pic]')) { const hh = hits(opaque()); if (hh.length) out.push('FAIL text over picture: "' + hh[0].textContent.trim().slice(0, 40) + '"'); }
    out.push('info picture ' + Math.round(w) + 'px'); }
  for (const e of T) { const r = e.getBoundingClientRect();
    if (!r.width) continue;
    if (r.right > 1080 - 60 || r.left < 60) out.push('FAIL overflow-x: "' + e.textContent.trim().slice(0, 40) + '"');
    if (e.scrollWidth > e.clientWidth + 2 && getComputedStyle(e).whiteSpace === 'nowrap') out.push('FAIL clipped: "' + e.textContent.trim().slice(0, 40) + '"');
    if (r.bottom > foot.top - 14 && fl.height > 2) out.push('FAIL into footer: "' + e.textContent.trim().slice(0, 40) + '" by ' + Math.round(r.bottom - foot.top + 14) + 'px');
    if (r.bottom > 1350 - 60) out.push('FAIL below safe area: "' + e.textContent.trim().slice(0, 40) + '"'); }
  const h1 = document.querySelector('h1'); if (h1) { const lh = parseFloat(getComputedStyle(h1).fontSize);
    if (lh < 72) out.push('FAIL headline too small: ' + lh + 'px'); }
  return {qa: out, text: document.querySelector('.s').innerText};
}"""

def render_v3(f, content, outdir, meta):
    """Render 5-7 slides. Raises RuntimeError naming the slide and element
    when visual or text QA fails, so the preview is never sent."""
    from playwright.sync_api import sync_playwright
    v = V3(f, content, meta)
    pages = v.pages()
    F = v.F
    f["_graphic"] = {"palette": v.pal, "cover": v.code}
    f["_v3"] = {"hook": v.hook[0], "layout": v.layout, "font": v.font, "slides": len(pages),
                "picture": (v.pic or {}).get("mode", "none"), "texts": []}
    print(f"v3 render palette={v.pal} layout={v.layout} font={v.font} hook={v.hook[0]} "
          f"picture={(v.pic or {}).get('mode', 'none')} slides={len(pages)}")
    files, fails = [], []
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1080, "height": 1350}, device_scale_factor=1)
        for i, h in enumerate(pages, 1):
            with open(os.path.join(outdir, f"v3-slide-{i}.html"), "w") as fh:
                fh.write(h)
            pg.set_content(h); pg.wait_for_timeout(250)
            r = pg.evaluate(QA_JS)
            text = r["text"]
            f["_v3"]["texts"].append(text)
            for line in r["qa"]:
                print(f"  v3 QA slide {i}: {line}")
                if line.startswith("FAIL"):
                    fails.append(f"slide {i}: {line[5:]}")
            path = os.path.join(outdir, f"post-{i}.png")
            pg.screenshot(path=path); files.append(path)
        b.close()
    fails += [f"text: {x}" for x in text_qa(F, f["_v3"]["texts"], v.kinds)]
    if fails:
        raise RuntimeError("v3 visual QA FAILED, preview not sent:\n  " + "\n  ".join(fails))
    return files

def text_qa(F, texts, kinds=None):
    """Facts and wording on every slide."""
    bad = []
    rows_txt = " ".join(un(r.get("b", "")) + " " + un(r.get("s", ""))
                        for s in F.c["slides"] for r in s.get("rows", [])).lower()
    src = (F.blob + " " + rows_txt).lower()
    norm = lambda s: re.sub(r"[\s,]", "", s.lower())
    for i, t in enumerate(texts, 1):
        body = t.replace("@opportunities.arena", "")
        if BANNED.search(body):
            bad.append(f"slide {i}: banned word '{BANNED.search(body).group(0)}'")
        if LINKY.search(body):
            bad.append(f"slide {i}: link on slide '{LINKY.search(body).group(0)}'")
        for amt in re.findall(r"(?:USD|QR|EUR|GBP|AED|SAR|CNY|HUF|JPY|KRW|CHF|SGD|[$€£¥])\s?[\d,]+(?:\.\d+)?", body):
            num = re.sub(r"[^\d.]", "", amt)
            if num and norm(num) not in norm(src):
                bad.append(f"slide {i}: amount {amt} not in the post")
        if re.search(r"(?i)fully funded", body) and not F.fully and "fully funded" not in rows_txt:
            bad.append(f"slide {i}: 'fully funded' but the post does not say so")
        fund_txt = " ".join(un(r.get("b", "")) + " " + un(r.get("s", "")) for s in F.c["slides"]
                            if s.get("kind") == "funding" for r in s.get("rows", [])).lower()
        if (kinds or ["cover"])[i - 1] in ("cover", "benefits") and re.search(r"(?i)insurance", body) \
                and "insurance" not in F.pos and "insurance" not in fund_txt:
            bad.append(f"slide {i}: insurance shown but not a stated benefit")
        if re.search(r"\d+\s+days left", body):
            d = F.days()
            m = re.search(r"(\d+)\s+days left", body)
            if d is None or int(m.group(1)) != d:
                bad.append(f"slide {i}: days left {m.group(1)} != first deadline {d}")
    if not any("Comment" in t for t in texts[-1:]):
        bad.append("last slide: no Comment KEYWORD line")
    return bad
