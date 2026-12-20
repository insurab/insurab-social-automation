#!/usr/bin/env python3
"""Fetch Insurab article facts, render chosen style, send JPGs to
Cloudflare Worker KV, send preview back to the Cloudflare Worker.
Facts come only from the article page. Nothing is posted here.
Carousel content follows styles/skills/insurab-carousel/SKILL.md:
fixed render.py layout, only the content JSON changes."""
import base64, hashlib, html, json, os, re, sys, urllib.request

URL = os.environ.get("ARTICLE_URL", ""); STYLE = os.environ.get("STYLE", "carousel")
JOB = os.environ.get("JOB_ID", "")

def fetch(u):
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")

def clean(fragment):
    t = re.sub(r"<script.*?</script>|<style.*?</style>", " ", fragment, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return re.sub(r"\s+", " ", t).strip()

def short(s, n=64):
    s = re.sub(r"\s+", " ", (s or "")).strip(" .")
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0].rstrip(" ,;:")
    return cut

def first_sentence(s, n=64):
    s = re.sub(r"\s+", " ", (s or "")).strip()
    parts = re.split(r"(?<=[.!?])\s+", s)
    s = parts[0] if parts else s
    for sep in (", and ", ", or ", ", because ", " because ", ", so ", "; ", " with no ", " with very "):
        if sep in s and len(s.split(sep)[0]) >= 28:
            s = s.split(sep)[0]; break
    out = short(s, n)
    return re.sub(r"\s+(and|or|the|a|an|to|of|with|as|by|for)$", "", out)

# Accent colours from SKILL.md (funder wins over country)
FUNDER_THEME = [
    ("chevening", "#8c1c3d"), ("fulbright", "#1f3a8a"), ("erasmus", "#1c3f94"),
    ("european union", "#1c3f94"), ("daad", "#0a3d7c"), ("rotary", "#17458f"),
    ("united nations", "#1d6fb8"), ("google", "#1a73e8"), ("microsoft", "#0067b8"),
    ("amazon", "#b45309"), ("ibm", "#1f4fb8"),
]
COUNTRY_THEME = {
    "qatar": "#8a1538", "uae": "#0b6b3a", "united arab emirates": "#0b6b3a",
    "saudi arabia": "#006c35", "oman": "#a3162a", "kuwait": "#0b6b3a",
    "bahrain": "#a3162a", "turkey": "#b3122e", "türkiye": "#b3122e",
    "china": "#b01c24", "japan": "#a8183a", "south korea": "#003478",
    "korea": "#003478", "malaysia": "#1a2a7a", "singapore": "#c8102e",
    "taiwan": "#1b3a8a", "uk": "#1c2f6e", "united kingdom": "#1c2f6e",
    "ireland": "#0b6b3a", "germany": "#0a3d7c", "france": "#1b3a8a",
    "italy": "#00794b", "netherlands": "#c2410c", "sweden": "#005b99",
    "norway": "#b5122e", "denmark": "#b5122e", "switzerland": "#c8102e",
    "hungary": "#2f6b44", "russia": "#1c3d8f", "usa": "#1f3a8a",
    "united states": "#1f3a8a", "canada": "#b01229", "australia": "#00205b",
    "new zealand": "#0a2a5e", "pakistan": "#01411c", "india": "#c2410c",
    "bangladesh": "#0b6b3a", "egypt": "#a3162a", "europe": "#1c3f94",
}

def sections(page):
    """Map lowercased h2 heading -> raw HTML until next h2."""
    out, parts = {}, re.split(r"(<h2[^>]*>.*?</h2>)", page, flags=re.S | re.I)
    for i in range(1, len(parts) - 1, 2):
        out[clean(parts[i]).lower()] = parts[i + 1]
    return out

def list_items(fragment):
    items = [clean(x) for x in re.findall(r"<li[^>]*>(.*?)</li>", fragment or "", re.S | re.I)]
    return [x for x in items if 12 < len(x) < 400]

def section_items(sec, *needles):
    for head, body in sec.items():
        if any(n in head for n in needles):
            items = list_items(body)
            if items:
                return items
    return []

def summary_facts(page):
    text = clean(re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S | re.I))
    out = {}
    for key in ["Host", "Level", "What it covers", "Who can apply", "How to apply", "Deadline", "Status"]:
        m = re.search(rf"\b{re.escape(key)}:\s*(.+?)(?=\s+(?:Host|Level|What it covers|Who can apply|How to apply|Deadline|Status):|\s+[A-Z][a-z]+ is a\b|$)", text)
        if m:
            out[key] = short(m.group(1), 140)
    return out

def facts(page):
    sec = sections(page)
    out = summary_facts(page)
    m = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S | re.I) or re.search(r"<title>(.*?)</title>", page, re.S | re.I)
    if m and "<" in m.group(1):
        m = type("M", (), {"group": lambda self, i=1, _t=clean(m.group(1)): _t})()
    raw_title = html.unescape(m.group(1)).strip() if m else "Insurab opportunity"
    out["Title"] = raw_title.split("|")[0].strip()
    out["TitleTail"] = raw_title.split("|", 1)[1].strip() if "|" in raw_title else ""
    out["Benefits"] = section_items(sec, "benefit", "what it covers", "funding")
    out["Eligibility"] = section_items(sec, "eligib", "who can apply")
    out["Documents"] = section_items(sec, "document", "requirement")
    out["How"] = section_items(sec, "how to apply", "how to")
    # Important-dates table: event/date pairs
    dates = []
    for head, body in sec.items():
        if "date" in head or "deadline" in head:
            cells = [clean(c) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", body, re.S | re.I)]
            cells = [c for c in cells if c and c.lower() not in ("event", "date")]
            dates = [(cells[i], cells[i + 1]) for i in range(0, len(cells) - 1, 2)]
            if dates:
                break
    out["Dates"] = dates
    og = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)', page, re.I) \
        or re.search(r"<meta[^>]+property='og:image'[^>]+content='([^']+)", page, re.I)
    out["OgImage"] = html.unescape(og.group(1)) if og else ""
    intro = [clean(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", page, re.S | re.I)]
    out["Intro"] = next((p for p in intro if 60 < len(p) < 320 and "Home " not in p
                         and "WhatsApp" not in p), "")
    return out

def esc(s):
    return html.escape(s or "", quote=False)

def make_rows(items, limit=4, tags=None, skip_labels=()):
    rows, seen = [], set()
    for item in items:
        if len(rows) >= limit:
            break
        label, _, rest = item.partition(":")
        if not rest or len(label) > 34:
            label, rest = short(item, 40), ""
        label = label.strip()
        if label.lower() in seen or label.lower() in skip_labels:
            continue
        seen.add(label.lower())
        row = {"n": f"{len(rows)+1:02d}", "b": esc(short(label, 42)),
               "s": esc(first_sentence(rest, 66)) if rest else ""}
        if tags:
            t = tags(label.lower(), rest.lower(), len(rows))
            if t:
                row["tag"] = t
        rows.append(row)
    return rows

def benefit_tag(label, rest, i):
    if "not covered" in label:
        return ["t4", "Not covered"]
    if any(w in label + rest for w in ("tuition", "waiver", "fee")):
        return ["t1", "Tuition"]
    if any(w in label + rest for w in ("allowance", "stipend", "month", "salary")):
        return ["t1", "Monthly"]
    if "insurance" in label + rest:
        return ["t2", "Included"]
    return ["t2", "Included"] if i else ["t1", "Funded"]

def theme_for(f):
    blob = (f["Title"] + " " + f.get("Host", "") + " " + f.get("Intro", "")).lower()
    for name, colour in FUNDER_THEME:
        if name in blob:
            return colour
    for name in sorted(COUNTRY_THEME, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", blob):
            return COUNTRY_THEME[name]
    return "#0d5bb5"

def keyword_for(f):
    title = re.sub(r"\b(19|20)\d{2}\b", "", f["Title"])
    words = [w for w in re.findall(r"[A-Za-z]+", title)
             if w.lower() not in ("scholarship", "scholarships", "fellowship",
                                  "internship", "programme", "program", "fully",
                                  "funded", "study", "the", "for", "and", "with")]
    for w in words:
        if 3 <= len(w) <= 8:
            return w.upper()
    country = country_of(f)
    if country and 3 <= len(country.replace(" ", "")) <= 8:
        return country.replace(" ", "").upper()
    return "GUIDE"

def country_of(f):
    m = re.search(r"\bin\s+([A-Z][A-Za-z ]+?)(?:\s*\||$)", f["Title"])
    if m:
        return m.group(1).strip()
    blob = (f["Title"] + " " + f.get("Host", "") + " " + f.get("Intro", "")).lower()
    for name in sorted(COUNTRY_THEME, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", blob):
            return name.title()
    return ""

def short_date(s):
    m = re.search(r"(\d{1,2})\s+(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})", s or "")
    if m:
        return f"{int(m.group(1))} {m.group(2)[:3].upper()} {m.group(3)}"
    m = re.search(r"(January|February|March|April|May|June|July|August|September|October|November|December)\s+(\d{4})", s or "")
    if m:
        return f"{m.group(1)[:3].upper()} {m.group(2)}"
    return short(s, 18).upper()

def level_of(f):
    blob = (f.get("Level", "") + " " + f["Title"] + " " + f.get("Intro", "")).lower()
    for label, needles in [("Master&rsquo;s", ("master",)), ("PhD", ("phd", "doctoral")),
                           ("Bachelor&rsquo;s", ("bachelor", "undergraduate")),
                           ("Internship", ("internship",)), ("Fellowship", ("fellowship",))]:
        if any(n in blob for n in needles):
            return label
    return "International students"

# ---------- v7 hook engine: contrast/number/curiosity, verified facts only ----------
MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}

def _deadline_date(f):
    """First real date in Deadline, only if it is a stated deadline
    (not a past round mentioned for reference)."""
    text = f.get("Deadline", "")
    if "not yet announced" in text.lower():
        return None
    m = re.search(r"(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(20\d{2})",
                  text, re.I)
    if not m:
        return None
    from datetime import date
    try:
        return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    except ValueError:
        return None

def deadline_display(f):
    if "not yet announced" in f.get("Deadline", "").lower():
        m = re.search(r"expected in (" + "|".join(MONTHS) + r")\s+(20\d{2})",
                      f.get("Status", "") + " " + f.get("Intro", ""), re.I)
        return f"EXPECTED {m.group(1)[:3].upper()} {m.group(2)}" if m else "NOT ANNOUNCED"
    return short_date(f.get("Deadline", "")) or "OPEN NOW"

def _money_fact(f):
    blob = " ".join([f.get("TitleTail", ""), f.get("What it covers", ""),
                     f.get("Intro", "")] + f.get("Benefits", [])[:2])
    m = re.search(r"([€$£¥]\s?[\d,]+(?:\.\d+)?)\s*(?:/\s*month|per month|a month|monthly)", blob, re.I)
    if m:
        return re.sub(r"\s+", "", m.group(1)) + " a month"
    m = re.search(r"([\d,]{5,})\s*(KRW|USD|EUR|GBP|AED|QAR|SAR)\s*(?:monthly|per month|a month|stipend)", blob, re.I)
    if m:
        amount = int(m.group(1).replace(",", ""))
        pretty = f"{amount / 1_000_000:.2f}".rstrip("0").rstrip(".") + " million" \
            if amount >= 1_000_000 else f"{amount:,}"
        return f"{pretty} {m.group(2).lower()} a month"
    return ""

def hook_candidates(f, country, level_word):
    """v7: punchy contrast/number/curiosity hooks, verified facts only.
    Strongest first. Each: (formula, hook [[accent]], sub, badge_top, badge_bottom).
    No fake scarcity, no no-IELTS/no-fee/fully-funded unless explicit."""
    blob = " ".join([f["Title"], f.get("TitleTail", ""), f.get("Intro", ""),
                     f.get("What it covers", ""), f.get("Status", "")]
                    + f.get("Benefits", []) + f.get("Eligibility", [])).lower()
    place = (country or "").lower().replace("south korea", "korea")
    money = _money_fact(f)
    money_short = money.split(" a ")[0].replace(" million", "m") if money else ""
    money_disp = (money_short + " a month") if "million" in money else money
    conditional = bool(re.search(r"partial|nominat|merit basis|funding availability limits|tuition[^.]{0,40}up to|up to [\d,]+ [a-z]{3} per semester", blob))
    tuition_waived = bool(re.search(
        r"full tuition waiver|waives all tuition|tuition fees? (?:are )?waived|"
        r"100% tuition|tuition covered|covers tuition", blob)) and not conditional
    tuition_maybe = "tuition waiver" in blob or ("partial" in blob and "tuition" in blob)
    fully = "fully funded" in blob
    no_ielts = bool(re.search(
        r"no ielts (?:required|needed)|without ielts|ielts not required|"
        r"no english test required", blob))
    no_fee = bool(re.search(
        r"no application fee|application fee (?:is )?waived|free to apply", blob))
    is_open = f.get("Status", "").lower().startswith("open")
    from datetime import date
    dl = _deadline_date(f)
    days = (dl - date.today()).days if dl else None
    num = re.search(r"\b(\d{1,3})\s+(scholarships|programmes|programs|courses|"
                    r"fellowships|internships|universities|places)\b", blob)
    covered = [b for b in f.get("Benefits", [])
               if not b.lower().startswith("not covered")]
    extra = next((label for label, pat in [
        ("flights", r"airfare|flight|travel grant|travel allowance"),
        ("insurance", r"health insurance"),
        ("a language year", r"language training|language year"),
        ("housing", r"housing|accommodation")] if re.search(pat, blob)), "")
    identity = {"master's": "graduates", "phd": "graduates",
                "bachelor's": "school leavers"}.get(level_word, "")
    out = []
    if days is not None and 1 <= days <= 45 and money:
        out.append(("countdown-money",
                    f"{days} days to apply for [[{money_short}]]/month.",
                    "tuition waived too. swipe before the deadline."
                    if tuition_waived else
                    "swipe to check if you qualify before it closes.",
                    "tuition" if tuition_waived else "apply",
                    "waived" if tuition_waived else "now"))
    if money and tuition_waived:
        out.append(("money-zero",
                    f"{money_disp}. tuition: [[zero]].",
                    "and that is not the whole list. swipe to see it all.",
                    f"{days} days" if days is not None and 1 <= days <= 90 else "tuition",
                    "left" if days is not None and 1 <= days <= 90 else "waived"))
    if money and extra:
        out.append(("money-plus",
                    f"{money_disp}. [[{extra}]] included.",
                    "swipe to see exactly what is covered — and what is not.",
                    "tuition" if tuition_waived else "funded",
                    "waived" if tuition_waived else "place"))
    if tuition_maybe and conditional:
        out.append(("conditional-waiver",
                    "full tuition waiver. [[if]] your department picks you.",
                    "admission first, nomination second. swipe for both steps.",
                    "apply" if is_open else "tuition",
                    "now" if is_open else "waiver"))
    if tuition_waived:
        out.append(("loss-zero",
                    f"your tuition bill could be [[zero]].",
                    f"{money_disp} on top. swipe for the full list."
                    if money else "swipe to see who qualifies.",
                    money_short or "tuition",
                    "a month" if money else "waived"))
    if identity and place and (money or tuition_waived or tuition_maybe):
        out.append(("identity",
                    f"{identity}: {place} is funding your [[next]] move.",
                    "swipe to check the degree, deadline and documents.",
                    money_short or "tuition",
                    "a month" if money else "waiver"))
    if len(covered) >= 3 and (money or tuition_waived):
        out.append(("secret-list",
                    "the funding list is [[better]] than you think.",
                    "swipe through every benefit — and the honest not-covered part.",
                    money_short or "funded",
                    "a month" if money else "place"))
    if num:
        out.append(("number",
                    f"[[{num.group(1)}]] {num.group(2)}. one deadline.",
                    "swipe through them before applications close.",
                    num.group(1), num.group(2)))
    if no_ielts:
        out.append(("no-ielts",
                    "no ielts. still [[funded]]." if (money or tuition_waived)
                    else f"study in {place or 'abroad'}. [[no]] ielts needed.",
                    "yes, really. swipe to check the other rules.",
                    "no ielts", "needed"))
    if no_fee:
        out.append(("no-fee",
                    "application fee: [[zero]].",
                    "swipe for the deadline and documents.",
                    "apply", "free"))
    if fully and place:
        out.append(("fully-funded",
                    f"fully [[funded]] in {place}.",
                    "swipe for benefits, eligibility and the deadline.",
                    "fully", "funded"))
    if money and place:
        out.append(("money",
                    f"[[{money_short}]] a month to study in {place}.",
                    "swipe to see what else is covered.",
                    "paid", "monthly"))
    if tuition_waived:
        out.append(("stop-paying",
                    f"stop [[paying]] for your {level_word}.",
                    "tuition is waived. swipe for the full funding list.",
                    "tuition", "waived"))
    elif tuition_maybe and place:
        out.append(("tuition-maybe",
                    f"{place} could [[waive]] your tuition.",
                    "full or partial waiver. swipe to see who gets picked.",
                    "tuition", "waiver"))
    if place and (money or tuition_waived):
        out.append(("country-pays",
                    f"{place} will [[pay]] for your {level_word}.",
                    "swipe to see exactly what is covered — and what is not.",
                    money_short or "funded",
                    "a month" if money else "place"))
    if is_open and place:
        out.append(("applications-open",
                    f"applications are [[open]] for {place}.",
                    "swipe to check the deadline and documents.",
                    "apply", "now"))
    if place:
        out.append(("study-funded",
                    f"study in {place}, [[funded]]"
                    + ("." if tuition_waived or money else " support."),
                    "swipe for benefits, eligibility and dates.",
                    "funded", "support"))
    return out

def pick_hook(f, country, level_word, url=""):
    cands = hook_candidates(f, country, level_word)
    if not cands:
        return None
    top = cands[:4]  # rotate only among the strongest eligible formulas
    weights = [4, 3, 2, 1][:len(top)]
    roll = int(hashlib.sha256(((url or f["Title"]) + "|hook-v7").encode())
               .hexdigest(), 16) % sum(weights)
    idx = next(i for i, w in enumerate(weights)
               if (roll := roll - w) < 0)
    formula, text, sub, b_top, b_bottom = top[idx]
    return {"formula": formula, "text": text, "sub": sub,
            "badge_top": b_top, "badge_bottom": b_bottom,
            "candidates": [c[0] for c in cands]}


def build_content(f):
    country, keyword = country_of(f), keyword_for(f)
    year = (re.search(r"\b(20\d{2})\b", f["Title"]) or [None, ""])[1]
    programme = short(re.sub(r"\b20\d{2}\b.*$", "", f["Title"]).strip(" -"), 30)
    money = ""
    m = re.search(r"([€$£¥]\s?[\d,]+(?:\.\d+)?\s*(?:/\s*Month|per month|a month)?)", f["TitleTail"] + " " + f.get("What it covers", ""), re.I)
    if m:
        money = re.sub(r"\s+", " ", m.group(1)).replace("/Month", " a month").replace("/ month", " a month")
    line1 = f"Study in {country}." if country else short(programme, 26) + "."
    line2 = (money + ".") if money else short(f.get("What it covers", "Funded place"), 30) + "."
    level_word = {"Master’s": "master's", "Master&rsquo;s": "master's",
                  "PhD": "phd", "Bachelor’s": "bachelor's",
                  "Bachelor&rsquo;s": "bachelor's"}.get(
                      level_of(f), "studies")
    hook = pick_hook(f, country, level_word, URL)
    slides = [{"type": "hook",
               "pill": esc(short(f"{programme} · {level_of(f).replace('&rsquo;', chr(39))} {year}".strip(), 44)),
               "line1": esc(line1), "line2": esc(line2),
               "date": esc(deadline_display(f)),
               "date_label": "Apply by" if _deadline_date(f) else "Applications",
               "sub": esc(hook["sub"] if hook else short(f.get("Intro", ""), 80)),
               "hook": hook,
               "sub_cta": "Read why &rarr;"}]
    if country.lower() == "qatar":
        slides[0]["flag"] = "qatar"

    benefits = [b for b in f["Benefits"]]
    covered = [b for b in benefits if not b.lower().startswith("not covered")]
    not_covered = [b for b in benefits if b.lower().startswith("not covered")]
    rows = make_rows(covered[:3] + not_covered[:1], 4, benefit_tag)
    if not rows and f.get("What it covers"):
        rows = make_rows([x.strip() for x in re.split(r",| and ", f["What it covers"]) if x.strip()], 4, benefit_tag)
    if rows:
        slides.append({"type": "rows", "plain": "What you", "accent": "get", "rows": rows})

    elig = [e for e in f["Eligibility"] if not e.lower().startswith(("not eligible", "not accepted", "degree level", "english exemption"))]
    # Prefer degree / English / nationality rows, keep article order otherwise
    def elig_rank(e):
        low = e.lower()
        for i, w in enumerate(("degree:", "english:", "nationality", "age", "experience")):
            if low.startswith(w):
                return i
        return 9
    rows = make_rows(sorted(elig, key=elig_rank), 3)
    if rows:
        slides.append({"type": "rows", "plain": "Who can", "accent": "apply", "rows": rows})

    rows = make_rows(f["How"], 3)
    if rows:
        slides.append({"type": "rows", "pill": "Good to know", "plain": "How it",
                       "accent": "works", "rows": rows})

    rows = make_rows(f["Documents"], 4)
    if rows and len(slides) < 6:
        slides.append({"type": "rows", "plain": "Documents", "accent": "needed",
                       "accent_style": "blue", "rows": rows})

    date_rows = []
    for event, when in f["Dates"]:
        if len(date_rows) >= 4:
            break
        low = event.lower()
        if "self-funded" in low or "semester" in low:
            continue
        tag = (["t4", "Deadline"] if "deadline" in low else
               ["t1", "Open"] if "open" in low else
               ["t2", "Result"] if "result" in low or "decision" in low else ["t3", "Note"])
        dated = short_date(when)
        if re.search(r"\d{4}", dated):
            b, sub = dated, short(event, 44)
        else:
            b, sub = short(event, 30), short(when, 52)
        date_rows.append({"n": f"{len(date_rows)+1:02d}", "b": esc(b),
                          "s": esc(sub), "tag": tag})
    if not date_rows and f.get("Deadline"):
        date_rows = [{"n": "01", "b": esc(short_date(f["Deadline"])),
                      "s": "Application deadline", "tag": ["t4", "Deadline"]}]
    if date_rows:
        slide = {"type": "dates", "plain": "Key", "accent": "dates", "rows": date_rows}
        if country.lower() == "qatar":
            slide["flag"] = "qatar"
        slides.append(slide)

    slides.append({"type": "cta", "keyword": keyword})
    return {"name": "post", "theme": theme_for(f), "slides": slides}, keyword

def caption(f, keyword):
    deadline = short_date(f.get("Deadline", ""))
    hook = f"🎓 {f['Title']}" + (f" — apply by {deadline.title()}." if deadline else ".")
    sentence = first_sentence(f.get("Intro", ""), 150) or short(f.get("What it covers", ""), 120)
    if sentence and not sentence.endswith("."):
        sentence += "."
    country = country_of(f).replace(" ", "")
    tags = ["#FullyFundedScholarship", "#Scholarships2027"]
    if country:
        tags.append(f"#StudyIn{country}")
    tags += ["#InternationalStudents", "#Scholarships"]
    credit = ""
    photo = f.get("_photo") or {}
    if photo.get("license", "").startswith("CC BY"):
        credit = f"\nPhoto: {photo.get('creator') or 'Wikimedia Commons'} / {photo['license']}"
    return (f"{hook}\n{sentence}\n"
            f"Comment {keyword} and I'll send you the link. 📩{credit}\n\n" + " ".join(tags[:5]))

def render_carousel(f, outdir="out"):
    import subprocess
    content, keyword = build_content(f)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "content.json"), "w") as fh:
        json.dump(content, fh, ensure_ascii=False, indent=1)
    try:
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
        from render_visual import render_visual_carousel
        files = render_visual_carousel(f, content, outdir, country_of(f), URL)
    except Exception as exc:
        print(f"visual renderer failed, falling back to blue-grid: {exc}")
        subprocess.run([sys.executable,
            "styles/skills/insurab-carousel/scripts/render.py",
            os.path.join(outdir, "content.json"), outdir], check=True)
        files = sorted(os.path.join(outdir, x) for x in os.listdir(outdir)
                       if x.endswith(".png"))
    return files, content, keyword

def main():
    f = facts(fetch(URL))
    if f.get("Status", "").lower().startswith("closed"):
        print("Article status closed, stopping"); sys.exit(1)
    os.makedirs("out", exist_ok=True)
    if STYLE in ("carousel", "carousel2"):
        files, _content, keyword = render_carousel(f)  # carousel2 template wiring: phase 2
    else:
        raise SystemExit(f"Renderer for style '{STYLE}' is phase 2. Facts OK: {json.dumps(f, default=str)[:300]}")
    from PIL import Image
    jpgs = []
    for x in files:
        y = x.rsplit(".", 1)[0] + ".jpg"
        Image.open(x).convert("RGB").save(y, quality=92); jpgs.append(y)
    images = [base64.b64encode(open(y, "rb").read()).decode() for y in jpgs]
    req = urllib.request.Request(os.environ["WORKER_URL"].rstrip("/") + "/preview-ready",
        data=json.dumps({"job_id": JOB, "images_b64": images, "caption": caption(f, keyword)}).encode(),
        headers={"content-type": "application/json", "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
                 "x-callback-secret": os.environ["CALLBACK_SECRET"]})
    print(urllib.request.urlopen(req, timeout=30).read().decode())

if __name__ == "__main__":
    main()
