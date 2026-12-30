#!/usr/bin/env python3
"""Fetch Insurab article facts, render chosen style, send JPGs to
Cloudflare Worker KV, send preview back to the Cloudflare Worker.
Facts come only from the article page. Nothing is posted here.
Carousel content follows styles/skills/insurab-carousel/SKILL.md:
fixed render.py layout, only the content JSON changes."""
import base64, hashlib, html, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request

URL = os.environ.get("ARTICLE_URL", ""); STYLE = os.environ.get("STYLE", "carousel")
JOB = os.environ.get("JOB_ID", "")

CHROME_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
             "AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/131.0.0.0 Safari/537.36")

def _fetch_once(u, timeout=20, min_len=500):
    req = urllib.request.Request(u, headers={
        "User-Agent": CHROME_UA,
        "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        charset = resp.headers.get_content_charset() or "utf-8"
    text = raw.decode(charset, "ignore")
    if len(text.strip()) < min_len:
        raise OSError(f"short response ({len(text.strip())} chars) from {u}")
    return text

def _fetch_retry(u, attempts=4, timeout=20, min_len=500, label="article"):
    """Retry transient network failures (e.g. 'Network is unreachable'
    from the GitHub runner) 4x with 1s/2s/4s backoff."""
    last = None
    for i in range(attempts):
        try:
            return _fetch_once(u, timeout=timeout, min_len=min_len)
        except Exception as exc:  # URLError/OSError/timeout/HTTP errors
            last = exc
            print(f"fetch {label} attempt {i + 1}/{attempts} failed: {exc}")
            # A definitive 4xx (except 403/408/429) will not heal by
            # retrying; go straight to the next fallback instead.
            if (isinstance(exc, urllib.error.HTTPError)
                    and exc.code < 500 and exc.code not in (403, 408, 429)):
                break
            if i < attempts - 1:
                time.sleep(2 ** i)  # 1s, 2s, 4s
    raise last

def _looks_like_article(page):
    low = (page or "").lower()
    return len(page or "") > 1000 and ("<h1" in low or "og:title" in low)

def _wp_post_to_html(post):
    """Rebuild an article page facts() can parse from a WP REST post:
    title as h1/title, excerpt as intro paragraph, content.rendered
    (h2 sections, lists, dates table) as the body, og:image meta."""
    title = ((post.get("title") or {}).get("rendered") or "").strip()
    content = ((post.get("content") or {}).get("rendered") or "").strip()
    excerpt = ((post.get("excerpt") or {}).get("rendered") or "").strip()
    og = ""
    yoast = post.get("yoast_head_json") or {}
    if yoast.get("og_image"):
        og = (yoast["og_image"][0] or {}).get("url", "")
    if not og:
        media = ((post.get("_embedded") or {}).get("wp:featuredmedia") or [])
        if media:
            og = media[0].get("source_url", "")
    meta = (f'<meta property="og:image" content="{html.escape(og, quote=True)}">'
            if og else "")
    return (f"<html><head><title>{title}</title>{meta}</head><body>"
            f"<h1>{title}</h1>{excerpt}{content}</body></html>")

def _wp_rest_fetch(u):
    """Fallback: WordPress REST by slug, then wp-json search by slug.
    Returns article HTML or '' if REST has no matching post."""
    parsed = urllib.parse.urlparse(u)
    slug = urllib.parse.unquote(parsed.path.strip("/").split("/")[-1]) \
        if parsed.path.strip("/") else ""
    if not slug or not parsed.netloc:
        return ""
    origin = f"{parsed.scheme}://{parsed.netloc}"
    errors = []
    for post_type in ("posts", "pages"):
        endpoint = (f"{origin}/wp-json/wp/v2/{post_type}"
                    f"?slug={urllib.parse.quote(slug)}&_embed=1")
        try:
            data = json.loads(_fetch_retry(endpoint, min_len=2,
                                           label=f"wp-json {post_type} slug"))
        except Exception as exc:
            errors.append(f"{post_type} slug: {exc}")
            if isinstance(exc, urllib.error.URLError) and not isinstance(
                    exc, urllib.error.HTTPError):
                # Host unreachable: pages/search on the same origin
                # will fail the same way; move to http/host fallback.
                raise OSError("; ".join(errors))
            continue
        if isinstance(data, list) and data:
            page = _wp_post_to_html(data[0])
            if _looks_like_article(page):
                print(f"fetch ok via wp-json {post_type}?slug={slug}")
                return page
    # Search fallback (custom post types, slug lookup missed): search
    # by the slug words, prefer the result whose URL ends with the slug.
    terms = urllib.parse.quote(slug.replace("-", " "))
    endpoint = f"{origin}/wp-json/wp/v2/search?search={terms}&per_page=10"
    try:
        results = json.loads(_fetch_retry(endpoint, min_len=2,
                                          label="wp-json search slug"))
    except Exception as exc:
        errors.append(f"search slug: {exc}")
        results = []
    if isinstance(results, list) and results:
        pick = next((r for r in results
                     if urllib.parse.urlparse(r.get("url", "")).path
                     .strip("/").split("/")[-1] == slug), results[0])
        subtype = pick.get("subtype") or "post"
        for rest_base in (subtype + "s", subtype):
            endpoint = (f"{origin}/wp-json/wp/v2/{rest_base}"
                        f"/{pick.get('id')}?_embed=1")
            try:
                post = json.loads(_fetch_retry(endpoint, min_len=2,
                                               label="wp-json search item"))
            except Exception as exc:
                errors.append(f"search item: {exc}")
                continue
            if isinstance(post, dict) and post.get("content"):
                page = _wp_post_to_html(post)
                if _looks_like_article(page):
                    print(f"fetch ok via wp-json search slug={slug}")
                    return page
    if errors:
        raise OSError("; ".join(errors))
    return ""

def fetch(u):
    """Article HTML with resilience for runner network failures:
    direct (4x backoff, Chrome UA) -> WP REST wp-json slug/search ->
    http:// direct + REST -> www/non-www host toggle."""
    errors = []
    candidates = [u]
    parsed = urllib.parse.urlparse(u)
    if parsed.scheme == "https":
        candidates.append(urllib.parse.urlunparse(parsed._replace(scheme="http")))
    host = parsed.hostname or ""
    if host:
        alt_host = host[4:] if host.startswith("www.") else "www." + host
        netloc = alt_host + (f":{parsed.port}" if parsed.port else "")
        candidates.append(urllib.parse.urlunparse(parsed._replace(netloc=netloc)))
    for i, candidate in enumerate(candidates):
        # Direct page first, then its WP REST equivalent, per candidate
        # (https, then http, then alternate host).
        try:
            page = _fetch_retry(candidate, label="article")
            if not _looks_like_article(page):
                raise OSError("response is not an article page "
                              "(challenge/empty?)")
            print(f"fetch ok via {candidate}")
            return page
        except Exception as exc:
            errors.append(f"{candidate}: {exc}")
        try:
            page = _wp_rest_fetch(candidate)
            if page:
                return page
            errors.append(f"{candidate} wp-json: no matching post")
        except Exception as exc:
            errors.append(f"{candidate} wp-json: {exc}")
        if i == 0 and len(candidates) > 1:
            print("direct fetch failed, trying http/host fallbacks")
    raise OSError(f"article fetch failed for {u}: " + " | ".join(errors))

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

BAD_ENDING = re.compile(
    r"\b(and|or|the|a|an|to|of|with|as|by|for|in|on|at|from|that|which|"
    r"because|so|but|if|when|than|into|per)$", re.I)
HEDGE = re.compile(r"\bin most (programs|programmes|cases)\b|"
                   r"\bmost (programs|programmes|nationalities)\b|"
                   r"\busually\b|\bgenerally\b", re.I)

def validate_line(s, max_len=110):
    """v8 read-through QA: reject truncated/duplicated/hedged lines."""
    t = re.sub(r"<[^>]+>", "", html.unescape(s or "")).strip()
    if not t:
        return "empty"
    if len(t) > max_len:
        return f"too long ({len(t)}>{max_len})"
    if BAD_ENDING.search(t.rstrip(".!?")):
        return "ends mid-phrase"
    if HEDGE.search(t):
        return "hedge filler"
    words = re.findall(r"[a-z0-9]+", t.lower())
    # duplicated fragment: same 2-word pair twice in a row-ish, e.g.
    # 'check eligibility first. first, confirm' / 'prepare documents. next, gather'
    for i in range(len(words) - 3):
        if words[i:i + 2] == words[i + 2:i + 4]:
            return "duplicated fragment"
    if re.search(r"\b(first|next|then|finally)[.,]?\s+(first|next|then)\b", t, re.I):
        return "duplicated fragment"
    if t.count("(") != t.count(")"):
        return "unbalanced bracket (cut-off time?)"
    return ""

_FF_NEG = re.compile(r"(?i)\b(?:not|isn['’]t|aren['’]t|never|none (?:is|are)|no award (?:here )?is)\s+(?:\w+\s+)?fully funded")
def _ff(text):
    """True only when the text says fully funded, not 'not fully funded'
    (CQU: 'they are not fully funded' was read as Fully Funded)."""
    t = re.sub(r"https?://\S+", " ", text or "")
    return bool(re.search(r"(?i)fully funded", _FF_NEG.sub(" ", t)))

def _host_list(f):
    """Universities named in Host, only when it is a real list of 3+
    (commas). 'Skoll Foundation and Saïd Business School, University of
    Oxford' is one programme, not three universities."""
    host = re.sub(r"\s*\([^)]*\)", "", f.get("Host", ""))
    if host.count(",") < 2:
        return []
    parts = [h.strip() for h in re.split(r",|\band\b", host) if h.strip()]
    # "with the Skoll Centre", "part of ...": notes, not more universities;
    # "School X, University of Y" is one place
    parts = [h for h in parts if h[:1].isupper() and not re.match(r"(?i)(with|part of|in|at)\b", h)]
    # a city or country after the host ("FII Institute, Riyadh, Saudi
    # Arabia") is a location, not another university
    _loc = set(COUNTRY_THEME) | {c.lower() for c in globals().get("CITIES", [])}
    parts = [h for h in parts if h.lower() not in _loc and not re.fullmatch(
        r"(?i)(saudi arabia|united (states|kingdom|arab emirates)|uae|usa|uk|south korea|new zealand|hong kong)", h)]
    merged = []
    for h in parts:
        if merged and re.match(r"(?i)university of", h) and re.search(r"(?i)school|college|faculty|institute", merged[-1]):
            merged[-1] += ", " + h
        else:
            merged.append(h)
    if not re.search(r"(?i)\b(scholarships|programs|programmes|internships|fellowships|awards|courses)\b",
                     f.get("Title", "")):
        return []  # singular programme: the commas are an address
    return merged if len(merged) >= 3 else []

def complete_sentence(s, n=96):
    """First WHOLE sentence that fits; never truncate mid-sentence.
    Returns '' if no complete sentence fits (caller drops the line)."""
    s = re.sub(r"\s+", " ", (s or "")).strip()
    # "U.S." / "U.K." / "e.g." are not sentence ends (MIT "In addition, U.S.")
    _abbr = re.compile(r"\b(U\.S|U\.K|U\.A\.E|e\.g|i\.e|etc|approx|Dr|Prof|St|No)\.(?=\s)")
    s = _abbr.sub(lambda m: m.group(1).replace(".", "\u2024") + "\u2024", s)
    for part in re.split(r"(?<=[.!?])\s+", s):
        part = part.strip().replace("\u2024", ".")
        if 12 <= len(part) <= n and not validate_line(part, n):
            return part
        if len(part) > n:
            # a complete clause before ';' or ' — ' is acceptable only
            # if it reads as a finished statement on its own
            for sep in ("; ", " — ", ", because ", ", so "):
                clause = part.split(sep)[0].strip()
                if 28 <= len(clause) <= n and not validate_line(clause, n):
                    return clause.rstrip(",;:") + "."
            return ""
    return ""

def first_sentence(s, n=64):
    return complete_sentence(s, n)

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
    out = {}
    keys = ["Host", "Level", "What it covers", "Covers", "Who can apply",
            "How to apply", "Deadline", "Status"]
    # Exact summary paragraphs/list items first: whole-page text made
    # Level swallow "Covers: ..." and Status swallow the next heading
    # on list articles (Scholarships Closing in January 2027).
    for frag in re.findall(r"<(?:p|li)[^>]*>(.*?)</(?:p|li)>", page,
                           re.S | re.I):
        text = clean(frag)
        for key in keys:
            if text.lower().startswith(key.lower() + ":"):
                out.setdefault("What it covers" if key == "Covers" else key,
                               short(text[len(key) + 1:].strip(), 180))
    # Older posts keep the quick facts in a 2-column table
    # (<td>Host</td><td>value</td>), not as "Host: value" lines.
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = [clean(c) for c in re.findall(r"<t[hd][^>]*>(.*?)</t[hd]>", tr, re.S | re.I)]
        if len(cells) == 2:
            for key in keys:
                if cells[0].strip().rstrip(":").lower() == key.lower() and cells[1].strip():
                    out.setdefault("What it covers" if key == "Covers" else key,
                                   short(cells[1].strip(), 180))
    text = clean(re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S | re.I))
    for key in keys:
        dest = "What it covers" if key == "Covers" else key
        if dest in out:
            continue
        m = re.search(rf"\b{re.escape(key)}:\s*(.+?)(?=\s+(?:Host|Level|What it covers|Covers|Who can apply|How to apply|Deadline|Status):|\s+[A-Z][a-z]+ is a\b|$)", text)
        if m:
            out[dest] = short(m.group(1), 140)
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
    out["Eligibility"] = section_items(sec, "eligib", "who can apply",
                                       "who can join", "who is it for")
    # Only a real Documents heading: an "Application requirements"
    # section mixes eligibility/mistakes and must not become chips.
    out["Documents"] = section_items(sec, "document")
    out["How"] = section_items(sec, "how to apply", "how to earn", "how to")
    # Course/list articles carry the real content in a comparison
    # table (Course | Provider | Time | Free credential?), not in
    # Benefits/Eligibility sections.
    course_list = []
    for table in re.findall(r"<table[^>]*>(.*?)</table>", page, re.S | re.I):
        rows = []
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S | re.I):
            cells = [clean(c) for c in
                     re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
            if cells:
                rows.append(cells)
        if rows and "course" in " ".join(rows[0]).lower():
            for cells in rows[1:]:
                if len(cells) >= 2:
                    course_list.append({
                        "course": cells[0],
                        "provider": cells[1] if len(cells) > 1 else "",
                        "time": cells[2] if len(cells) > 2 else "",
                        "credential": cells[3] if len(cells) > 3 else ""})
            break
    out["CourseList"] = course_list
    # List articles (e.g. Scholarships Closing in January 2027) carry
    # the real content in a Scholarship | Deadline | Days Left |
    # Coverage table plus numbered sections, not Benefits/Eligibility
    # sections: slide 2 came out with 0 rows. Parse both, merge them.
    # The stale "Days Left" column is never used.
    opp_list = []
    for table in re.findall(r"<table[^>]*>(.*?)</table>", page, re.S | re.I):
        rows = []
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S | re.I):
            cells = [clean(c) for c in
                     re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S | re.I)]
            if cells:
                rows.append(cells)
        if not rows:
            continue
        header = [c.lower() for c in rows[0]]
        if "course" in " ".join(header):
            continue  # course comparison table, handled above
        def _col(*words):
            return next((i for i, h in enumerate(header)
                         if any(w in h for w in words)), None)
        name_i = _col("scholarship", "opportunity", "programme",
                      "program", "name")
        dl_i = _col("deadline", "closing", "closes")
        cov_i = _col("coverage", "covers", "benefit", "funding")
        if name_i is None or dl_i is None:
            continue
        for cells in rows[1:]:
            if len(cells) <= max(name_i, dl_i) or not cells[name_i]:
                continue
            opp_list.append({
                "name": cells[name_i], "deadline": cells[dl_i],
                "coverage": cells[cov_i] if cov_i is not None
                and len(cells) > cov_i else ""})
        if opp_list:
            break
    numbered = []
    for head, body in sec.items():
        m = re.match(r"(\d+)[.)]\s+(.+)", head)
        if not m:
            continue
        item = {"name": m.group(2).strip(), "deadline": "",
                "coverage": "", "benefits": "", "eligibility": "",
                "how": "", "not_covered": ""}
        for li in list_items(body):
            label, sep, rest = li.partition(":")
            if not sep:
                continue
            key = {"deadline": "deadline", "benefits": "benefits",
                   "eligibility": "eligibility",
                   "how to apply": "how",
                   "not covered": "not_covered"}.get(label.strip().lower())
            if key:
                item[key] = rest.strip()
        if item["deadline"] or item["benefits"]:
            numbered.append(item)
    if opp_list and numbered:
        for i, item in enumerate(opp_list):
            match = numbered[i] if i < len(numbered) else {}
            for key in ("benefits", "eligibility", "how", "not_covered"):
                item[key] = match.get(key, "")
            if not item["coverage"]:
                item["coverage"] = match.get("benefits", "")
    elif numbered:
        opp_list = [{**it, "coverage": it["coverage"] or it["benefits"]}
                      for it in numbered]
    out["ListItems"] = opp_list
    # Important-dates table: parse row by row so a header row can never
    # become data and label/value can never shift out of pairing.
    dates = []
    HEADER = {"event", "date", "program", "programme", "deadline",
              "milestone", "stage", "what", "when", "details"}
    for head, body in sec.items():
        if "date" in head or "deadline" in head:
            for row in re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S | re.I):
                if re.search(r"<th[\s>]", row, re.I):
                    continue  # header row, never data
                cells = [clean(c) for c in
                         re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)]
                cells = [c for c in cells if c]
                if len(cells) < 2:
                    continue
                if all(c.lower().strip(":") in HEADER for c in cells):
                    continue
                label, value = cells[0], " ".join(cells[1:])
                if label.lower() in HEADER and value.lower() in HEADER:
                    continue
                dates.append((label, value))  # full value incl. time+tz
            if dates:
                break
    if opp_list:
        # Real list deadlines only: the generic dates parse joined
        # deadline + stale days-left + coverage into one value.
        dates = [(it["name"], it["deadline"]) for it in opp_list
                 if it.get("deadline")]
    out["Dates"] = dates
    if out.get("Status"):
        out["Status"] = re.split(r"\s+(?=[A-Z][\w ]+ Benefits\b)",
                                 out["Status"])[0].strip()
    og = re.search(r'<meta[^>]+property="og:image"[^>]+content="([^"]+)', page, re.I) \
        or re.search(r"<meta[^>]+property='og:image'[^>]+content='([^']+)", page, re.I)
    out["OgImage"] = html.unescape(og.group(1)) if og else ""
    intro = [clean(p) for p in re.findall(r"<p[^>]*>(.*?)</p>", page, re.S | re.I)]
    def _intro_ok(p, limit):
        return (60 < len(p) < limit and "Home " not in p
                and "WhatsApp" not in p
                and not p.lower().startswith(
                    ("also check", "looking for", "share this",
                     "study in usa", "host:", "level:", "covers:",
                     "what it covers:", "who can apply:",
                     "how to apply:", "deadline:", "status:",
                     "the table below")))
    # Earliest real intro paragraph wins (list articles open with a
    # >320-char intro; the old picker landed on a later warning).
    # /news: full intro paragraphs (the REST excerpt is cut mid-sentence)
    out["IntroParas"] = [p for p in intro[:15] if _intro_ok(p, 1200)][:4]
    out["Intro"] = next((p for p in intro[:15] if _intro_ok(p, 560)), "") \
        or next((p for p in intro if _intro_ok(p, 320)), "")
    return out

def esc(s):
    return html.escape(s or "", quote=False)

def today_dubai():
    """Posting timezone is Asia/Dubai; UTC date.today() gave 5 days
    on 21 Dec Dubai (still 20 Dec UTC) for a 25 Dec deadline."""
    from datetime import datetime, timezone, timedelta
    try:
        from zoneinfo import ZoneInfo
        return datetime.now(ZoneInfo("Asia/Dubai")).date()
    except Exception:
        return datetime.now(timezone(timedelta(hours=4))).date()

def days_left(f):
    dl = _deadline_date(f)
    return (dl - today_dubai()).days if dl else None

def inquiry_date(f):
    """Earlier inquiry/question deadline from dates table, if any."""
    from datetime import date
    for label, when in f.get("Dates", []):
        if re.search(r"inquir|question", label, re.I):
            m = re.search(r"(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(20\d{2})", when, re.I)
            if m:
                return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    return None

MONEY_LABEL = re.compile(r"allowance|stipend|scholarship|subsidy|salary|"
                         r"grant|funding|payment", re.I)
HAS_NUMBER = re.compile(r"[€$£¥]\s?[\d,]+|\b(?:CNY|RMB|HUF|JPY|KRW|USD|EUR|GBP|AED|QAR|"
                        r"SAR|CHF|SEK|NOK|DKK|CAD|AUD|NZD|SGD|S\$)\s?[\d,]+|"
                        r"\b\d[\d,.]*\s?(?:CHF|EUR|USD|GBP|SEK|CAD|AUD|SGD|JPY|CNY|KRW)\b|"
                        r"\b[\d,]{3,}\b|\bfree\b|\bwaiv", re.I)

def make_rows(items, limit=4, tags=None, skip_labels=(), funding=False, require_desc=False):
    """Rows from article items. Heading = label or first whole sentence;
    description = next whole sentence. Nothing is truncated: a line
    that cannot be completed is dropped, never cut mid-phrase."""
    rows, seen = [], set()
    for item in items:
        if len(rows) >= limit:
            break
        item = re.sub(r"\s+", " ", item).strip()
        label, sep, rest = item.partition(":")
        if not sep or len(label) > 34 or "." in label:
            sentences = re.split(r"(?<=[.!?])\s+", item)
            label = sentences[0].rstrip(".")
            rest = " ".join(sentences[1:])
            if len(label) > 52:
                continue  # no clean heading; skip rather than truncate
        label = label.strip().rstrip(".")
        if (label.lower() in seen or label.lower() in skip_labels
                or validate_line(label, 52)):
            continue
        if rest:
            # lead-ins add length, not facts ("According to the official
            # page, ...", "In addition, ...") -> trimmed so the fact fits
            rest = re.sub(r"^(?:according to (?:the )?(?:official )?[\w’' -]{0,40}?(?:page|site|website|call|guide)s?,\s*|"
                          r"(?:in addition|also|however|for comparison|for example|as a result|moreover|first|next|finally),\s*)",
                          "", rest.strip(), flags=re.I)
            rest = rest[:1].upper() + rest[1:]
        desc = complete_sentence(rest, 110) if rest else ""
        if not desc and rest:
            # v13: a hedge adverb alone must not empty the card
            # ("Housing: WHOI provides housing, usually a shared room...")
            cleaned = re.sub(r"\b(usually|generally),?\s*", "", rest, flags=re.I)
            cleaned = re.sub(r"\s+", " ", cleaned).strip()
            desc = complete_sentence(cleaned, 110)
        if funding and not label.lower().startswith("not covered"):
            if MONEY_LABEL.search(label) and not HAS_NUMBER.search(
                    label + " " + desc):
                desc = "Amount not confirmed. Check the official page."
            elif desc and HEDGE.search(desc):
                desc = "Amount not confirmed. Check the official page."
        if desc and validate_line(desc, 110):
            desc = ""
        if funding and not desc and not label.lower().startswith("not covered"):
            continue  # v13: never an empty description card; take next benefit
        if require_desc and rest and not desc:
            continue
        if funding and MONEY_LABEL.search(label):
            amounts = re.findall(r"(?:CNY|RMB|HUF|JPY|KRW|USD|EUR|GBP)\s?[\d,]+|[€$£¥]\s?[\d,]+", item)
            if len(amounts) >= 2 and re.search(r"region|depending|if your university", item, re.I):
                desc = f"{amounts[0]} to {amounts[-1].split()[-1]} depending on your home region."
            elif len(amounts) >= 2 and "senior" in item.lower():
                desc = (f"{amounts[0]} a month, or {amounts[-1]} for "
                        f"Senior Scholars and Doctoral students.")
            elif amounts and not HAS_NUMBER.search(desc):
                desc = f"{amounts[0]} a month." if "month" in item.lower() else f"{amounts[0]}."
        seen.add(label.lower())
        # One date format in row text too ("from January 2026").
        row = {"n": f"{len(rows)+1:02d}", "b": esc(label),
               "s": esc(fmt_date(desc))}
        if tags:
            t = tags(label.lower(), rest.lower(), len(rows))
            if t:
                row["tag"] = t
        rows.append(row)
    return rows

def clean_slide_line(s, max_len=110):
    """Return a complete, QA-clean line or '' (never a truncated one).
    Strips hedge adverbs and duplicated sentence fragments that are
    legitimate in article prose but must not reach a slide; anything
    still failing validate_line is dropped by the caller, so the
    fake/truncated protection in QA is not weakened."""
    t = re.sub(r"\s+", " ", html.unescape(s or "")).strip()
    # Khalid 2026-12-21: never show the word "article" on a slide;
    # the professional word is "guide" (QA also fails "article").
    t = re.sub(r"\barticles\b", "guides", t, flags=re.I)
    t = re.sub(r"\barticle\b", "guide", t, flags=re.I)
    if not t:
        return ""
    t = re.sub(r"\b(usually|generally),?\s*", "", t, flags=re.I)
    # hedge phrases: drop the hedge clause, keep the complete claim
    t = re.sub(r"\s+in most (programs|programmes|cases)\b", "", t, flags=re.I)
    t = re.sub(r"\bmost (programs|programmes|nationalities)\b\s*",
               "", t, flags=re.I)
    t = re.sub(r"\s+", " ", t).strip(" ,;")
    # drop a repeated opening fragment: "Check eligibility first. First, confirm..."
    t = re.sub(r"^(.{8,60}?[.!?])\s+(first|next|then|finally)[,.]?\s+",
               r"\1 ", t, flags=re.I)
    # duplicated adjacent word pair anywhere: "apply apply now" style
    t = re.sub(r"\b(\w+ \w+)\s+\1\b", r"\1", t, flags=re.I)
    t = re.sub(r"\b(first|next|then|finally)[.,]?\s+(first|next|then)\b",
               r"\1", t, flags=re.I)
    if not validate_line(t, max_len):
        return t
    sent = complete_sentence(t, max_len)
    if sent and not validate_line(sent, max_len):
        return sent
    # last resort: first complete clause before a separator, if clean
    for sep in ("; ", " — ", " - ", ", "):
        clause = t.split(sep)[0].strip().rstrip(",;:")
        if 12 <= len(clause) <= max_len and not validate_line(clause, max_len):
            return clause if clause.endswith((".", "!", "?")) else clause + "."
    return ""

DOC_WORDS = ("statement", "transcript", "cv", "resume", "letter",
             "certificate", "passport", "gpa", "score", "form",
             "proposal", "essay", "reference", "choices", "photo",
             "diploma", "degree", "id", "proof", "report", "plan")

def _is_real_doc_chip(chip):
    """A chip must read as a document noun phrase, never a warning or
    mistake sentence scraped from How-to text ('Skipping peer
    reviews', 'Starting a paid trial by mistake')."""
    t = re.sub(r"\s+", " ", str(chip or "")).strip().rstrip(".")
    low = t.lower()
    if not (2 <= len(t) <= 34) or validate_line(t, 34):
        return False
    if len(t.split()) > 4 or re.search(r"[.!?]", t):
        return False
    if re.match(r"(show|starting|skipping|calling|check|pick|sign|pass|"
                r"choose|use|add|fix|avoid|make|read|apply|submit|upload)\b", low):
        return False
    if re.search(r"\b(mistake|finally|first|next|then|your work|by mistake)\b", low):
        return False
    if re.search(r"\b(applicants?|students?|candidates?)$", low):
        return False  # "Doctoral applicants" is a group of people, not a document
    if re.search(r"\b\w+ing\b", low) and not re.search(
            r"\b(motivation|covering|supporting)\b", low):
        return False  # gerund phrase = action/mistake, not a document
    return any(re.search(rf"\b{w}\b", low) for w in DOC_WORDS) \
        or t.isupper() or len(t.split()) <= 2

def document_chips(f):
    """Document chips from the article's real Documents section only.
    No fallback scan of How/Eligibility/Benefits: that turned course
    mistake warnings into fake document chips. No real documents =
    no chips; the slide omits the Documents section entirely."""
    chips = []
    for d in f.get("Documents", []):
        chip = re.split(r"[:;,—]\s|\s-\s", str(d), maxsplit=1)[0].strip().rstrip(".")
        chip = re.sub(r"\s+", " ", chip)
        if _is_real_doc_chip(chip) \
                and chip.lower() not in [c.lower() for c in chips]:
            chips.append(chip)
    return chips[:5]

def benefit_tag(label, rest, i):
    if "not covered" in label:
        return ["t4", "Not covered"]
    if any(w in label + rest for w in ("tuition", "waiver", "fee")):
        return ["t1", "Tuition"]
    if any(w in label + rest for w in ("allowance", "stipend", "month", "salary")):
        return ["t1", "Monthly"]
    if "insurance" in label + rest:
        return ["t2", "Included"]
    if "certificat" in label + rest and "free" in label + rest:
        return ["t1", "Free"]  # a free course certificate is not "funded"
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

GENERIC_KW = {"scholarship", "scholarships", "fellowship", "internship",
              "programme", "program", "fully", "funded", "study", "the",
              "for", "and", "with", "summer", "winter", "international",
              "students", "student", "university", "global", "opportunity",
              "opportunities", "application", "applications", "open",
              "japan", "europe", "korea", "qatar", "china", "germany",
              "france", "canada", "australia", "turkey", "malaysia",
              "usa", "uk", "uae", "america", "england", "britain",
              "free", "online", "certificate", "certificates",
              "best", "top", "list", "link", "guide", "apply", "info",
              "details", "now", "here", "word", "comment", "dm",
              "send", "get", "insurab", "course"}

# v23 professional CTA wording (both styles, Khalid 2026-12-21):
# "get the link / comment COURSES / We will send you the link."
# Never "comment this word", never "i'll dm you the
# link to the article", never a generic keyword like FREE.
CTA_EYEBROW = "get the link"
CTA_HEADING = "comment"
CTA_TEXT = "We will send you the link."

def is_course_list(f):
    title = f.get("Title", "").lower()
    return bool(re.search(r"\bcourses?\b|\bcertificates?\b", title)) and bool(
        f.get("CourseList") or f.get("What it covers") or f.get("Level"))

def is_single_course(f):
    """One course (Dubai One Million Prompters), not a list of courses:
    title says "Course" (singular) and there is no course table."""
    if not is_course_list(f):
        return False
    title = (f.get("Title", "") + " " + f.get("TitleTail", "")).lower()
    return (not re.search(r"\bcourses\b", title)
            and len(f.get("CourseList") or []) < 2)

# Cities people recognise faster than the country (Dubai > UAE). Only
# taken from the article title, i.e. the opportunity's own name.
CITY_PLACES = ["abu dhabi", "dubai", "sharjah", "doha", "riyadh", "jeddah",
               "istanbul", "london", "paris", "berlin", "munich", "tokyo",
               "seoul", "beijing", "shanghai", "hong kong", "geneva",
               "zurich", "vienna", "amsterdam", "toronto", "vancouver",
               "new york", "boston", "sydney", "melbourne", "kyoto"]

def place_of(f):
    """Hook place: a city named in the title wins over the country."""
    title = f.get("Title", "").lower()
    for city in CITY_PLACES:
        if re.search(rf"\b{re.escape(city)}\b", title):
            return city.title()
    return country_of(f)

def is_list_article(f):
    """Deadline/list article: >=3 real list items with deadlines
    (not a course comparison table, not a single programme)."""
    return (not is_course_list(f)
            and len([it for it in f.get("ListItems", [])
                     if it.get("name") and it.get("deadline")]) >= 3)

def _parse_date_text(text):
    """First date in the text; if it has passed and a later date is
    also given ("8 December 2026 or 6 January 2027"), the first future
    one."""
    from datetime import date
    out = []
    for m in re.finditer(r"(\d{1,2})\s+(" + "|".join(MONTHS) + r")\s+(20\d{2})",
                         text or "", re.I):
        try:
            out.append(date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))))
        except ValueError:
            pass
    if not out:
        return None
    try:
        fut = [d for d in out if d >= today_dubai()]
    except Exception:
        fut = []
    if fut and out[0] < today_dubai() and not re.search(
            r"(?i)closed|was\b|previous|last year", (text or "")[:60]):
        return fut[0]
    return out[0]

def list_item_dates(f):
    return [d for d in (_parse_date_text(it.get("deadline", ""))
                        for it in f.get("ListItems", [])) if d]

def list_range_display(f):
    ds = sorted(list_item_dates(f))
    if not ds:
        return ""
    first, last = ds[0], ds[-1]
    if (first.year, first.month) == (last.year, last.month):
        return f"{first.day}–{last.day} {first.strftime('%b %Y')}"
    return (f"{first.day} {first.strftime('%b')} – "
            f"{last.day} {last.strftime('%b %Y')}")

def list_month_year(f):
    """Month for 'N scholarships close in <month>' only when it is true:
    the title names the month, or every future dated item closes in
    the same month. Otherwise '' ("closing soon")."""
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\s+(20\d{2})\b", f.get("Title", ""), re.I)
    if m:
        return f"{m.group(1).lower()} {m.group(2)}"
    ds = sorted(d for d in list_item_dates(f) if d >= today_dubai())
    if ds and len({(d.year, d.month) for d in ds}) == 1 and len(ds) == len(f.get("ListItems", [])):
        return ds[0].strftime("%B %Y").lower()
    return ""
    m = re.search(r"\b(" + "|".join(MONTHS) + r")\s+(20\d{2})\b",
                  f.get("Title", "") + " " + f.get("Deadline", ""), re.I)
    return f"{m.group(1).lower()} {m.group(2)}" if m else ""

_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
              "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
              "eleven": 11, "twelve": 12}

def course_counts(f):
    """(total courses, free-credential courses) from article facts."""
    blob = " ".join([f.get("Title", ""), f.get("Intro", ""),
                     f.get("Deadline", ""), f.get("What it covers", "")])
    total = None
    m = re.search(r"\b(\d+)\s+(?:free\s+)?(?:ai\s+)?courses?\b", blob, re.I)
    if m:
        total = int(m.group(1))
    elif f.get("CourseList"):
        total = len(f["CourseList"])
    cred = None
    m = re.search(r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|"
                  r"ten|eleven|twelve)\s+(?:of\s+(?:the\s+)?\d+\s+)?"
                  r"(?:courses?\s+)?(?:give|gives|offer|offers|include|"
                  r"includes|have|has)\b[^.]{0,60}certificate", blob, re.I) \
        or re.search(r"certificate or badge in\s+(\d+)\s+of", blob, re.I) \
        or re.search(r"\b(\d+|nine|eight|seven|six|five)\s+of\s+(?:the\s+)?"
                     r"\d+\s+courses?\b", blob, re.I)
    if m:
        v = m.group(1).lower()
        cred = int(v) if v.isdigit() else _NUM_WORDS.get(v)
    if cred is None and f.get("CourseList"):
        yes = [c for c in f["CourseList"]
               if c.get("credential", "").lower().startswith("yes")]
        cred = len(yes) or None
    return total, cred

def keyword_for(f):
    """Specific programme keyword (utrip, euroculture), never a common
    country word that would clash with other posts. Course lists use
    COURSES, never the generic FREE."""
    if is_course_list(f) and not is_single_course(f):
        return "COURSES"
    if is_list_article(f):
        my = list_month_year(f)
        if my:
            mon, yr = my.split()
            return f"{mon[:3].upper()}{yr}"
        _gen = {"fully", "funded", "scholarships", "scholarship", "internships", "internship",
                "in", "for", "the", "international", "students", "student", "and", "of",
                "free", "opportunities", "programs", "programmes", "with", "top", "best"}
        _w = [w for w in re.findall(r"[A-Za-z]+", re.sub(r"\|.*$", "", f["Title"]))
              if w.lower() not in _gen and not re.fullmatch(r"\d+", w)]
        if not _w:
            return "DEADLINES"
        _k = _w[-1].upper()
        _tl = f["Title"].lower()
        if _k.lower() in COUNTRY_THEME or _k.lower() in ("europe", "asia", "africa", "america",
                                                          "uk", "usa", "canada", "australia"):
            pre = ("INTERN" if "intern" in _tl else "FELLOW" if "fellow" in _tl
                   else "COURSE" if "course" in _tl else "JOBS" if "job" in _tl
                   else "SCHOLAR")
            _k = pre + _k[:2]
        return _k[:10]
    gov = re.match(r"\s*[A-Z][a-z]+\s+Government\s+Scholarship", f["Title"])
    if gov:  # Chinese Government Scholarship -> CSC (never CHINESE/CHINA)
        intro = f.get("Intro", "") + " " + f.get("Host", "")
        acr = re.search(r"\(([A-Z]{2,6})\)|\b([A-Z]{2,6})\s+scholarship\b", intro)
        if acr:
            return (acr.group(1) or acr.group(2)).upper()
    title = re.sub(r"\b(19|20)\d{2}\b", "", f["Title"])
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9]*", title)
             if w.lower() not in GENERIC_KW]
    for w in words:  # acronym first (UTRIP, GKS, DAAD)
        if w.isupper() and 3 <= len(w) <= 12:
            return w.upper()
    for w in words:
        if 4 <= len(w) <= 14:
            return w.upper()
    slug = re.sub(r"[^a-z0-9-]", "", (URL or "").lower().rstrip("/")
                  .rsplit("/", 1)[-1])
    slug = next((p for p in slug.split("-") if p not in GENERIC_KW
                 and len(p) >= 4), "")
    if slug:
        return slug.upper()
    # Only generic words (Qatar University Scholarship): build a specific
    # compound like QATARUNI instead of the old "INSURAB" fallback, which
    # QA rightly blocked.
    tw = [w for w in re.findall(r"[A-Za-z]+", title)
          if w.lower() not in ("the", "of", "for", "and", "in", "scholarship",
                               "scholarships", "program", "programme")]
    if len(tw) >= 2:
        return (tw[0] + tw[1][:3]).upper()[:12]
    return (tw[0].upper() + "OPP") if tw else "OPPORTUNITY"

def country_of(f):
    if is_list_article(f):
        return ""  # many countries; never pick one from the host list
    m = re.search(r"\bin\s+([A-Z][A-Za-z ]+?)(?:\s*\||$)", f["Title"])
    if m:
        return m.group(1).strip()
    blob = (f["Title"] + " " + f.get("Host", "") + " " + f.get("Intro", "")).lower()
    # Several countries/regions (Amgen: "host universities in Asia, Europe,
    # the US and Canada"; title "3 Regions") -> no single country. Picking
    # the first match put "TO CANADA" on a 3-region programme.
    head = (f["Title"] + " " + f.get("TitleTail", "")).lower()
    if re.search(r"\b\d+\s+(regions|countries|continents|locations|cities)\b"
                 r"|\b(worldwide|multiple countries|several countries)\b", head):
        return ""
    alias = {"united kingdom": "uk", "united states": "usa", "the us": "usa",
             "united arab emirates": "uae", "south korea": "korea", "türkiye": "turkey"}
    names = list(COUNTRY_THEME) + ["the us", "asia", "africa", "latin america",
                                   "middle east", "north america", "oceania"]
    found = []
    for name in sorted(names, key=len, reverse=True):
        if re.search(rf"\b{re.escape(name)}\b", blob):
            key = alias.get(name, name)
            if key not in found and not any(key in x for x in found):
                found.append(key)
    if len(found) > 1:
        return ""
    if found and found[0] in COUNTRY_THEME:
        return found[0].title() if len(found[0]) > 3 else found[0].upper()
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
    if is_list_article(f):
        ds = sorted(list_item_dates(f))
        return ds[0] if ds else None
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

def fmt_date(s):
    """One date format everywhere: 25 Dec 2026 (+ full time/timezone)."""
    t = re.sub(r"\s+", " ", s or "").strip()
    t = re.sub(r"(\d{1,2})\s+to\s+(\d{1,2})\s+("
               r"January|February|March|April|May|June|July|August|"
               r"September|October|November|December)\s+(20\d{2})",
               lambda m: f"{int(m.group(1))}–{int(m.group(2))} "
                         f"{m.group(3)[:3].title()} {m.group(4)}", t, flags=re.I)
    t = re.sub(r"\b(January|February|March|April|May|June|July|August|"
               r"September|October|November|December)\s+to\s+"
               r"(January|February|March|April|May|June|July|August|"
               r"September|October|November|December)\s+(20\d{2})\b",
               lambda m: f"{m.group(1)[:3].title()}–{m.group(2)[:3].title()} "
                         f"{m.group(3)}", t, flags=re.I)
    def rep(m):
        return f"{int(m.group(1))} {m.group(2)[:3].title()} {m.group(3)}"
    t = re.sub(r"(\d{1,2})\s+(January|February|March|April|May|June|July|"
               r"August|September|October|November|December)\s+(20\d{2})",
               rep, t, flags=re.I)
    t = re.sub(r"\b(January|February|March|April|May|June|July|August|"
               r"September|October|November|December)\s+(20\d{2})\b",
               lambda m: f"{m.group(1)[:3].title()} {m.group(2)}", t, flags=re.I)
    t = t.replace("Japan time", "Japan time").replace("mid-to-late", "Mid-to-late")
    return t

def deadline_display(f):
    if is_list_article(f):
        return list_range_display(f) or fmt_date(
            re.split(r",|\(", f.get("Deadline", ""))[0])
    # Course lists: "None; all 10 courses are self-paced" must never
    # become the cover date/blob/footer text (overflow + repetition).
    dl_low = f.get("Deadline", "").lower()
    if re.search(r"^\s*none\b|no deadline|self-paced", dl_low) \
            and not _deadline_date(f):
        return "SELF-PACED"
    if "not yet announced" in dl_low:
        m = re.search(r"expected in (" + "|".join(MONTHS) + r")\s+(20\d{2})",
                      f.get("Status", "") + " " + f.get("Intro", ""), re.I)
        return f"EXPECTED {m.group(1)[:3].upper()} {m.group(2)}" if m else "NOT ANNOUNCED"
    # Cover blob: first (candidate) date only. A long summary like
    # "28 January 2027 for candidates. National Commissions nominate
    # by 15 February 2027..." overflowed the blob; the nomination
    # date belongs on the dates slide + caption, not the cover.
    dl = _deadline_date(f)
    if dl:
        return dl.strftime("%d %b %Y").lstrip("0")
    return fmt_date(re.split(r",|\(|\.", f.get("Deadline", ""))[0])[:20].strip() or "OPEN NOW"

def nomination_date(f):
    """Separate nomination deadline (e.g. UNESCO: candidates
    28 Jan 2027, National Commissions nominate 15 Feb 2027)."""
    text = f.get("Deadline", "")
    m = re.search(r"nominat[^.]*?by\s+(\d{1,2})\s+(" + "|".join(MONTHS) +
                  r")\s+(20\d{2})", text, re.I)
    if not m:
        for label, value in f.get("Dates", []):
            blob = f"{label} {value}"
            if "nominat" in blob.lower():
                m = re.search(r"(\d{1,2})\s+(" + "|".join(MONTHS) +
                              r")\s+(20\d{2})", blob, re.I)
                if m:
                    break
    if not m:
        return None
    from datetime import date
    try:
        d = date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
    except ValueError:
        return None
    return d if d != _deadline_date(f) else None

def _money_fact(f):
    blob = " ".join([f.get("TitleTail", ""), f.get("What it covers", ""),
                     f.get("Intro", "")] + f.get("Benefits", [])[:2])
    # Currency-code main allowance first (CNY 3,000/Month): the old
    # symbol-only search picked UNESCO's US$ 80 pocket allowance
    # instead of the CNY 3,000 monthly allowance.
    m = re.search(r"\b(CNY|RMB|HUF|INR|PKR|BDT|LKR|NPR|KES|NGN|ZAR|"
                  r"PLN|CZK|RON|TRY|IDR|THB|VND|PHP|MYR|SGD|HKD|TWD|"
                  r"CHF|SEK|NOK|DKK)\s?([\d,]+(?:\.\d+)?)\s*"
                  r"(?:/|per |a )?(month|week|day|year)\b", blob, re.I)
    if not m:
        # A named stipend wins over any other allowance (Stipendium
        # Hungaricum: stipend HUF 43,700/month, housing allowance HUF 40,000).
        full = " ".join([blob] + f.get("Benefits", []))
        for sent in re.split(r"(?<=[.;])\s+", full):
            if not re.search(r"\bstipend", sent, re.I) or not re.search(
                    r"month", sent, re.I):
                continue
            # amount must sit right after the word stipend, not later in a
            # list ("monthly stipend, dormitory or HUF 40,000 housing")
            ms = re.search(r"stipend\w*:?\s{0,3}(?:of\s)?(CNY|RMB|HUF)\s?"
                           r"([\d,]{3,})\b", sent, re.I)
            if ms:
                return f"{ms.group(1).upper()} {ms.group(2)} a month"
        m = re.search(r"\b(CNY|RMB|HUF)\s?([\d,]+)\b[^.]{0,40}"
                      r"(monthly|per month|a month|allowance)", blob, re.I)
        if m and re.search(r"housing|accommodation|dormitor|rent|travel|pocket",
                           m.group(0), re.I):
            m = None  # never sell a housing/pocket allowance as the stipend
        if m:
            return f"{m.group(1).upper()} {m.group(2)} a month"
    if m:
        return f"{m.group(1).upper()} {m.group(2)} a {m.group(3).lower()}"
    blob = re.sub(r"[^.]*pocket allowance[^.]*", "", blob, flags=re.I)
    # An amount that is the value of tuition or fees ("half tuition is
    # about $36,512 a year", Boston) is not a stipend/allowance.
    m = None
    for _m in re.finditer(r"((?:(?-i:S|A|HK|US|NZ|C))?[€$£¥]\s?[\d,]+(?:\.\d+)?)\s*(?:/|per |a )?(month|week|day|year)\b", blob, re.I):
        _pre = blob[max(0, _m.start() - 45):_m.start()].lower()
        if re.search(r"tuition|fees?\b|cost of|costs? (?:is|are)|lists? .{0,20} at", _pre) \
                and not re.search(r"stipend|allowance|salary|living|grant of|plus|\+|\band (?:at least|a|an)\b", _pre):
            continue
        m = _m
        break
    if not m:
        m = re.search(r"((?:(?-i:S|A|HK|US|NZ|C))?[€$£¥]\s?[\d,]+(?:\.\d+)?)\s*(monthly|weekly)", blob, re.I)
        if m:
            return re.sub(r"\s+", "", m.group(1)) + (" a month" if m.group(2).lower()=="monthly" else " a week")
    if not m:
        m2 = re.search(r"(?:up to\s+)?(?:JPY|¥)\s?([\d,]{5,})", blob, re.I)
        if m2:
            return "¥" + m2.group(1)
    if m:
        return re.sub(r"\s+", "", m.group(1)) + " a " + m.group(2).lower()
    m = re.search(r"([\d,]{5,})\s*(KRW|USD|EUR|GBP|AED|QAR|SAR)\s*(?:monthly|per month|a month|stipend)", blob, re.I)
    if m:
        amount = int(m.group(1).replace(",", ""))
        pretty = f"{amount / 1_000_000:.2f}".rstrip("0").rstrip(".") + " million" \
            if amount >= 1_000_000 else f"{amount:,}"
        return f"{pretty} {m.group(2).lower()} a month"
    return ""

def type_of(f):
    blob = (f["Title"] + " " + f.get("Level", "")).lower()
    labels = ("internship", "fellowship", "scholarship", "conference",
              "summer school", "summer research", "exchange", "courses",
              "course")
    # Title, then the intro's own name for it, before the level list:
    # Stipendium Hungaricum's level mentions "(exchange) studies" but the
    # intro calls it "the Stipendium Hungaricum Scholarship".
    intro = re.sub(r"^\s*last checked:[^A-Z]*\d{4}\s*", "",
                   f.get("Intro", ""), flags=re.I)[:220]
    for src in (f["Title"] + " " + f.get("TitleTail", ""), intro,
                f.get("Level", "")):
        for label in labels:
            if label in src.lower():
                if label == "courses" and src is intro:
                    continue
                return label
    if "master" in blob:
        return "master's"
    if "phd" in blob or "doctoral" in blob:
        return "phd"
    if "bachelor" in blob or "undergraduate" in blob:
        return "bachelor's"
    return "programme"

def hook_candidates(f, country, level_word):
    """v8: type-clear payoff/urgency hooks, verified facts only.
    Strongest number/word is [[highlighted]]. No vague 'funded',
    no 'fully funded' unless explicit, no filler sublines."""
    blob = " ".join([f["Title"], f.get("TitleTail", ""), f.get("Intro", ""),
                     f.get("What it covers", ""), f.get("Status", "")]
                    + f.get("Benefits", []) + f.get("Eligibility", [])).lower()
    place = (place_of(f) or country or "").lower().replace("south korea", "korea")
    place = "the usa" if place == "usa" else place
    kind = type_of(f)
    if kind in ("bachelor's", "master's", "phd"):
        # a degree level is not a noun for the hook; use the article's own
        # word ("Amgen Scholars Program | Summer Research" -> research program)
        _t = (f["Title"] + " " + f.get("TitleTail", "") + " " + f.get("Level", "")).lower()
        kind = ("research program" if "research" in _t and "program" in _t
                else "research programme" if "research" in _t and "programme" in _t
                else "program" if re.search(r"\bprogram\b", _t)
                else "opportunity")
    money = _money_fact(f)
    money_short = money.split(" a ")[0].replace(" million", "m") if money else ""
    conditional = bool(re.search(r"partial|nominat|merit basis|funding availability limits|tuition[^.]{0,40}up to|up to [\d,]+ [a-z]{3} per semester", blob))
    tuition_waived = bool(re.search(
        r"full tuition waiver|waives all tuition|tuition fees? (?:are )?waived|"
        r"100% tuition|tuition covered|covers tuition", blob)) and not conditional
    tuition_maybe = "tuition waiver" in blob or ("partial" in blob and "tuition" in blob)
    # Explicit tuition cover even when nomination/conditional process
    # applies (UNESCO waives tuition; NTU covers annual tuition fee).
    tuition_covered = bool(re.search(
        r"waives (?:all )?tuition|tuition waiver|tuition fees? (?:are )?waived|"
        r"covers (?:the )?(?:annual |full )?tuition|tuition (?:fee )?covered|"
        r"100% tuition|full tuition", blob))
    fully = _ff(blob)
    no_ielts = bool(re.search(r"no ielts (?:required|needed)|without ielts|ielts not required|no english test required", blob))
    no_fee = bool(re.search(r"no application fee|application fee (?:is )?waived|free to apply", blob))
    is_open = f.get("Status", "").lower().startswith("open")
    housing = bool(re.search(r"free (housing|accommodation)|housing (is )?free", blob))
    dl = _deadline_date(f)
    days = days_left(f)
    dl_short = dl.strftime("%d %b").lstrip("0") if dl else ""
    payoff_bits = []
    if money:
        is_range = bool(re.search(r"[\d,]{5,}\s+to\s+[\d,]{5,}|depending on your home region", blob))
        payoff_bits.append(("up to " + money + " allowance") if is_range
                           else money if re.search(r"a (month|week|day|year)$", money) else money + " allowance")
    if housing:
        payoff_bits.append("free housing")
    if tuition_covered:
        payoff_bits.append("tuition covered")
    if any(re.search(r"(?:health|medical) insurance", b.lower())
           and not b.lower().startswith("not covered")
           for b in f.get("Benefits", [])):
        payoff_bits.append("medical insurance")
    payoff = " + ".join(payoff_bits[:3])
    out = []
    if is_list_article(f):
        total = len(f["ListItems"])
        my = list_month_year(f)
        nxt = next((d for d in sorted(list_item_dates(f))
                    if d >= today_dubai()), None)
        ndays = (nxt - today_dubai()).days if nxt else None
        kind_word = ("scholarships" if "scholarship" in f["Title"].lower()
                     else "opportunities")
        text = (f"[[{total}]] {kind_word} close in {my}." if my
                else f"[[{total}]] {kind_word} closing soon.")
        sub = ("Coverage varies by award. "
               + (f"Earliest deadline in {ndays} days." if ndays
                  else "Earliest deadline is today." if ndays == 0
                  else "Check each deadline before you apply."))
        out.append(("list-deadlines", text, sub, str(total),
                    "deadlines"))
    if is_single_course(f):
        topic = "ai" if re.search(r"\bai\b", f["Title"], re.I) else "online"
        cert = "certificate" in blob
        selfpaced = deadline_display(f) == "SELF-PACED"
        facts_sub = ". ".join([x for x in (
            "free certificate" if cert else "",
            "self-paced, no deadline" if selfpaced else
            (f"apply by {dl_short}" if dl_short else ""),
            "open worldwide" if re.search(r"worldwide|anyone|no country", blob) else ""
        ) if x]) + "."
        P = place.title() if place and len(place) > 3 else place.upper()
        if place:
            # place first: people stop when they see "Dubai"
            out.append(("course-place",
                        f"[[{P}]] is offering a free {topic} course.",
                        facts_sub, "free", "course"))
            if cert:
                out.append(("course-place-cert",
                            f"{P}'s free {topic} course. [[free]] certificate.",
                            ("self-paced, no deadline." if selfpaced
                             else facts_sub), "free", "certificate"))
        if cert:
            out.append(("course-cert",
                        f"learn {topic} for [[free]]. get a certificate.",
                        (f"from {P}. " if place else "") + facts_sub,
                        "free", "certificate"))
        out.append(("course-free",
                    f"a free {topic} course. [[zero]] fees.",
                    (f"from {P}. " if place else "") + facts_sub,
                    "free", "course"))
        return out
    if is_course_list(f):
        total, cred = course_counts(f)
        topic = "ai " if re.search(r"\bai\b", f["Title"], re.I) else ""
        cert = " with certificates" if "certificate" in blob else ""
        text = (f"[[{total}]] free {topic}courses{cert}." if total
                else f"free {topic}courses{cert}.")
        sub = (f"{cred} give a free certificate or badge. "
               f"All self-paced, no deadline." if cred
               else "Self-paced online. Check each free credential.")
        out.append(("course-list", text, sub,
                    str(cred or total or "free"),
                    "free certificates" if cred else "free courses"))
    if days is not None and 0 <= days <= 14:
        when = "today" if days == 0 else "tomorrow" if days == 1 else f"in [[{days} days]]"
        out.append(("urgency",
                    f"{kind} in {place} closes {when}." if place else f"this {kind} closes {when}.",
                    (payoff + f". deadline {dl_short}.") if payoff else f"deadline {dl_short}. check the rules now.",
                    money_short or f"{days}", "allowance" if money else "days left"))
    # v31 hook variety: professional alternatives so covers do not
    # all read "<money> a month for a <kind> in <place>".
    if place and (money or tuition_covered or fully):
        verb = "intern" if kind == "internship" else "study"
        out.append(("country-pays",
                    f"{place} will [[pay]] you to {verb} there.",
                    (payoff + f". apply by {dl_short}." if payoff and dl_short
                     else payoff + "." if payoff
                     else f"apply by {dl_short}." if dl_short
                     else "check exactly what is covered."),
                    money_short or kind,
                    "a month" if money and "month" in money else "in " + place))
    stack_bits = []
    if tuition_covered:
        stack_bits.append("tuition")
    if housing or re.search(r"accommodation (?:is )?(?:provided|included)|free dorm", blob):
        stack_bits.append("housing")
    if money:
        stack_bits.append("stipend" if "stipend" in blob else "allowance")
    _pos_blob = " ".join(x for x in re.split(r"(?<=[.;])\s+", blob) if not re.search(
        r"not covered|does not (?:mention|cover|include|state)|not mention|excluded", x))
    if re.search(r"(?:health|medical) insurance", _pos_blob):
        stack_bits.append("insurance")
    if re.search(r"return (?:airfare|flight)|international travel|airfare (?:is )?covered|flights? covered", blob):
        stack_bits.append("travel")
    if len(stack_bits) >= 2:
        out.append(("benefit-stack",
                    " + ".join(stack_bits[:3]) + f". [[one]] {kind}.",
                    (f"in {place}. apply by {dl_short}." if place and dl_short
                     else f"in {place}." if place
                     else f"apply by {dl_short}." if dl_short
                     else "check who qualifies."),
                    money_short or str(len(stack_bits)),
                    "a month" if money and "month" in money else "benefits"))
    level_blob = (f.get("Level", "") + " " + f["Title"]).lower()
    identities = []
    if re.search(r"master", level_blob):
        identities.append("master's")
    if re.search(r"phd|doctoral", level_blob):
        identities.append("phd")
    if re.search(r"bachelor|undergraduate", level_blob) and kind != "internship":
        identities.append("bachelor's")
    if identities:
        who = " and ".join(identities[:2])
        out.append(("identity",
                    (f"{who} students: {place} {kind} for [[you]]." if place
                     else f"{who} students: this {kind} is for [[you]]."),
                    payoff + "." if payoff else "check eligibility and dates.",
                    money_short or who.split()[0],
                    "a month" if money and "month" in money else "students"))
    num = re.search(r"\b(\d{2,})\s+(?:invited\s+)?(?:developing\s+)?countries\b", blob)
    if num:
        out.append(("number-countries",
                    f"[[{num.group(1)}]] countries can join this {kind}.",
                    (f"in {place}. " if place else "")
                    + (payoff + "." if payoff else "check if your country is listed."),
                    num.group(1), "countries"))
    reg = re.search(r"\b(\d+)\s+(regions|countries|continents)\b",
                    (f["Title"] + " " + f.get("TitleTail", "")), re.I)
    if reg and not place and not num:
        # verified from the title ("Summer Research in 3 Regions")
        out.append(("number-countries",
                    f"[[{reg.group(1)} {reg.group(2).lower()}]] host this {kind}.",
                    payoff + "." if payoff else "check where you can apply.",
                    reg.group(1), reg.group(2).lower()))
    if days is not None and 8 <= days <= 60:
        # no single country (multi-region programmes): never name one
        where = f"in {place}. " if place else ""
        out.append(("countdown",
                    f"[[{days} days]] left for this {kind}.",
                    (where + payoff + "." if payoff
                     else where + f"deadline {dl_short}."),
                    str(days), "days left"))
    if tuition_covered and place:
        out.append(("stop-paying",
                    f"stop paying tuition. study in [[{place}]].",
                    ((money + f". apply by {dl_short}.") if money and dl_short
                     else money + "." if money
                     else f"apply by {dl_short}." if dl_short
                     else "check who qualifies."),
                    money_short or "tuition",
                    "a month" if money and "month" in money else "covered"))
    if money and place:
        per = re.search(r"( a (?:month|week|day|year))$", money)
        per = per.group(1) if per else ""
        out.append(("money-place",
                    f"[[{money_short}]]{per}. {kind} in {place}.",
                    (f"apply by {dl_short}. check exactly what is covered."
                     if dl_short else "check exactly what is covered."),
                    f"{days} days" if days is not None and 15 <= days <= 60 else kind,
                    "left to apply" if days is not None and 15 <= days <= 60 else "in " + place))
    if money and tuition_waived:
        extra = "health insurance included. " if "health insurance" in payoff else ""
        sub = (f"apply by {dl_short}. {extra}check who qualifies."
               if dl_short else (extra + "check who qualifies.").strip())
        out.append(("money-zero",
                    f"[[{money_short}]] a month. tuition: zero.",
                    sub,
                    f"{days} days" if days is not None and 1 <= days <= 90 else "tuition",
                    "left" if days is not None and 1 <= days <= 90 else "waived"))
    if tuition_maybe and conditional:
        out.append(("conditional-waiver",
                    "full tuition waiver. [[if]] your department picks you.",
                    "admission first, nomination second.",
                    "apply" if is_open else "tuition",
                    "now" if is_open else "waiver"))
    if no_ielts and place:
        out.append(("no-ielts",
                    f"{kind} in {place}. [[no]] ielts needed.",
                    payoff + "." if payoff else "check the other rules.",
                    "no ielts", "needed"))
    if no_fee:
        out.append(("no-fee", "application fee: [[zero]].",
                    payoff + "." if payoff else "check the deadline and documents.",
                    "apply", "free"))
    if fully and place:
        out.append(("fully-funded",
                    f"fully funded {kind} in {place}.".replace("fully", "[[fully]]", 1),
                    payoff + "." if payoff else "check benefits and eligibility.",
                    "fully", "funded"))
    if tuition_waived and place:
        out.append(("tuition-waived",
                    f"tuition [[waived]] for {'an' if kind[0] in 'aeiou' else 'a'} {kind} in {place}.",
                    payoff + "." if payoff else "check who qualifies.",
                    money_short or "tuition",
                    "a month" if money and "month" in money else "waived"))
    if is_open:
        out.append(("open",
                    (f"{kind} in {place}: applications [[open]]." if place
                     else f"this {kind}: applications [[open]]."),
                    payoff + "." if payoff else f"deadline {dl_short}." if dl_short else "check the deadline and documents.",
                    "apply", "now"))
    if place:
        out.append(("place-type",
                    f"{'an' if kind[0] in 'aeiou' else 'a'} {kind} in [[{place}]].",
                    payoff + "." if payoff else "check benefits, eligibility and dates.",
                    kind, "in " + place))
    # v32: more verified hook types so every post has >= 4 options.
    # Each one uses only a fact read from the post (date, title number,
    # duration, level, place); nothing is invented.
    art = "an" if kind[0] in "aeiou" else "a"
    if dl_short and dl and (days is None or days >= 0):
        out.append(("deadline-date",
                    (f"apply by [[{dl_short}]]: {kind} in {place}." if place
                     else f"apply by [[{dl_short}]] for this {kind}."),
                    payoff + "." if payoff else "check eligibility and documents.",
                    dl_short, "deadline"))
    if days is not None and 61 <= days <= 400:
        wk = days // 7
        out.append(("weeks-left",
                    f"[[{wk} weeks]] left to apply for this {kind}.",
                    (f"in {place}. " if place else "")
                    + (payoff + "." if payoff else f"deadline {dl_short}."),
                    str(wk), "weeks left"))
    _tt = html.unescape(f["Title"] + " " + f.get("TitleTail", ""))
    dur = re.search(r"\b(\d{1,3})[- ](days?|weeks?|months?|years?)\b", _tt, re.I) \
        or re.search(r"\b(\d{1,3})[- ](day|week|month)\b", blob)
    if dur:
        unit = dur.group(2).lower().rstrip("s")
        n = int(dur.group(1))
        dtxt = f"{n} {unit}{'s' if n != 1 else ''}"
        out.append(("duration",
                    (f"[[{dtxt}]] in {place}. one {kind}." if place
                     else f"[[{dtxt}]]. one {kind}."),
                    payoff + "." if payoff else (f"apply by {dl_short}." if dl_short
                                                 else "check eligibility and dates."),
                    str(n), unit + ("s" if n != 1 else "")))
    tnum = re.fullmatch(r"\s*(?:up to\s+)?(\d[\d,]*)\s+([A-Za-z][A-Za-z ]{2,24}?)\s*",
                        html.unescape(f.get("TitleTail", "")))
    if tnum and not re.search(r"day|week|month|year|%", tnum.group(2), re.I) \
            and re.sub(r"(?i)\bfree\s+", "", tnum.group(2)).strip():
        thing = re.sub(r"(?i)\bfree\s+", "", tnum.group(2)).strip().lower()
        out.append(("title-number",
                    (f"[[{tnum.group(1)}]] {thing}. {kind} in {place}." if place
                     else f"[[{tnum.group(1)}]] {thing}. one {kind}."),
                    payoff + "." if payoff else (f"apply by {dl_short}." if dl_short
                                                 else "check who qualifies."),
                    tnum.group(1), thing.split()[-1]))
    if identities and place:
        who1 = identities[0]
        out.append(("level-place",
                    f"{who1} students: apply in [[{place}]].",
                    payoff + "." if payoff else (f"apply by {dl_short}." if dl_short
                                                 else "check eligibility."),
                    who1.split("'")[0], "students"))
    dl_low = f.get("Deadline", "").lower()
    if not dl and re.search(r"^\s*none\b|no (?:single |application |fixed )?deadline|rolling|any ?time|all year", dl_low):
        out.append(("no-deadline",
                    (f"[[no deadline]]: {kind} in {place}." if place
                     else f"[[no deadline]] for this {kind}."),
                    payoff + "." if payoff else "apply when you are ready.",
                    "no", "deadline"))
    for b in f.get("Benefits", [])[:4]:
        lab = html.unescape(b.partition(":")[0]).strip().lower()
        if (":" in b and 2 <= len(lab.split()) <= 4 and len(lab) <= 24
                and not re.search(r"free|tuition|stipend|allowance|scholarship|not covered|note|tip", lab)):
            out.append(("benefit-lead",
                        (f"{lab}. {kind} in [[{place}]]." if place
                         else f"[[{lab}]]. one {kind}."),
                        payoff + "." if payoff else (f"apply by {dl_short}." if dl_short
                                                     else "check who qualifies."),
                        kind.split()[0], "benefit"))
            break
    if re.search(r"(?i)any country|all nationalities|every country|worldwide|from anywhere",
                 f.get("Who can apply", "")):
        out.append(("open-world",
                    f"open to [[every country]]: this {kind}.",
                    payoff + "." if payoff else (f"apply by {dl_short}." if dl_short
                                                 else "check who qualifies."),
                    "all", "countries"))
    ndocs = len(f.get("Documents", []))
    if 3 <= ndocs <= 12:
        out.append(("doc-count",
                    f"[[{ndocs} documents]] to apply for this {kind}.",
                    (f"in {place}. " if place else "")
                    + (f"apply by {dl_short}." if dl_short else "check the full list."),
                    str(ndocs), "documents"))
    # Awards (Commonwealth Youth Awards) had only 2 hooks, so the variety
    # QA blocked them. Prize hooks use the post's own top prize.
    top = _award_top(f) if _is_award(f) else ""
    if top:
        tsub = f"deadline {dl_short}." if dl_short else "check who qualifies."
        out.append(("prize-win", f"win up to [[{top}]] for your project.", tsub, top, "top prize"))
        out.append(("prize-award", f"this award pays up to [[{top}]].", tsub, top, "top prize"))
        if re.search(r"youth|young", f["Title"], re.I):
            out.append(("prize-youth", f"young leaders can win [[{top}]].", tsub, top, "top prize"))
    return out

def _hook_fits(text):
    """Same test the cover QA runs: 3 balanced lines (or fewer words),
    every word kept, font never below 64px. Unfit hooks are dropped
    before picking, so a long place or level never fails the post."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from render_visual import hook_font_size, hook_plain_lines
        lines = hook_plain_lines(text)
        words = len(text.replace("[[", "").replace("]]", "").split())
        return (len(lines) == min(3, words) and all(lines)
                and " ".join(lines) == " ".join(
                    text.replace("[[", "").replace("]]", "").lower().split())
                and 64 <= hook_font_size(text, base=142, width=620) <= 142)
    except Exception:
        return True

def pick_hook(f, country, level_word, url=""):
    cands = hook_candidates(f, country, level_word)
    fit = [c for c in cands if _hook_fits(c[1])]
    cands = fit or cands
    if not cands:
        return None
    by_formula = {}
    for cand in cands:
        by_formula.setdefault(cand[0], cand)
    # Course/list number hooks and true urgency (<=7 days) lead.
    # 8-14 days joins the rotation as "countdown" instead of forcing
    # the same "closes in X days" cover every time.
    days = days_left(f)
    forced = None
    if cands[0][0] in ("course-list", "list-deadlines"):
        forced = cands[0]
    elif cands[0][0].startswith("course-"):
        # single course: rotate place-first and plain hooks by article
        roll = int(hashlib.sha256(((url or f["Title"]) + "|course-v1")
                   .encode()).hexdigest(), 16) % len(cands)
        forced = cands[roll]
    elif "urgency" in by_formula and days is not None and days <= 7:
        forced = by_formula["urgency"]
    if forced:
        formula, text, sub, b_top, b_bottom = forced
        return {"formula": formula, "text": text, "sub": sub,
                "badge_top": b_top, "badge_bottom": b_bottom,
                "candidates": [c[0] for c in cands]}
    # v31 rotation: verified formulas rotate by article, money is
    # only one option in the pool (never the automatic winner).
    pool_names = ["country-pays", "benefit-stack", "identity",
                  "number-countries", "countdown", "stop-paying",
                  "tuition-waived", "fully-funded", "no-ielts",
                  "no-fee", "conditional-waiver", "deadline-date",
                  "weeks-left", "duration", "title-number", "level-place",
                  "no-deadline", "benefit-lead", "doc-count", "open-world"]
    money_hook = by_formula.get("money-zero") or by_formula.get("money-place")
    pool = [by_formula[n] for n in pool_names if n in by_formula]
    if money_hook:
        pool.append(money_hook)
    if len(pool) < 3 and "open" in by_formula:
        pool.append(by_formula["open"])
    if not pool:
        pool = cands
    roll = int(hashlib.sha256(((url or f["Title"]) + "|hook-v31").encode())
               .hexdigest(), 16) % len(pool)
    formula, text, sub, b_top, b_bottom = pool[roll]
    return {"formula": formula, "text": text, "sub": sub,
            "badge_top": b_top, "badge_bottom": b_bottom,
            "candidates": [c[0] for c in cands]}


def big_number_for(f, hook=None):
    """One huge payoff number, never repeating the hook's own fact
    (v13: no duplicate big number + badge/hook same fact)."""
    if is_list_article(f):
        return {"value": str(len(f["ListItems"])),
                "label": "deadlines to check"}
    if is_course_list(f):
        total, cred = course_counts(f)
        if total:
            return {"value": str(total), "label": "free ai courses"
                    if re.search(r"\bai\b", f["Title"], re.I) else "free courses"}
    money = _money_fact(f)
    days = days_left(f)
    hook_text = ((hook or {}).get("text", "") if isinstance(hook, dict) else "")
    money_short = money.split(" a ")[0].replace(" million", "m") if money else ""
    if days is not None and 0 <= days <= 14 and f"{days} days" not in hook_text:
        return {"value": str(days), "label": "days left to apply"}
    if money and money_short not in hook_text:
        per = re.search(r"a (month|week|day|year)$", money)
        label = f"a {per.group(1)}" if per else "maximum allowance"
        m = re.search(r"for (\d+) months", " ".join(f.get("Benefits", [])), re.I)
        if m and per and per.group(1) == "month":
            label = f"a month for {m.group(1)} months"
        return {"value": money_short, "label": label}
    if days is not None and days > 0 and f"{days} days" not in hook_text:
        return {"value": str(days), "label": "days left to apply"}
    m = re.search(r"(\d+)\s*(months|weeks)", " ".join(f.get("Benefits", [])) + " " + f.get("Intro", ""), re.I)
    if m:
        return {"value": m.group(1), "label": f"{m.group(2).lower()} programme"}
    if money:
        per = re.search(r"a (month|week|day|year)$", money)
        return {"value": money_short, "label": f"a {per.group(1)}" if per else "maximum allowance"}
    return {"value": type_of(f), "label": "applications open"
            if f.get("Status", "").lower().startswith("open") else "see the guide"}

def _direct_row(label, desc, tag=None):
    label = clean_slide_line(label, 52)
    # One date format in row text too ("from January 2026" in a
    # benefits row failed the date-format QA and blocked preview).
    desc = clean_slide_line(fmt_date(desc), 110)
    if not label or not desc:
        return None
    row = {"n": "01", "b": esc(label), "s": esc(desc)}
    if tag:
        row["tag"] = tag
    return row

def _fallback_rows(f, kind):
    """Real rows from the summary box / intro / course table when an
    article has no Benefits/Eligibility list sections (course/list
    articles). Never filler: every line is an article fact."""
    rows = []
    total, cred = course_counts(f)
    if kind == "benefits":
        if f.get("What it covers"):
            rows.append(_direct_row(
                "Free certificate or badge" if cred else "Included learning",
                f["What it covers"].rstrip(".") + ".", ["t1", "Included"]))
        if cred and total:
            rows.append(_direct_row(
                f"{cred} of {total} give a credential",
                ("One course gives no certificate, so check before you start."
                 if total - cred == 1 else
                 "Check the credential column before you start each course."),
                ["t1", "Included"]))
        providers = [c["provider"] for c in f.get("CourseList", [])
                     if c.get("provider")]
        if providers:
            names = ", ".join(dict.fromkeys(
                re.sub(r"\s*\(.*?\)", "", p) for p in providers))[:72].rsplit(",", 1)[0]
            rows.append(_direct_row(
                "Trusted providers",
                f"Providers include {names.rstrip(', ')}.", ["t2", "Included"]))
        if re.search(r"self-paced|no deadline",
                     f.get("Deadline", "") + f.get("Intro", ""), re.I):
            rows.append(_direct_row(
                "Self-paced, no deadline",
                "Start anytime and learn at your own pace.",
                ["t2", "Included"]))
        for c in f.get("CourseList", [])[:3]:
            if c.get("credential", "").lower().startswith("yes"):
                rows.append(_direct_row(
                    short(c["course"], 40),
                    f"{c['provider']}. {c['credential']}"
                    + (f", {c['time'].lower()}." if c.get("time") else "."),
                    ["t2", "Included"]))
    else:  # eligibility
        if f.get("Who can apply"):
            rows.append(_direct_row("Open to learners",
                                    f["Who can apply"].rstrip(".") + "."))
        if f.get("Level"):
            rows.append(_direct_row("Level",
                                    f["Level"].rstrip(".") + "."))
        if f.get("How to apply"):
            rows.append(_direct_row("How to join",
                                    f["How to apply"].rstrip(".") + "."))
        if f.get("How"):
            first = complete_sentence(
                " ".join(re.split(r"(?<=[.!?])\s+", f["How"][0])[1:]), 110)
            if first:
                rows.append(_direct_row("Start here", first))
        elif re.search(r"international learners|anyone online|open to",
                       f.get("Intro", "") + f.get("Who can apply", ""), re.I):
            rows.append(_direct_row(
                "Open online",
                "Open to international learners online."))
    return [r for r in rows if r]

def _sentence_case(text):
    """Professional sentence capitalization: first letter and after
    each full stop (fixes '... badge. all self-paced')."""
    t=(text or "").strip()
    t=re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m.group(1)+m.group(2).upper(), t)
    return t

def _list_display_name(name):
    # Drop the country suffix ("KAUST Scholarship, Saudi Arabia");
    # keep the real programme name whole, never truncated.
    return re.split(r",\s+(?=[A-Z])", name)[0].strip()

def _list_row(item):
    cov = re.sub(r"\s+", " ", item.get("coverage", "")).strip().rstrip(".")
    cov = cov.replace(": ", " ", 1)
    if cov and not cov[:2].isupper():
        cov = cov[0].lower() + cov[1:]
    _dl = fmt_date(item['deadline'])
    desc = (f"Closes {_dl}" if re.search(r"\d", _dl)
            else f"Deadline: {_dl[:1].lower() + _dl[1:]}")
    if cov:
        desc += f", {cov}"
    desc = desc.rstrip(".") + "."
    return _direct_row(_list_display_name(item["name"]), desc,
                       ["t4", "Deadline"])

def _list_rows(f):
    """(slide2 earliest items, slide4 next items), future first.
    Every row is a real list item + its real deadline/coverage."""
    items = sorted(f.get("ListItems", []),
                   key=lambda it: _parse_date_text(it.get("deadline", ""))
                   or today_dubai())
    _dated = [it for it in items if _parse_date_text(it.get("deadline", ""))
              and _parse_date_text(it.get("deadline", "")) >= today_dubai()]
    _undated = [it for it in items if not _parse_date_text(it.get("deadline", ""))]
    future = _dated + _undated
    pool = future if len(future) >= 3 else items
    first = [r for r in (_list_row(it) for it in pool[:3]) if r]
    nxt = [r for r in (_list_row(it) for it in pool[3:7]) if r]
    if len(nxt) < 2:  # short list: show the last deadlines instead
        nxt = [r for r in (_list_row(it) for it in pool[-3:]) if r]
    for rows in (first, nxt):
        for i, r in enumerate(rows, 1):
            r["n"] = f"{i:02d}"
    return first, nxt

def build_content(f):
    """v8 standard: exactly 5 slides — cover, benefits,
    eligibility+documents, deadlines, CTA. No filler cards."""
    country, keyword = country_of(f), keyword_for(f)
    year = (re.search(r"\b(20\d{2})\b", f["Title"]) or [None, ""])[1]
    programme = short(re.sub(r"\b20\d{2}\b.*$", "", f["Title"]).strip(" -"), 44)
    pill_text = (f"{programme} {year}".strip()
                 if type_of(f) in programme.lower()
                 else f"{programme} · {type_of(f)} {year}".strip())
    level_word = {"Master’s": "master's", "Master&rsquo;s": "master's",
                  "PhD": "phd", "Bachelor’s": "bachelor's",
                  "Bachelor&rsquo;s": "bachelor's"}.get(level_of(f), "studies")
    hook = pick_hook(f, country, level_word, URL)
    big = big_number_for(f, hook)
    path = re.sub(r"^https?://[^/]+", "", URL or "").rstrip("/") or "/"
    inq = inquiry_date(f)
    warning = ""
    if inq and inq >= today_dubai():
        warning = (f"Questions close {inq.strftime('%d %b').lstrip('0')} "
                   f"— ask before then.")
    slides = [{"type": "hook", "warning": esc(warning),
               "pill": esc(pill_text if len(pill_text) <= 52 else
                           (f"{short(programme, max(12, 52 - len(type_of(f)) - len(year) - 4))} · {type_of(f)} {year}".strip()
                            if type_of(f) not in programme.lower() else short(pill_text, 52))),
               "date": esc(deadline_display(f)),
               "date_label": ("Deadlines" if is_list_article(f)
                              else "Apply by" if _deadline_date(f)
                              else "Self-paced" if deadline_display(f) == "SELF-PACED"
                              else "Applications"),
               "sub": esc(hook["sub"] if hook else ""),
               "hook": hook, "big": big}]

    list_first, list_next = _list_rows(f) if is_list_article(f) else ([], [])
    if is_list_article(f):
        # Slide 2 = earliest real list items with deadlines/coverage.
        slides.append({"type": "rows", "kind": "funding",
                       "tag": "First deadlines",
                       "plain": "which close", "accent": "first?",
                       "rows": list_first, "big": big})
    else:
        benefits = f["Benefits"]
        covered = [b for b in benefits if not b.lower().startswith("not covered")]
        not_covered = [b for b in benefits if b.lower().startswith("not covered")]
        rows = make_rows(covered, 3, benefit_tag, funding=True)
        if len(rows) < 3:  # course/list: summary + intro + course table
            seen = {html.unescape(r["b"]).lower() for r in rows}
            for r in _fallback_rows(f, "benefits"):
                if len(rows) >= 4:
                    break
                if html.unescape(r["b"]).lower() not in seen:
                    rows.append(r)
        if len(rows) < 2:
            # v32: posts with no benefit list (multi-university lists)
            # use their own quick facts, never filler.
            seen = {html.unescape(r["b"]).lower() for r in rows}
            _hosts = _host_list(f)
            _tc = re.fullmatch(r"\s*(\d{1,3})\s+(awards|scholarships|programs|programmes|grants)\s*",
                               html.unescape(f.get("TitleTail", "")), re.I)
            _have_s = {html.unescape(r["s"]).lower().rstrip(".") for r in rows}
            for lab, val in (("Coverage", f.get("What it covers", "")
                              if f.get("What it covers", "").lower().rstrip(".") not in _have_s else ""),
                             ("Universities", ", ".join(_hosts[:4]) + (" and more" if len(_hosts) > 4 else "")
                              if len(_hosts) >= 3 else ""),
                             ("Awards", f"{_tc.group(1)} {_tc.group(2).lower()} in one place" if _tc else "")):
                if val and lab.lower() not in seen and len(rows) < 3:
                    r = _direct_row(lab, complete_sentence(val.rstrip(".") + ".", 110) or "")
                    if r:
                        rows.append(r); seen.add(lab.lower())
        rows += make_rows(not_covered[:1], 1, benefit_tag, funding=True)
        rows = rows[:4]
        for i, r in enumerate(rows, 1):
            r["n"] = f"{i:02d}"
        slides.append({"type": "rows", "kind": "funding", "tag": "Benefits",
                       "plain": "what do you", "accent": "get?", "rows": rows,
                       "big": big})

    elig = [e for e in f["Eligibility"]
            if not e.lower().startswith(("degree level", "english exemption", "not accepted"))
            and not HEDGE.search(e)]
    def elig_rank(e):
        low = e.lower()
        for i, w in enumerate(("degree:", "study progress", "enrolment",
                               "english:", "field:", "nationality", "age",
                               "experience", "time:", "insurance")):
            if low.startswith(w):
                return i
        return 9
    if is_list_article(f):
        rows = [r for r in (
            _direct_row("Who can apply",
                        f["Who can apply"].rstrip(".") + ".")
            if f.get("Who can apply") else None,
            _direct_row("Levels", f["Level"].rstrip(".") + ".")
            if f.get("Level") else None,
            _direct_row("How to apply",
                        f["How to apply"].rstrip(".") + ".")
            if f.get("How to apply") else None) if r]
    else:
        rows = make_rows(sorted(elig, key=elig_rank), 3, require_desc=True)
        # label-only rows (no description) are dropped later as empty
        # cards; drop them now so verified fallback rows can fill in
        rows = [r for r in rows if html.unescape(r.get("s", "")).strip()]
    if len(rows) < 3 and not is_list_article(f):
        seen = {html.unescape(r["b"]).lower() for r in rows}
        for r in _fallback_rows(f, "eligibility"):
            if len(rows) >= 4:
                break
            if html.unescape(r["b"]).lower() not in seen:
                rows.append(r)
    if len(rows) < 2 and not is_list_article(f):
        # v32: the post's own quick facts (Who can apply / Level / How
        # to apply) are verified rows when the list has no labels.
        seen = {html.unescape(r["b"]).lower() for r in rows}
        for lab, key in (("Who can apply", "Who can apply"), ("Level", "Level"),
                         ("How to apply", "How to apply")):
            v = re.sub(r"\s+", " ", f.get(key, "") or "").strip()
            if v and lab.lower() not in seen and len(v) <= 110 and not validate_line(v, 110):
                r = _direct_row(lab, v.rstrip(".") + ".")
                if r:
                    rows.append(r); seen.add(lab.lower())
    rows = rows[:4]
    for i, r in enumerate(rows, 1):
        r["n"] = f"{i:02d}"
    # exact degree-completion requirement stays verbatim (date included)
    for r in rows:
        r["s"] = esc(fmt_date(html.unescape(r["s"])))
    docs = document_chips(f)
    how_first = make_rows(f["How"], 1, require_desc=True)
    slides.append({"type": "rows", "kind": "eligibility",
                   "tag": "Eligibility · Documents" if docs else "Eligibility",
                   "plain": "can you",
                   "accent": "join?" if is_course_list(f) else "apply?",
                   "rows": rows,
                   "big": big, "documents": docs,
                   "how_first": how_first[0] if how_first else None})

    date_rows = []
    # Normalise Date|Event tables (UNESCO) to (event, date): label
    # was the date and value the event, so ranking/tagging failed
    # and the launch date took a row. Candidate deadline first,
    # nomination deadline second, both in 28 Jan 2027 format.
    def _norm_date_pair(pair):
        a, b = pair
        date_re = (r"^(?:\d{1,2}\s+(?:to\s+\d{1,2}\s+)?(?:" + "|".join(MONTHS) +
                   r")\s+20\d{2}|(?:" + "|".join(MONTHS) + r")\s+(?:to\s+(?:"
                   + "|".join(MONTHS) + r")\s+)?20\d{2})\b")
        if re.match(date_re, a.strip(), re.I) and not re.match(date_re, b.strip(), re.I):
            # keep time/timezone tail from event text with the date
            tail = re.search(r"\b(midnight.*|\d{1,2}:\d{2}.*)$", b)
            event = re.sub(r"\s+(by\s+)?(midnight|\d{1,2}:\d{2}).*$", "", b).strip()
            when = a.strip() + (f", {tail.group(1).strip()}" if tail else "")
            return (event, when)
        return pair
    def date_rank(pair):
        low = pair[0].lower()
        if "deadline" in low and "nominat" not in low:
            return 0
        if "nominat" in low:
            return 1
        for i, w in enumerate(("programme dates", "program dates",
                               "inquiries", "notified", "results", "open",
                               "screen", "select", "award", "start")):
            if w in low:
                return i + 2
        return 9
    pool = [_norm_date_pair(d) for d in f["Dates"]
            if "self-funded" not in d[0].lower() and "semester" not in d[0].lower()
            and "launch" not in (d[0] + " " + d[1]).lower()]
    chosen = sorted(pool, key=date_rank)[:4]
    chosen = [d for d in pool if d in chosen]  # back to article order
    for event, when in chosen:
        low = event.lower()
        if "self-funded" in low or "semester" in low:
            continue
        if "programme dates" in low or "program dates" in low:
            event = type_of(f).title()
        tag = (["t4", "Deadline"] if "deadline" in low or "nominat" in low else
               ["t1", "Open"] if "open" in low else
               ["t2", "Result"] if "result" in low or "decision" in low
               else ["t3", "Note"])
        # label = event, value = full date+time+timezone, never cut;
        # "(time and time zone not stated)" becomes a small note
        when_fmt = fmt_date(when)
        note = ""
        m = re.search(r"\((time[^)]*not stated[^)]*)\)", when_fmt, re.I)
        if m:
            note = m.group(1)
            when_fmt = re.sub(r"\s*\([^)]*not stated[^)]*\)", "", when_fmt).strip()
        date_rows.append({"n": f"{len(date_rows)+1:02d}", "b": esc(event),
                          "s": esc(when_fmt), "note": esc(note), "tag": tag})
    if not date_rows and f.get("Deadline"):
        date_rows = [{"n": "01", "b": "Application deadline",
                      "s": esc(deadline_display(f)), "tag": ["t4", "Deadline"]}]
    if is_list_article(f):
        date_rows = list_next  # next real deadlines after slide 2
    for _r in date_rows:  # bare "Deadline" label -> "Application deadline"
        if html.unescape(_r.get("b", "")).strip().lower() == "deadline":
            _r["b"] = esc("Application deadline")
    slides.append({"type": "dates", "kind": "dates", "tag": "Deadlines",
                   "plain": ("what closes" if is_list_article(f)
                             else "when can you" if is_course_list(f)
                             else "when does it"),
                   "accent": ("next?" if is_list_article(f)
                              else "start?" if is_course_list(f) else "close?"),
                   "rows": date_rows,
                   "stat_label": "next deadline" if is_list_article(f) else "",
                   "big": big, "warning": esc(warning),
                   "save": ("Save this post before the deadline."
                            if _deadline_date(f)
                            else "Save this post for later.")})

    slides.append({"type": "cta", "keyword": keyword.upper(),
                   "path": path, "big": big,
                   "cta_eyebrow": CTA_EYEBROW,
                   "cta_heading": CTA_HEADING, "cta_text": CTA_TEXT})
    # Final sanitise: every slide line must be complete and QA-clean.
    # Lines that cannot be cleaned are dropped/replaced, never shown
    # truncated; QA below still blocks anything that slips through.
    for s in slides:
        # hook text was never sanitised (production-only QA fail):
        # clean it, else fall back to a safe type+place hook
        if s.get("hook"):
            plain = s["hook"]["text"].replace("[[", "").replace("]]", "")
            if validate_line(plain, 110):
                cleaned = clean_slide_line(plain)
                if cleaned:
                    s["hook"]["text"] = cleaned
                else:
                    s["hook"]["text"] = (f"{type_of(f)} in {country.lower()}."
                                         if country else f"this {type_of(f)}.")
        if s.get("sub") is not None:
            s["sub"] = esc(_sentence_case(clean_slide_line(html.unescape(s["sub"])) or
                           "Check benefits, eligibility and dates."))
        if s.get("warning"):
            s["warning"] = esc(clean_slide_line(html.unescape(s["warning"])))
        for key in ("pill", "date", "date_label", "save", "tag",
                    "plain", "accent"):
            if s.get(key):
                cleaned = clean_slide_line(html.unescape(s[key]), 90)
                if not cleaned and key == "save":
                    cleaned = ("Save this post before the deadline."
                               if _deadline_date(f)
                               else "Save this post for later.")
                s[key] = esc(cleaned)
        if s.get("big"):
            for key in ("value", "label"):
                v = clean_slide_line(str(s["big"].get(key, "")), 60)
                if v:
                    s["big"][key] = v
        if s.get("documents") is not None:
            s["documents"] = [c for c in
                              (clean_slide_line(d, 34) for d in s["documents"])
                              if c and _is_real_doc_chip(c)]
            if s.get("kind") == "eligibility":
                s["tag"] = ("Eligibility · Documents" if s["documents"]
                            else "Eligibility")
        kept = []
        _slide_heading = re.sub(r"[^a-z0-9 ]", "", (html.unescape(s.get("plain","")) + " " + html.unescape(s.get("accent",""))).lower()).strip()
        _seen_headings = set()
        for r in s.get("rows", []):
            limit = 110
            b = clean_slide_line(html.unescape(r.get("b", "")), 90)
            desc = clean_slide_line(html.unescape(r.get("s", "")), limit)
            if not b:
                continue
            _hb = re.sub(r"[^a-z0-9 ]", "", b.lower()).strip()
            if _hb and (_hb == _slide_heading or _hb in _seen_headings):
                continue  # no duplicate slide/row headings
            _seen_headings.add(_hb)
            if not desc:
                if b.lower().startswith("not covered"):
                    desc = "Not covered by this programme."
                else:
                    continue  # drop empty card; QA fails if too few rows
            r["b"], r["s"] = esc(b), esc(_sentence_case(desc))
            if r.get("note"):
                r["note"] = esc(clean_slide_line(html.unescape(r["note"]), 90))
            if r.get("tag"):
                r["tag"] = [r["tag"][0],
                            clean_slide_line(str(r["tag"][1]), 30) or "Note"]
            kept.append(r)
        if s.get("rows") is not None:
            s["rows"] = kept  # empty/filler rows fail QA, never padded
            for i, r in enumerate(kept, 1):
                r["n"] = f"{i:02d}"
    content = {"name": "post", "theme": theme_for(f), "slides": slides,
               "keyword": keyword, "path": path}
    issues = validate_content(content)
    if issues:
        print("slide text QA issues:", "; ".join(issues))
    # Dates slide: 'time zone not stated' is a note, not part of the date
    for _s in content.get("slides", []):
        if _s.get("kind") == "dates":
            for _r in _s.get("rows", []):
                _t = html.unescape(_r.get("s", ""))
                _m = re.search(r"[,;(]?\s*\(?((?:time|time zone|timezone|exact time)[^,;()]*not stated)\)?", _t, re.I)
                if _m:
                    _r["s"] = esc(_t[:_m.start()].strip(" ,;(") + _t[_m.end():].rstrip(")"))
                    if not _r.get("note"):
                        _r["note"] = esc(_m.group(1)[:1].upper() + _m.group(1)[1:])
    return content, keyword

# ---------- /table style: single table poster (Khalid files 2026-12-21) ----------
def _short_value(text, max_len=44):
    """Short complete table value, never wrapped/truncated mid-phrase:
    first clean clause that fits, else '' so the row is dropped."""
    t = re.sub(r"\s+", " ", html.unescape(str(text or ""))).strip()
    t = re.sub(r"\barticles\b", "guides", t, flags=re.I)
    t = re.sub(r"\barticle\b", "guide", t, flags=re.I)
    if not t:
        return ""
    for cand in [t] + [c.strip() for c in re.split(r";|,(?!\d)|\s+—\s+|\s+-\s+", t)]:
        cand = cand.strip().rstrip(".")
        if cand and len(cand) <= max_len and not validate_line(cand, max_len):
            return cand
    return ""

def _org_short(f):
    if is_list_article(f):
        return f"{len(f['ListItems'])} scholarships"
    host = re.sub(r"\s+", " ", f.get("Host", "")).strip()
    # A bracket holding a comma ("Germany (Section 20a, Residence Act)")
    # is a note, not a list: drop it so no split cuts it in half.
    host = re.sub(r"\s*\([^()]*,[^()]*\)", "", host).strip()
    lead = re.match(r"(.+?),\s*(?:managed|administered|run|funded|offered|an initiative|"
                    r"a programme|a program|part)\b", host, re.I)
    if lead:
        name = re.sub(r"\s*\(.*?\)", "", lead.group(1)).strip()
        if 3 <= len(name) <= 44:
            return name
    if is_course_list(f) and host:
        names = [re.sub(r"\s*\(.*?\)", "", n).strip()
                 for n in host.split(",") if n.strip()]
        if len(names) > 3:
            return ", ".join(names[:3]) + " and more"
        return ", ".join(names)
    if "," in host:  # "Graduate School of Science, University of Tokyo (Japan)"
        # "Nanyang Technological University (NTU), Singapore" -> "NTU Singapore"
        # (tail alone would wrongly read just "Singapore")
        m = re.search(r"\(([A-Z][A-Za-z0-9&.-]{1,9})\)\s*,\s*(.+)$", host)
        if m and len(m.group(1) + " " + m.group(2).strip()) <= 40:
            return m.group(1) + " " + m.group(2).strip()
        tail = host.rsplit(",", 1)[1].strip()
        tail = re.sub(r"\s*\(.*?\)\s*$", "", tail).strip()
        if 3 <= len(tail) <= 40:
            return tail
    return _short_value(host, 40) or _short_value(
        re.sub(r"\b20\d{2}\b.*$", "", f["Title"]), 40)

def _table_title_lines(title):
    """Balanced 2-3 title lines for /table, never mid-word truncated.
    Two lines only when the longest line is short enough for the big
    60px title; long titles (e.g. Nanyang President's Graduate
    Scholarship 2027 in Singapore) wrap to three balanced lines so
    nothing overflows the frame. Renderer auto-fit is the backstop."""
    words = re.sub(r"\s+", " ", str(title or "")).strip().split()
    if len(words) <= 2:
        return [" ".join(words)] if words else ["Insurab opportunity"]
    def best_split(n):
        best, best_score = None, None
        # all ways to cut words into n non-empty lines
        def cuts(start, left, acc):
            if left == 1:
                yield acc + [(start, len(words))]
                return
            for end in range(start + 1, len(words) - left + 2):
                yield from cuts(end, left - 1, acc + [(start, end)])
        for spans in cuts(0, n, []):
            lines = [" ".join(words[a:b]) for a, b in spans]
            if any(len(x) > 38 for x in lines):
                continue
            score = max(len(x) for x in lines) * 10 \
                + (max(len(x) for x in lines) - min(len(x) for x in lines))
            for x in lines[:-1]:  # avoid dangling preposition/article
                if re.search(r"\b(with|for|in|of|to|and|the|a|an)$", x, re.I):
                    score += 25
            if min(len(x) for x in lines) < 8:  # orphan short line
                score += 25
            if best_score is None or score < best_score:
                best, best_score = lines, score
        return best
    two = best_split(2)
    if two and max(len(x) for x in two) <= 26:
        return two
    three = best_split(3)
    if three and max(len(x) for x in three) <= 30:
        return three
    return two or three or [" ".join(words)]

def _country_display(country):
    return {"UK": "the UK", "USA": "the USA", "UAE": "the UAE",
            "Netherlands": "the Netherlands"}.get(country, country)

def _benefit_items(f):
    out = []
    for item in f.get("Benefits", []):
        label, sep, rest = str(item).partition(":")
        if sep and len(label) <= 42:
            out.append((label.strip().lower(), rest.strip()))
        else:
            out.append(("", str(item).strip()))
    return out

def _table_open_to(f, country):
    who = re.sub(r"\s+", " ", f.get("Who can apply", "")).strip()
    low = who.lower()
    if country and re.search(r"undergraduates?[^.]*outside", low):
        return "Undergraduates outside " + country
    if re.search(r"all nationalities|any citizenship|any country", low):
        return "All nationalities"
    if "international students" in low:
        return "International students"
    if re.search(r"learners worldwide|everyone worldwide|anyone online", low):
        return "Learners worldwide"
    m = re.search(r"(citizens of [^,.;]+)", who, re.I)
    if m:
        value = re.sub(r"(?i)^(citizens of) the ", r"\1 ", m.group(1))
        return _short_value(value[0].upper() + value[1:], 44)
    return _short_value(who, 44)

def _table_levels(level):
    found = [(label, re.search(pat, level, re.I)) for label, pat in (
        ("Bachelor’s", r"bachelor|undergraduate"), ("Master’s", r"master"),
        ("PhD", r"\bphd\b|doctora"))]
    return [label for label, m in found if m]

def _stipend_by_level(value, text, levels):
    """One figure next to several levels must say whose it is."""
    if len(levels) < 2 or not value.endswith("/month"):
        return value
    amount = value.split("/")[0]
    figures = set(re.findall(r"(?:CNY|HUF|JPY|KRW|USD|EUR)\s?[\d,]+|[€$£]\s?[\d,]+", text))
    if len(figures) < 2:
        return value
    number = lambda x: int(re.sub(r"\D", "", x) or 0)
    if number(amount) >= max(number(x) for x in figures):
        return "Up to " + value
    if re.search(re.escape(amount) + r"[^.;]*bachelor[^.;]*master", text, re.I):
        return value + " (BSc, MSc)"
    return "From " + value

def _is_award(f):
    return type_of(f) == "programme" and bool(
        re.search(r"\bawards?\b", f.get("Title", ""), re.I))

def _award_top(f):
    m = re.search(r"up to\s+([€$£]\s?\d[\d,]*\d)", f.get("TitleTail", ""), re.I)
    return m.group(1) if m else ""

def _award_rows(f, country):
    """Awards: who, experience and prize, only as the article states them."""
    rows = []
    def add(label, value):
        value = _short_value(value)
        if value:
            rows.append([label, value])
    text = " ".join(f.get("Eligibility", []) + f.get("Benefits", []))
    add("Organization", _org_short(f))
    age = re.search(r"\baged (\d{1,2} to \d{1,2})\b", f.get("Level", ""), re.I)
    add("Age", age.group(1) if age else "")
    who = re.search(r"citizens of the (\d+) (\w+) member countries",
                    f.get("Who can apply", ""), re.I)
    add("Open To", f"{who.group(1)} {who.group(2)} countries" if who
        else _table_open_to(f, country))
    months = re.search(r"at least (\d+) months", text, re.I)
    if months and "youth-led" in text.lower():
        add("Experience", f"{months.group(1)}+ months on a youth-led project")
    finalists = re.search(r"picks (\d+) finalists[^.]*?\breceives a ([€$£]\d[\d,]*\d)", text, re.I)
    if finalists:
        add("Finalists", f"{finalists.group(1)} finalists get {finalists.group(2)} each")
    top = _award_top(f)
    add("Prize", f"Up to {top}" if top else f.get("What it covers", ""))
    return rows

def _table_specific_rows(f, country):
    """Reference-style specific rows (Host/Level/Tuition/Stipend/
    Housing/Open To), only from verified article facts. A row is
    omitted when the article does not state it; never invented."""
    blob = " ".join([f["Title"], f.get("Intro", ""),
                     f.get("What it covers", "")]
                    + f.get("Benefits", [])).lower()
    items = _benefit_items(f)
    def item_text(*words):
        return " ".join(rest for label, rest in items
                        if any(w in label for w in words))
    rows = []
    def add(label, value):
        value = _short_value(value)
        if value and label.lower() not in [r[0].lower() for r in rows]:
            rows.append([label, value])
    add("Host", _org_short(f))
    level = f.get("Level", "")
    levels = _table_levels(level)
    if len(levels) > 1:
        level = ", ".join(levels)
    elif "bachelor" in level.lower() and "student" in level.lower():
        level = "Bachelor’s students"
    age = re.search(r"\baged (\d{1,2} to \d{1,2})\b", level, re.I)
    if age:
        add("Age", age.group(1))
    else:
        add("Level", level)
    # Tuition
    tuition = item_text("tuition")
    if tuition or re.search(r"tuition[- ]free|free tuition|tuition fee|"
                            r"covers? (the )?(annual |full )?tuition", blob):
        if re.search(r"partial", tuition, re.I):
            add("Tuition", "Partial tuition support")
        elif "annual tuition" in blob:
            add("Tuition", "Annual tuition fee covered")
        elif re.search(r"full tuition|tuition.*fully covered|fully covered.*tuition", blob):
            add("Tuition", "Full tuition covered")
        elif re.search(r"tuition[- ]free|free tuition", blob):
            add("Tuition", "Tuition-free")
        else:
            add("Tuition", "Tuition fee covered")
    # Stipend (periodic) or Allowance (one-time/range)
    money = _money_fact(f)
    stipend_text = item_text("stipend")
    if money and re.search(r"a (month|week|day|year)$", money):
        value = re.sub(r" a (month|week|day|year)$", r"/\1", money)
        add("Stipend", _stipend_by_level(value, stipend_text, levels))
    elif stipend_text:
        m = re.search(r"((?:HUF|JPY|KRW|USD|EUR|GBP|AED|QAR|SAR|"
                      r"S\$|US\$|[€$£¥])\s?[\d,]+(?:\.\d+)?)"
                      r"\s*(?:/|per |a )?(month|week|year)?",
                      stipend_text, re.I)
        if m:
            add("Stipend", re.sub(r"\s+", "", m.group(1)) +
                ("/" + m.group(2).lower() if m.group(2) else ""))
    if not any(r[0] == "Stipend" for r in rows):
        allowance = item_text("allowance")
        if money or allowance:
            is_range = bool(re.search(
                r"[\d,]{5,}\s+to\s+[\d,]{5,}|depending on your home region|up to",
                blob))
            one_time = "one-time" in blob or "one time" in blob
            if money:
                add("Allowance", ("Up to " if is_range else "") +
                    money.split(" a ")[0] +
                    (" one-time" if one_time else " allowance"))
            elif allowance:
                add("Allowance", allowance)
        elif _ff(blob):
            add("Funding", "Fully funded")
        elif f.get("What it covers"):
            add("Funding", f.get("What it covers", ""))
    # Housing
    housing = item_text("housing", "accommodation", "dorm")
    either = re.search(r"(?:dorm|dormitory)[^.]*?,? or ((?:HUF|JPY|KRW|CNY|USD|EUR|[€$£])"
                       r"\s?[\d,]+) a month towards rent", housing, re.I)
    if either:
        add("Housing", f"Dorm place or {either.group(1)}/month")
    elif re.search(r"dormitory, or an accommodation subsidy", housing, re.I):
        add("Housing", "Free dorm or housing subsidy")
    elif re.search(r"free (dorm|housing|accommodation)|housing: free|"
                 r"accommodation for the whole stay", blob):
        m = re.search(r"free dorm or ((?:HUF|USD|EUR|[€$£])\s?[\d,]+)"
                      r"\s*(?:/|per |a )?month", blob, re.I)
        add("Housing", f"Free dorm or {m.group(1)}/month" if m
            else "Free housing included")
    elif re.search(r"priority for campus accommodation|"
                   r"priority.*campus housing", blob):
        add("Housing", "Priority campus housing")
    elif housing and not re.search(r"not covered|not mentioned|no housing",
                                   housing, re.I):
        add("Housing", housing)
    # Extra specific rows only if space remains before Open To.
    extras = []
    prog = next((v for k, v in f.get("Dates", [])
                 if "programme dates" in k.lower()
                 or "program dates" in k.lower()), "")
    if prog:
        extras.append(["Duration", _short_value(prog.capitalize())])
    if re.search(r"return flight|airfare.*covered|flight.*covered", blob):
        extras.append(["Also Covers", "Return flight"])
    if country and len(rows) < 4:
        extras.append(["Location", country])
    open_to = _table_open_to(f, country)
    for label, value in extras:
        if len(rows) < 5:  # keep a slot for Open To
            add(label, value)
    add("Open To", open_to)
    return rows[:6]

def build_table_content(f):
    """Single table poster content: 5-7 short verified rows,
    Deadline always last. No invented funding/deadline/eligibility;
    'fully funded' only when the article says so explicitly."""
    country, keyword = country_of(f), keyword_for(f)
    kind = type_of(f)
    award = _is_award(f)
    if award:
        kind = "award"
    path = re.sub(r"^https?://[^/]+", "", URL or "").rstrip("/") or "/"
    blob = " ".join([f["Title"], f.get("Intro", ""),
                     f.get("What it covers", "")]
                    + f.get("Benefits", [])).lower()
    rows = []
    def add(label, value):
        value = _short_value(value)
        if value and label.lower() not in [r[0].lower() for r in rows]:
            rows.append([label, value])
    if is_course_list(f):
        add("Organization", _org_short(f))
        total, cred = course_counts(f)
        add("Level", f.get("Level", ""))
        add("Mode", "Online, self-paced")
        add("Open To", _table_open_to(f, country) or "Learners worldwide")
        add("Funding", "Free lessons" if "free" in blob else "")
        if is_single_course(f) and re.search(r"free [^,.;]{0,30}certificat",
                                             f.get("What it covers", ""), re.I):
            add("Certificate", "Free certificate")
        elif cred and total:
            add("Certificate", f"Free in {cred} of {total} courses")
        elif "certificate" in blob:
            add("Certificate", "Check each course")
    elif is_list_article(f):
        add("Organization", _org_short(f))
        _lvl = f.get("Level", "")
        add("Level", _lvl if len(_lvl) <= 44 else
            ", ".join(_lvl.split(", ")[:2]) + " and more")
        add("Open To", f.get("Who can apply", ""))
        add("Funding", "Varies by award")
        _futl = sorted([it for it in f.get("ListItems", [])
                        if _parse_date_text(it.get("deadline", ""))
                        and _parse_date_text(it.get("deadline", "")) >= today_dubai()],
                       key=lambda it: _parse_date_text(it.get("deadline", "")))
        _first = (_futl or [{}])[0]
        if _first.get("name") and _first.get("deadline"):
            _pd = _parse_date_text(_first["deadline"])
            _fd = re.search(r"(\d{1,2})\s+(\w+)\s+(\d{4})",
                            _pd.strftime("%d %B %Y").lstrip("0")) if _pd else None
            _short = re.sub(r"\s*\([^)]*\)", "", _first["name"].split(",")[0].replace(
                " Scholarship", "")).strip()
            if _fd:
                add("Benefits", f"{_short} closes {_fd.group(1)} "
                    f"{_fd.group(2)[:3]} {_fd.group(3)}")
        add("Status", "Applications open"
            if f.get("Status", "").lower().startswith("open")
            else re.split(r"\s*\(", f.get("Status", ""))[0])
    elif award:
        rows = _award_rows(f, country)
    else:
        rows = _table_specific_rows(f, country)
    if len(rows) < 5:
        _how = _short_value(f.get("How to apply", ""))
        if _how and rows and rows[-1][0] == "Open To":
            rows.insert(len(rows) - 1, ["How to Apply", _how])
        else:
            add("How to Apply", _how)
    if len(rows) < 5:
        add("Status", re.split(r"\s*\(", f.get("Status", ""))[0])
    rows = rows[:6]
    # Deadline always last (peach row); full date + time + timezone.
    if is_list_article(f):
        deadline = list_range_display(f)
    elif _deadline_date(f):
        # Candidate deadline only on the poster (UNESCO nomination
        # date is separate, in caption/dates slide): first sentence,
        # no "for candidates" tail, keep stated time/timezone.
        _first = re.split(r"\.\s+", f.get("Deadline", ""))[0]
        _first = re.sub(r"\s+for candidates$", "", _first.strip(), flags=re.I)
        # "28 Feb 2027 for Fall 2027 graduate applications" -> date only
        _first = re.sub(r"(\d{1,2}\s+\w+\s+20\d{2})\s+for\s+[^,(]*", r"\1", _first)
        deadline = fmt_date(re.split(r"\s*\(", _first)[0])
        example = re.match(r"varies[^.]*\.\s*Example:\s*([^,]{2,20}),\s*(\d{1,2} \w+ 20\d{2})",
                           f.get("Deadline", ""), re.I)
        if example:
            # one channel's date must never read as the global deadline
            deadline = f"Varies; {example.group(1)} {fmt_date(example.group(2))}"
        # v32: the real date must be on the row and fit one line.
        _dd = _deadline_date(f)
        _ds = _dd.strftime("%d %b %Y").lstrip("0")
        _full = fmt_date(f.get("Deadline", ""))
        _mixed = re.match(r"(?i)\s*(tied to|varies|depends|set by|each)\b", _full)
        if _mixed:
            who = re.search(r"([A-Z][\w&.-]{1,14})\s+closes\s+" + re.escape(_ds), _full)
            deadline = (f"Varies; {who.group(1)} closes {_ds}" if who
                        else f"Varies; first closes {_ds}")
        elif _ds not in deadline or len(deadline) > 46:
            _after = _full.split(_ds, 1)[1] if _ds in _full else ""
            _tail = re.split(r"[.(;]", _after)[0].strip(" ,")
            deadline = f"{_ds}, {_tail}" if _tail and len(_ds) + len(_tail) + 2 <= 40 else _ds
    elif deadline_display(f) == "SELF-PACED":
        deadline = "No deadline, open now"
    elif f.get("Deadline"):
        deadline = _short_value(fmt_date(f["Deadline"])) or "Check the dates"
    else:
        deadline = "Check the dates"
    rows.append(["Deadline", deadline])
    # Title: balanced 2-3 lines (long titles wrap to 3), renderer
    # auto-fits font size; never truncated mid-word.
    title_lines = _table_title_lines(f["Title"])
    if is_course_list(f):
        # Reference: cap tile + "Free Online / Course" (singular).
        tag = ["Free Online", "Course"]
        _t, _c = course_counts(f)
        redline = ("Free Certificate \u2022 Online" if _c
                   else "Free Course \u2022 Online")
        footer = ("APPLY NOW & GET CERTIFIED!" if _c
                  else "APPLY NOW & START LEARNING!")
    elif is_list_article(f):
        tag = ["Scholarships", list_month_year(f).title() or "Deadlines"]
        redline = f"{len(f['ListItems'])} deadlines \u2022 coverage varies"
        footer = "APPLY NOW & STUDY ABROAD!"
    elif award:
        tag = ["Youth" if "youth" in f["Title"].lower() else "Global", "Award"]
        _n = re.search(r"(\d+) \w+ member countries", f.get("Who can apply", ""))
        redline = "Award" + (f" \u2022 Open to {_n.group(1)} Countries" if _n else "")
        _top = _award_top(f)
        footer = f"APPLY NOW & WIN UP TO {_top}!" if _top else "APPLY NOW & WIN!"
    else:
        # Reference: flag + "Study in / <country>" left.
        tag = (["Study in", _country_display(country)] if country
               else [kind.title(), "Abroad"])
        _labels = [r[0] for r in rows]
        if _ff(blob):
            redline = f"{kind.title()} \u2022 Fully Funded"
        elif "Tuition" in _labels:
            redline = f"{kind.title()} \u2022 Tuition Covered"
        elif "Housing" in _labels and re.search(
                r"free (housing|accommodation|dorm)", blob):
            redline = f"{kind.title()} \u2022 Free Housing"
        elif country:
            redline = f"{kind.title()} \u2022 {country}"
        else:
            redline = kind.title()
        if re.search(r"government scholarship|government-funded", blob):
            redline = "Government Scholarship \u2022 " + (
                "Tuition-Free" if "Tuition" in _labels else "Funded")
        footer = (f"APPLY NOW & STUDY IN "
                  f"{_country_display(country).upper()}!"
                  if country else "APPLY NOW & STUDY ABROAD!")
    hook = pick_hook(f, country, "studies", URL)
    content = {"name": "table-post", "style": "table",
               "theme": theme_for(f), "keyword": keyword, "path": path,
               "slides": [{"type": "table", "tag": "Table poster",
                           "keyword": keyword, "path": path}],
               "table": {"tag": tag, "country": country,
                         "org_name": _org_short(f),
                         "org_sub": (("Provider" if is_single_course(f) else "Providers") if is_course_list(f)
                                     else "Deadlines" if is_list_article(f)
                                     else "Organisation"),
                         "redline": redline, "title_lines": title_lines,
                         "rows": rows, "footer": footer,
                         "stat": big_number_for(f, hook)}}
    if award:  # his table style: blue unless there is a reason not to
        content["table"]["palette"] = "table-royal-navy"
    issues = validate_content(content)
    if issues:
        print("table text QA issues:", "; ".join(issues))
    return content, keyword


# ------------------------------------------------------------------ /news
# Single "news style" poster (Khalid 26 Dec 2026): flag, blue title,
# black subtitle, one-line intro, Overview bullets + red Deadline,
# Benefits checks, How to Apply box, Opportunities Arena footer.
# Facts come from the same verified extractors as /table.
NEWS_BENEFIT_LABELS = ("Tuition", "Stipend", "Allowance", "Housing",
                       "Also Covers", "Funding", "Certificate", "Cost",
                       "Prize", "Finalists", "Duration", "Benefits")
_DOMAIN = re.compile(r"\b[\w-]+(?:\.[\w-]+)*\.(?:com|org|net|edu|gov|int|ai|"
                     r"io|uk|ca|hu|de|fr|jp|cn|kr|sg|ae|sa|eu|info)\b(?:/\S*)?",
                     re.I)

def _news_clean(text):
    t = re.sub(r"\s+", " ", html.unescape(str(text or ""))).strip()
    t = re.sub(r"\b(?:at|on|via|through)\s+(?:the\s+)?" + _DOMAIN.pattern, "",
               t, flags=re.I)
    t = _DOMAIN.sub("", t)
    return re.sub(r"\s+([,.;])", r"\1", re.sub(r"\s{2,}", " ", t)).strip(" ,;")

_NEWS_BADEND = {"a", "an", "the", "of", "for", "to", "and", "or", "with", "from",
                "is", "are", "free", "by", "at", "in", "on", "as", "who", "that",
                "pay", "help", "get", "give", "cover", "offer", "fund", "support",
                "let", "take", "make", "study", "students", "want", "need", "can", "will"}

def _news_shorten(sent, max_len):
    """Shorten one sentence at a clause boundary; never a cut phrase."""
    sent = sent.strip().rstrip(".!?")
    sent = re.sub(r",\s+also (?:called|known as) [^,]+,", "", sent)
    sent = re.sub(r"\s*\([^)]{0,60}\)", "", sent) if len(sent) > max_len else sent
    ok = lambda t: (len(t) <= max_len - 1 and len(t.split()) >= 6 and
                    t.split()[-1].lower().strip(",;") not in _NEWS_BADEND and
                    t.count("(") == t.count(")"))
    if ok(sent) or (len(sent) <= max_len - 1 and len(sent.split()) >= 4):
        return sent + "."
    for pat in (r"\s(?:who|which|that|for anyone|for people|so|because|while|"
                r"where|after|before)\s", r"\s(?:with|for|at)\s", r",\s"):
        best = ""  # clause words first; a comma may sit inside a list
        for m in re.finditer(pat, sent):
            cand = sent[:m.start()].strip(" ,;")
            if pat == r",\s" and re.match(r",\s+[A-Z][\w’' ]*(?:,|\s+and\s)", sent[m.start():]):
                continue  # never stop in the middle of a list
            if ok(cand) and len(cand) > len(best):
                best = cand
        if best:
            return best + "."
    return ""

def _news_sentence(text, max_len):
    """First complete sentence, shortened at a clause boundary if long."""
    t = _news_clean(re.sub(r"^\s*last checked:?\s*\d{1,2}\s+\w+\s+\d{4}\s*",
                           "", str(text or ""), flags=re.I))
    if not t:
        return ""
    first = re.split(r"(?<=[a-z0-9)][.!?])\s+(?=[A-Z])", t)[0].strip()
    out = _news_shorten(first, max_len)
    return out if out and not validate_line(out, max_len) else ""

def _news_levels(f):
    low = f.get("Level", "").lower()
    out = []
    if "bachelor" in low or "undergrad" in low:
        out.append("BACHELOR'S")
    if "master" in low:
        out.append("MASTER'S")
    if "phd" in low or "doctor" in low:
        out.append("PHD")
    if len(out) > 1:
        return ", ".join(out[:-1]) + " & " + out[-1]
    return out[0] if out else ""

def _news_subtitle(f, rows, blob, kind):
    labels = {r[0] for r in rows}
    if is_course_list(f):
        if is_single_course(f):
            cert = any(r[0] == "Certificate" and "free" in r[1].lower()
                       for r in rows)
            return "FREE ONLINE COURSE" + (" + CERTIFICATE" if cert else "")
        total, cred = course_counts(f)
        if total and cred:
            return f"{total} COURSES. {cred} FREE CERTIFICATES"
        return f"{total} FREE COURSES" if total else "FREE ONLINE COURSES"
    if is_list_article(f):
        return f"{len(f['ListItems'])} PROGRAMS, DEADLINES INSIDE"
    if _is_award(f):
        top = _award_top(f)
        return f"WIN UP TO {top.upper()}" if top else "INTERNATIONAL AWARD"
    lv = _news_levels(f)
    undergrad = re.search(r"undergrad", f.get("Level", "") + " " +
                          f.get("Who can apply", ""), re.I)
    if re.search(r"fellowship|internship|volunteer|exchange|research|conference|summit",
                 kind) and "summer research" not in kind:
        noun = kind.upper()
        if "summer" in f["Title"].lower() and "SUMMER" not in noun:
            noun = "SUMMER " + noun
        lead = ("FULLY FUNDED " if _ff(blob) else
                "PAID " if "Stipend" in labels else "")
        out = lead + noun
        if undergrad and len(out) <= 24:
            out += " FOR UNDERGRADS"
        return out
    if "summer research" in kind:
        lead = "PAID SUMMER RESEARCH" if "Stipend" in labels else "SUMMER RESEARCH"
        return lead + (" FOR UNDERGRADS" if lv == "BACHELOR'S" else "")
    what = lv or kind.upper()
    if _ff(blob):
        return f"FULLY FUNDED {what}"
    if "Tuition" in labels and ({"Stipend", "Allowance"} & labels):
        return f"FUNDED {what}"
    if "Tuition" in labels:
        return f"TUITION COVERED: {what}"
    if "Stipend" in labels:
        return f"PAID {what}"
    tail = f.get("TitleTail", "")
    if tail and len(tail) <= 34 and not re.search(
            r"guide|article|checked|\bvs\b|explained", tail, re.I):
        return tail.upper()
    return what

def _news_benefit_text(label, value):
    v = value.strip().rstrip(".")
    if label in ("Benefits", "Funding", "Certificate") or \
            label.split()[0].lower() in v.lower():
        return v[:1].upper() + v[1:]
    return f"{label}: {v}"

def _news_intake(f):
    if deadline_display(f) == "SELF-PACED" or is_course_list(f):
        return "Start any day" if is_single_course(f) else "Start anytime"
    for label, value in f.get("Dates", []):
        if re.search(r"\b(start|starts|intake|begin|arrival|programme dates|"
                     r"program dates|enrol)", label, re.I):
            v = _short_value(_news_clean(value), 34)
            if v:
                if re.search(r"arriv", label, re.I) and v.lower().startswith("by "):
                    return "Arrive " + v[0].lower() + v[1:]
                return v
    if _is_award(f):
        for label, value in f.get("Dates", []):
            if re.search(r"winner|result|announce", label, re.I):
                v = _short_value(_news_clean(value), 26)
                if v:
                    try:
                        from datetime import datetime
                        if datetime.strptime(re.search(r"\d{1,2} \w+ \d{4}", v).group(0),
                                             "%d %B %Y").date() < today_dubai():
                            continue  # last year's results, not this round
                    except Exception:
                        pass
                    return "Results " + (v[0].lower() + v[1:] if v.startswith("By ") else v)
    return ""

def build_news_content(f):
    country, keyword = country_of(f), keyword_for(f)
    kind = type_of(f)
    award = _is_award(f)
    tcontent, _kw = build_table_content(f)
    trows = tcontent["table"]["rows"]
    rows, deadline = trows[:-1], trows[-1][1]
    get = lambda *ls: next((v for l, v in rows if l in ls), "")
    blob = " ".join([f["Title"], f.get("Intro", ""), f.get("What it covers", "")]
                    + f.get("Benefits", [])).lower()
    # Overview: 4-5 short label/value rows, only stated facts.
    overview = []
    def ov(label, value, n=40):
        value = _short_value(_news_clean(value), n)
        if value:
            overview.append([label, value])
    cdisp = _country_display(country) if country else ""
    cdisp = re.sub(r"^the\s+", "", cdisp, flags=re.I)
    if is_course_list(f):
        ov("Host Country", f"{cdisp} (online)" if cdisp else "Online, worldwide")
    elif cdisp:
        ov("Host Country", cdisp)
    host = re.sub(r"\s+", " ", f.get("Host", "") or "").strip()
    org = re.split(r",\s+|\s+(?:with|managed by|run by|an initiative|in partnership)\b",
                   host)[0].strip(" .") if host else ""
    if is_course_list(f) and not is_single_course(f) or not org or len(org) > 46:
        org = _org_short(f)
    if not host and (not org or re.sub(r"^the\s+", "", org.lower()) in f["Title"].lower()):
        m = next((m for p_ in f.get("IntroParas", []) if p_.strip()[-1:] in ".!?)"
                  for m in [re.search(r"\bfrom (?:the )?([A-Z][\w’'-]*(?:\s+(?:of|and|for)\s+"
                                      r"[A-Z][\w’'-]*|\s+[A-Z][\w’'-]*)*)", p_)] if m), None)
        org = m.group(1) if m and len(m.group(1)) <= 46 else ""
        if re.fullmatch(r"(?i)(fall|spring|summer|autumn|winter|january|february|march|"
                        r"april|may|june|july|august|september|october|november|"
                        r"december)(\s+\d{4})?", org or ""):
            org = _org_short(f) or ""
    if not cdisp and host and not is_course_list(f):
        where = re.search(r"\bin ((?:the )?[A-Z][\w.]*(?:[ ,]+(?:and |the )?[A-Z][\w.]*)*)\s*$",
                          host)
        if where:
            ov("Locations", re.sub(r"\bthe ", "", where.group(1)))
    org_label = ("Providers" if is_course_list(f) and not is_single_course(f)
                 else "Provider" if is_course_list(f)
                 else "Organiser" if award or re.search(
                     r"competition|challenge|conference|summit", kind)
                 else "University" if re.search(r"universit|college|institute of tech",
                                                org, re.I)
                 else "Host")
    ov(org_label, org, 46)
    if award:
        ov("Study Level", "Not a study program. An award")
    else:
        _lv = _short_value(_news_clean(get("Level") or f.get("Level", "")), 40)
        if not _lv:
            _low = f.get("Level", "").lower()
            _lv = ", ".join(x for k, x in (("undergrad", "Undergraduate"),
                                           ("bachelor", "Bachelor’s"),
                                           ("master", "Master’s"),
                                           ("phd", "PhD"), ("doctor", "PhD"))
                            if k in _low)
            _lv = ", ".join(dict.fromkeys(_lv.split(", "))) if _lv else ""
        ov("Study Level", _lv)
    _el = get("Open To") or (("Age " + get("Age")) if get("Age") else "") \
        or f.get("Who can apply", "")
    if award and get("Age") and get("Open To") and len(get("Open To")) <= 26:
        _el = f"Age {get('Age')}, {get('Open To')}"
    ov("Eligibility", _el)
    ov("Intake", _news_intake(f))
    # Benefits: verified table money/cover rows first, then the
    # article's own benefit labels; "not covered" kept honest.
    benefits = []
    def ben(text):
        text = text.strip()
        key = re.sub(r"[^a-z]", "", text.lower())[:14]
        _amt = re.findall(r"[€$£¥]\s?\d[\d,]*|\b[A-Z]{3}\s?\d[\d,]{2,}", text)
        _have = " ".join(benefits)
        if _amt and any(re.sub(r"\D", "", a) in re.sub(r"[^\d ]", "", _have).split()
                        for a in _amt):
            return  # same amount already shown
        if text and len(text) <= 46 and not validate_line(text, 46) and \
                key not in [re.sub(r"[^a-z]", "", b.lower())[:14] for b in benefits] \
                and not re.search(r"\bguides?\b|\barticles?\b", text, re.I):
            benefits.append(text)
    for label, value in rows:
        if label in NEWS_BENEFIT_LABELS and not value.lower().startswith("check"):
            ben(_news_benefit_text(label, value))
    _raw_labels = {str(x).partition(":")[0].strip().lower(): str(x).partition(":")[0].strip()
                   for x in f.get("Benefits", [])}
    not_cov = ""
    for label, rest in _benefit_items(f):
        if label.startswith("not covered"):
            first = re.split(r"(?<=[.!?])\s+", _news_clean(rest))[0].rstrip(".")
            first = re.split(r"\s+(?:are|is) not (?:listed|included|covered)\b",
                             first)[0]
            first = re.split(r",\s+so\b|;", first)[0].strip()
            if first and len(first) <= 32 and not not_cov and not re.search(
                    r"\bguides?\b|\barticles?\b", first, re.I):
                not_cov = first
            continue
        if len(benefits) >= 4:
            continue
        if label and len(label) <= 30 and not re.search(
                r"tuition|stipend|housing|allowance|past|example|note|tip|"
                r"important|warning|count|real\b", label) and not any(
                label.split()[0] in b.lower() for b in benefits):
            first = re.split(r"(?<=[.!?])\s+", _news_clean(rest))[0].rstrip(".")
            clauses = [c.strip() for c in re.split(r",(?!\d)|;|\s+—\s+", first)]
            while clauses and re.fullmatch(
                    r"(?i)(so|also|and|but|first|next|then|finally|in addition|"
                    r"to begin with|for example|for instance|however|in short)\b.*",
                    clauses[0]) and len(clauses[0].split()) <= 3:
                clauses.pop(0)
            v = clauses[0] if clauses else ""
            v = re.sub(r"(?i)^(so|also|and|but)\s+", "", v)
            lab = _raw_labels.get(label, label)
            lab = lab[:1].upper() + lab[1:]
            room = 44 - len(lab) - 2
            if v and len(v) <= room and len(v.split()) >= 2 and re.search(
                    r"\d|[€$£¥]", v) and not validate_line(v, room):
                ben(f"{lab}: {v}")
            elif len(label.split()) >= 2 or label in ("symposium", "mentoring",
                                                        "networking", "visa help"):
                ben(lab)
    # Course lists: per-course time/credential lines, as listed.
    if is_course_list(f) and not is_single_course(f):
        for c in f.get("CourseList", []):
            if len(benefits) >= 5:
                break
            prov = re.split(r"\s+(?:SkillsBuild|Academy)\b|,", c.get("provider", ""))[0].strip()
            t = re.sub(r"\s+per part$", "", c.get("time", "").strip())
            cred = c.get("credential", "").lower()
            if prov and t and len(t) <= 22:
                extra = (", free badge" if "badge" in cred and cred.startswith("yes")
                         else ", free certificate" if "certificate" in cred
                         and cred.startswith("yes") else "")
                line = f"{prov}: {t}{extra}"
                ben(line if len(line) <= 46 else f"{prov}: {t}")
    if not_cov and len(benefits) < 5:
        nc = not_cov[:1].upper() + not_cov[1:]
        ben(nc if re.search(r"not (covered|included)", nc, re.I)
            else f"Not covered: {not_cov[:1].lower() + not_cov[1:]}")
    benefits = benefits[:5]
    # v32 fill: every post gets a full poster from its own facts.
    # Overview needs 4 rows; Benefits needs 3. When the post lists fewer
    # real benefits (lists, guides, app challenges), the section becomes
    # "Key Points" so nothing is called a benefit when it is not.
    _hosts0 = _host_list(f)
    if len(_hosts0) >= 3 and not is_course_list(f):
        # several universities in several countries: one "Host Country"
        # or one "Host" would be wrong (Nursing list read "Australia")
        overview[:] = [r for r in overview if r[0] not in ("Host Country", "Host", "University")]
        overview.insert(0, ["Universities", _short_value(f"{_hosts0[0]}, {_hosts0[1]} and more", 40)])
        country = ""  # no single country emblem/flag
    _labels = {a for a, _b in overview}
    def ov_add(label, value, n=40):
        if len(overview) < 4 and label not in _labels:
            v = _short_value(_news_clean(value or ""), n)
            if v and not validate_line(v, n):
                overview.append([label, v]); _labels.add(label)
    _first = lambda t: re.split(r"(?<=[.!?])\s+|;|\s+—\s+", t or "")[0].strip().rstrip(".")
    if len(overview) < 4 and is_list_article(f):
        _fds = sorted(d for d in list_item_dates(f) if d >= today_dubai())
        if _fds:
            ov_add("Next Deadline", _fds[0].strftime("%d %b %Y").lstrip("0"))
            ov_add("Last Deadline", _fds[-1].strftime("%d %b %Y").lstrip("0"))
        ov_add("Coverage", "Varies by award")
        ov_add("Eligibility", _first(f.get("Who can apply", "")), 46)
    if len(overview) < 4:
        if "Eligibility" not in _labels:
            ov_add("Eligibility", _first(f.get("Who can apply", "")))
        for b in f.get("Eligibility", [])[:3]:
            lab, sep, rest = b.partition(":")
            if sep and len(lab) <= 18:
                ov_add(lab.strip().title() if lab.islower() else lab.strip(),
                       _first(rest))
            else:
                ov_add("Eligibility", _first(b))
        _how_mode = re.match(r"\s*(direct|nomination|online|open call|rolling|through [^,.;]+|inside [^,.;]+)",
                             f.get("How to apply", ""), re.I)
        if _how_mode:
            ov_add("Application", _how_mode.group(1).strip().capitalize())
        _tcn = re.fullmatch(r"\s*(\d{1,3})\s+(awards|scholarships|programs|programmes|grants)\s*",
                            html.unescape(f.get("TitleTail", "")), re.I)
        if _tcn:
            ov_add("Awards", f"{_tcn.group(1)} {_tcn.group(2).lower()}")
        _stv = re.split(r",|;|\.", f.get("Status", ""))[0].strip()
        if not re.match(r"(?i)open for \w", _stv) or not re.search(r",", f.get("Status", "")):
            ov_add("Status", _stv)  # never a cut list ("Open for Southampton")
        for lab, val in f.get("Dates", []):
            if re.search(r"(?i)duration|length|validity|program dates|stay", lab):
                ov_add("Duration", val)
    bn_title = "Benefits"
    if len(benefits) < 3:
        real = len(benefits)
        wc = _first(f.get("What it covers", ""))
        wc = re.sub(r"\s*\((?:reported|[^)]{0,30})\)", "", wc)
        if wc and not re.search(r"(?i)\bno funding\b|not funding", wc):
            ben(wc[:1].upper() + wc[1:])
        _fut = sorted([it for it in f.get("ListItems", [])
                       if _parse_date_text(it.get("deadline", ""))
                       and _parse_date_text(it.get("deadline", "")) >= today_dubai()],
                      key=lambda it: _parse_date_text(it.get("deadline", "")))
        for it in _fut:
            if len(benefits) >= 4:
                break
            nm = re.sub(r"\s*\([^)]*\)", "", _list_display_name(it.get("name", ""))).strip()
            dl = fmt_date(re.split(r",|\(", it.get("deadline", ""))[0]).strip()
            if nm and dl and re.search(r"\d", dl):
                ben(f"{nm}: closes {dl}" if len(nm) + len(dl) <= 36 else nm)
        for lab, val in f.get("Dates", []):
            if len(benefits) >= 4:
                break
            v = _first(re.sub(r"\s*\((?:reported|time zone[^)]*)\)", "", val))
            line = f"{lab}: {fmt_date(v)}"
            if len(line) <= 46 and not re.search(r"(?i)closed|past|previous|not stated|not yet|20(?:1\d|2[0-5])", line):
                ben(line)
        _tc = re.fullmatch(r"\s*(\d{1,3})\s+(awards|scholarships|programs|programmes|internships|grants)\s*",
                           html.unescape(f.get("TitleTail", "")), re.I)
        if _tc and len(benefits) < 4:
            ben(f"{_tc.group(1)} {_tc.group(2).lower()} in one place")
        _who = re.split(r"\s+(?:with|who|from|that)\s+|[.;,]", f.get("Who can apply", ""))[0].strip()
        if _who and 3 <= len(_who.split()) and len(_who) <= 40 and len(benefits) < 4:
            ben(f"Open to {_who[:1].lower() + _who[1:]}")
        _hosts = _host_list(f)
        if len(_hosts) >= 3 and len(benefits) < 3 and "Universities" not in {r[0] for r in overview}:
            ben(f"{len(_hosts)} universities: {_hosts[0]}, {_hosts[1]} and more")
        for b in f.get("Eligibility", []):
            if len(benefits) >= 4:
                break
            lab, sep, rest = b.partition(":")
            if sep and 2 <= len(lab.split()) <= 5:
                ben(lab.strip() + " needed" if not re.search(r"(?i)need|must|only|open", lab)
                    else lab.strip())
        if len(benefits) > real:
            bn_title = "Key Points"
    # How to apply: one short instruction, no URL, then caption note.
    how_src = re.sub(r"^\s*(?:direct|nomination|online|open call|rolling)\s*[:.,]\s*",
                     "", f.get("How to apply", "") or "", flags=re.I)
    how_src = re.sub(r"^\s*[A-Z][\w ]{2,20}:\s*", "", how_src)
    if re.match(r"(?i)(through|via|on|online|at)\b", how_src):
        how_src = "Apply " + how_src
    how = _news_sentence(how_src, 92)
    if not how or len(how.split()) < 4 or re.match(r"(?i)one\b", how):
        steps = []
        for st in f.get("How", [])[:3]:
            head = re.split(r"(?<=[.!?])\s+|:\s+", _news_clean(st))[0].strip().rstrip(".:")
            if head and len(head.split()) <= 8:
                cand = " ".join(steps + [head + "."])
                if len(cand) <= 92:
                    steps.append(head + ".")
        if steps:
            how = " ".join(steps)
    how = how[:1].upper() + how[1:] if how else ""
    how = (how + " " if how else "Apply on the official site. ") + \
        "The link is in our caption."
    intro = ""
    for para in f.get("IntroParas", []) + [f.get("Intro", "")]:
        para = re.sub(r"^\s*last checked:?\s*\d{1,2}\s+\w+\s+\d{4}\s*", "",
                      para, flags=re.I).strip()
        if not para or para[-1] not in ".!?)":
            continue  # cut excerpt, never a half sentence
        if re.search(r"how to apply|required documents|eligibility,", para, re.I):
            continue  # SEO summary line, not an intro
        para = " ".join(x for x in re.split(r"(?<=[.!?])\s+", para)
                        if not re.search(r"(?i)\b(?:guide|article)s?\b", x))
        if not para:
            continue
        intro = _news_sentence(para, 150)
        if intro:
            break
    path = re.sub(r"^https?://[^/]+", "", URL or "").rstrip("/") or "/"
    content = {"name": "news-post", "style": "news", "keyword": keyword,
               "path": path, "theme": theme_for(f),
               "slides": [{"type": "news", "keyword": keyword, "path": path}],
               "news": {"country": country, "title": f["Title"],
                        "subtitle": _news_subtitle(f, rows, blob, kind),
                        "intro": intro, "overview": overview,
                        "deadline": deadline, "benefits": benefits,
                        "how": how, "handle": "@opportunities.arena",
                        "bn_title": bn_title,
                        "kind": "award" if award else kind}}
    # Rashid's rule: never the word "Free" on social posters (TikTok
    # removed posts with it). Same filter as /photo.
    _n = content["news"]
    for k in ("title", "subtitle", "intro", "how", "deadline"):
        _n[k] = _no_free(_n[k]) if _n.get(k) else _n.get(k)
    _n["overview"] = [[a, _no_free(b)] for a, b in _n["overview"]]
    def _dedup_label(b):
        lab, sep, val = b.partition(": ")
        if sep and val.lower().startswith(lab.lower()):
            return val
        return b
    _n["benefits"] = [_dedup_label(_no_free(b)) for b in _n["benefits"]]
    _n["benefits"] = list(dict.fromkeys(b[:1].upper() + b[1:] for b in _n["benefits"] if b))
    _n["title"] = _n["title"][:1].upper() + _n["title"][1:]
    issues = validate_content(content)
    if issues:
        print("news text QA issues:", "; ".join(issues))
    return content, keyword

def _news_texts(n):
    out = [("title", n.get("title", "")), ("subtitle", n.get("subtitle", "")),
           ("intro", n.get("intro", "")), ("deadline", n.get("deadline", "")),
           ("how", n.get("how", ""))]
    out += [("overview", f"{a}: {b}") for a, b in n.get("overview", [])]
    out += [("benefit", b) for b in n.get("benefits", [])]
    return out

def validate_news(content):
    n = content.get("news") or {}
    issues = []
    if len(content.get("slides", [])) != 1:
        issues.append("news: must be exactly 1 poster")
    if not 4 <= len(n.get("overview", [])) <= 5:
        issues.append(f"news: {len(n.get('overview', []))} overview rows (need 4-5)")
    if not 3 <= len(n.get("benefits", [])) <= 5:
        issues.append(f"news: {len(n.get('benefits', []))} benefits (need 3-5)")
    for need in ("title", "subtitle", "intro", "deadline", "how"):
        if not n.get(need):
            issues.append(f"news: {need} missing")
    if content.get("keyword", "").lower() in GENERIC_KW:
        issues.append(f"generic keyword: {content.get('keyword')!r}")
    if n.get("handle") != "@opportunities.arena":
        issues.append("news: wrong handle")
    if len(n.get("subtitle", "")) > 40:
        issues.append(f"news: subtitle too long: {n.get('subtitle')!r}")
    for where, txt in _news_texts(n):
        if not txt:
            continue
        if re.search(r"\barticles?\b|\bguides?\b", txt, re.I):
            issues.append(f"news {where}: guide/article word: {txt!r}")
        if _DOMAIN.search(txt) or re.search(r"https?://|www\.", txt, re.I):
            issues.append(f"news {where}: link on poster: {txt!r}")
        if FILLER.search(txt):
            issues.append(f"news {where}: filler: {txt!r}")
        if where != "title" and validate_line(txt, 160 if where == "intro" else 130):
            issues.append(f"news {where}: {validate_line(txt, 160)}: {txt!r}")
        if "fully funded" in txt.lower() and "fully funded" not in \
                (content.get("_blob") or "fully funded"):
            pass
    return issues

def qa_checklist_news(content, f=None):
    """QA gate for /news: FAIL blocks the preview (see main)."""
    n = content["news"]
    checks = []
    def add(name, ok, detail=""):
        checks.append((name, bool(ok), detail))
    issues = validate_news(content)
    if f:
        for line in caption(f, content["keyword"]).splitlines():
            if line.strip() and validate_line(line, 420):
                issues.append(f"caption: {validate_line(line, 420)}: {line!r}")
            if re.search(r"\barticles?\b|comment this|i.ll dm|full guide",
                         line, re.I):
                issues.append(f"caption: article/guide/unprofessional: {line!r}")
    add("news: text clean (no link/guide/article/filler/cut lines)",
        not issues, "; ".join(issues))
    if f:
        money = r"(?:[€$£¥]|\b(?:CNY|RMB|HUF|JPY|KRW|USD|EUR|GBP|AED|QAR|SAR|CHF|SEK|S\$))\s?\d[\d,]*"
        norm = lambda x: re.sub(r"\s", "", x).rstrip(",")
        source = " ".join([f.get("Title", ""), f.get("TitleTail", ""),
                           f.get("Intro", ""), f.get("What it covers", "")]
                          + f.get("Benefits", []) + f.get("Eligibility", [])
                          + [f"{a} {b}" for a, b in f.get("Dates", [])]
                          + [str(it) for it in f.get("ListItems", [])]
                          + f.get("IntroParas", []))
        stated = {norm(x) for x in re.findall(money, source)}
        wrong = [norm(x) for _w, t in _news_texts(n) for x in re.findall(money, t)
                 if norm(x) not in stated]
        add("news: every amount matches the post", not wrong, ", ".join(wrong))
        blob = " ".join([f["Title"], f.get("Intro", ""), f.get("What it covers", "")]
                        + f.get("Benefits", [])).lower()
        ff = [t for _w, t in _news_texts(n) if _ff(t)]
        add("news: 'fully funded' only when the post says so",
            not ff or _ff(blob), str(ff))
        add("news: visual QA (fonts, overflow, overlap, layout)",
            f.get("_rendered") and not f.get("_visual_qa"),
            str(f.get("_visual_qa")))
    add("news: keyword specific + uppercase",
        content["keyword"] == content["keyword"].upper()
        and content["keyword"].lower() not in GENERIC_KW, content["keyword"])
    return checks

def news_text_dump(content):
    n = content["news"]
    lines = ["--- news poster ---", "TITLE: " + n["title"],
             "SUBTITLE: " + n["subtitle"], "INTRO: " + n["intro"]]
    lines += [f"OVERVIEW {a}: {b}" for a, b in n["overview"]]
    lines += ["DEADLINE: " + n["deadline"]]
    lines += ["BENEFIT: " + b for b in n["benefits"]]
    lines += ["HOW: " + n["how"], "HANDLE: " + n["handle"],
              f"KEYWORD (caption): {content['keyword']}"]
    return "\n".join(lines)

def render_news(f, outdir="out"):
    f["_style"] = "news"
    content, keyword = build_news_content(f)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "content.json"), "w") as fh:
        json.dump(content, fh, ensure_ascii=False, indent=1)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    from render_news import render_news_poster
    f["_news_content"] = content
    files = render_news_poster(f, content, outdir)
    f["_rendered"] = True
    checks = qa_checklist_news(content, f)
    report = "\n".join(f"{'PASS' if ok else 'FAIL'} {n}" + (f" :: {d}" if d and not ok else "")
                       for n, ok, d in checks)
    print(report)
    with open(os.path.join(outdir, "slide-text.txt"), "w") as fh:
        fh.write(news_text_dump(content) + "\n\n" + report + "\n")
    return files, content, keyword


# ------------------------------------------------------------------ /photo
# Photo hook poster (Khalid 26 Dec 2026, 5 reference posters). His photo
# comes from Telegram via the Worker; the 3-line news hook is written
# from verified facts: famous name or country first, benefit in the
# middle, true objection-killer last; one yellow box per line in a new
# position pattern each time; never the word "Free".
FAMOUS = ["University of Oxford", "Oxford", "Cambridge", "Harvard", "MIT", "Stanford",
          "Yale", "Princeton", "Columbia", "NYU", "ETH Zurich", "University of Tokyo",
          "Kyoto University", "Google", "Microsoft", "Amazon", "Meta", "IBM", "Apple",
          "UNESCO", "UNICEF", "UNDP", "United Nations", "UN", "World Bank", "WHO", "NASA",
          "CERN", "Erasmus Mundus", "Fulbright", "Chevening", "DAAD", "Commonwealth",
          "Amgen", "Imperial College", "LSE", "KAUST", "MBZUAI", "NUS", "NTU", "Aalto",
          "Gates Cambridge", "Rhodes", "OpenAI", "Anthropic", "Cisco", "Coursera"]
PATTERNS = ["SME", "SEM", "MSE", "MES", "ESM", "EMS", "SES", "ESE", "SEE", "EES",
            "SSE", "EEM", "MEE"]
_FREE = re.compile(r"\bfree\b", re.I)

CITIES = ["Dubai", "Abu Dhabi", "London", "Paris", "Tokyo", "Kyoto", "Seoul", "Singapore",
          "Hong Kong", "New York", "Berlin", "Toronto", "Sydney", "Istanbul", "Doha", "Riyadh"]

def _photo_lead(f, country):
    first = re.split(r"\s+", f.get("Title", "").strip())
    for c in CITIES:
        if f.get("Title", "").startswith(c + " "):
            return c, "city"
    blob = f.get("Title", "") + " " + (f.get("Host") or "")
    for name in FAMOUS:
        if re.search(r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", blob):
            return name, "famous"
    c = re.sub(r"^the\s+", "", _country_display(country) if country else "", flags=re.I)
    if c:
        return c, "country"
    host = re.split(r",\s+|\s+(?:with|managed by|run by)\b", f.get("Host") or "")[0].strip(" .")
    if not host:
        m = next((m for p_ in f.get("IntroParas", []) if p_.strip()[-1:] in ".!?)"
                  for m in [re.search(r"\bfrom (?:the )?([A-Z][\w’'-]*(?:\s+(?:of|and|for)\s+"
                                      r"[A-Z][\w’'-]*|\s+[A-Z][\w’'-]*)*)", p_)] if m), None)
        host = m.group(1).split(" and ")[0] if m else ""
    return (host, "org") if host and len(host) <= 22 else ("", "")

def _money_phrase(value):
    """'$743/week' -> '$743 a Week'; keeps 'Up to'; None if no amount."""
    v = html.unescape(value)
    m = re.search(r"((?:up to\s+)?(?:[€$£¥]|\b(?:CNY|RMB|HUF|JPY|KRW|USD|EUR|GBP|AED|QAR|"
                  r"SAR|CHF|SEK|S\$)\s?)\d[\d,]*(?:\.\d+)?)\s*(?:/|\s(?:a|per)\s)?\s*"
                  r"(week|month|year|day)?", v, re.I)
    if not m:
        return None
    amt = re.sub(r"(?i)^up to", "Up to", m.group(1).strip())
    per = m.group(2)
    return f"{amt} a {per.capitalize()}" if per else amt

def _photo_parts(f):
    country = country_of(f)
    lead, lead_kind = _photo_lead(f, country)
    tcontent, _kw = build_table_content(f)
    rows = tcontent["table"]["rows"][:-1]
    get = lambda *ls: next((v for l, v in rows if l in ls), "")
    blob = " ".join([f["Title"], f.get("What it covers", "")] + f.get("Benefits", [])).lower()
    not_cov = " ".join(re.split(r"(?<=[.!?])\s", b.partition(":")[2].strip())[0]
                       for b in f.get("Benefits", []) if b.lower().startswith("not cov")).lower()
    kind = type_of(f)
    stipend = _money_phrase(get("Stipend") or get("Allowance")) if (get("Stipend") or get("Allowance")) else None
    prize = _award_top(f) if _is_award(f) else ""
    tl = (f["Title"] + " " + f.get("TitleTail", "")).lower()
    lv = _news_levels(f)
    multi = bool(lv) and ("," in lv or "&" in lv)
    SUBJ = ["Machine Learning", "Data Science", "Prompt Engineering", "Cybersecurity",
            "Python", "AI", "Marketing", "Excel", "Coding", "Cloud", "English", "Business"]
    subj = next((x for x in SUBJ if re.search(r"\b" + re.escape(x) + r"\b", f["Title"])), "")
    cert_free = any(r[0] == "Certificate" and "free" in r[1].lower() for r in rows)
    extras, purpose = [], ""
    if is_course_list(f):
        if is_single_course(f):
            verb, benefit = "Offers", f"a No-Cost {subj + ' ' if subj else ''}Course"
            if cert_free:
                extras = ["With Certificate"]
        else:
            total, _cred = course_counts(f)
            provs = [x.strip() for x in re.split(r",|\band\b", _org_short(f)) if x.strip()
                     and "more" not in x.lower()][:2]
            if len(provs) == 2:
                lead, lead_kind = f"{provs[0]} & {provs[1]}", "famous"
            verb = "Offer" if " & " in lead else "Offers"
            benefit = f"{total or ''} No-Cost {subj + ' ' if subj else ''}Courses".strip()
    else:
        if "summer research" in kind or ("summer" in tl and re.search(r"research|fellow|scholar", tl)):
            noun = "Summer Research"
        elif "internship" in kind:
            noun = "Paid Internships" if stipend else "Internships"
        elif "fellowship" in kind:
            noun = "a Fellowship"
        elif lv and not multi:
            noun = {"BACHELOR'S": "a Bachelor's", "MASTER'S": "a Master's", "PHD": "a PhD"}[lv]
        elif _is_award(f):
            noun = "Young Leaders" if re.search(r"youth|young", tl) else ""
        else:
            noun = ""
        if stipend:
            verb, benefit, purpose = "Pays", stipend, noun
        elif prize:
            verb, benefit, purpose = "Awards", (prize if prize.lower().startswith("up to")
                                                else f"Up to {prize}"), noun
        elif get("Tuition"):
            verb, benefit, purpose = "Will Pay Your", "Tuition", noun
        else:
            verb, benefit = "Funds", noun or kind.title()
        if get("Tuition") and benefit != "Tuition":
            extras.append("Tuition")
        if (get("Housing") or re.search(r"\bhousing\b|\bdorm", blob)) and "housing" not in not_cov:
            extras.append("Housing")
        if re.search(r"\b(?:return |round-trip )?(?:flights?|airfare|air tickets?)\b(?! (?:is|are) not)",
                     blob) and not re.search(r"flight|airfare|travel", not_cov):
            extras.append("Flights")
    # who + killer
    who_low = (f.get("Level", "") + " " + f.get("Who can apply", "")).lower()
    rng = ("Bachelor's to PhD" if multi and "BACHELOR" in lv and "PHD" in lv else
           lv.replace("MASTER'S", "Master's").replace("PHD", "PhD").replace("BACHELOR'S", "Bachelor's")
           if multi else "")
    who = ("Undergrads" if "undergrad" in who_low else rng if multi else
           {"BACHELOR'S": "Bachelor's", "MASTER'S": "Master's", "PHD": "PhD"}.get(lv, "") if lv else
           "Beginners" if "beginner" in who_low else "Ages " + get("Age").replace(" to ", "-")
           if get("Age") else "")
    killers = []
    dl = _deadline_date(f)
    days = days_left(f)
    if dl and days is not None and 0 <= days <= 150 and not re.search(
            r"varies|example|rolling|channel", _caption_deadline(f), re.I):
        killers.append(f"Apply by {dl.day} {dl.strftime('%b' if len(dl.strftime('%B')) > 5 else '%B')}")
    el = " ".join([get("Open To"), f.get("Who can apply", ""), f.get("Eligibility", "")
                   if isinstance(f.get("Eligibility"), str) else ""]).lower()
    if re.search(r"all nationalit|any (country|nationality)|worldwide|anyone|international students|"
                 r"open to everyone|no country|non-[a-z]+ citizens|foreign", el):
        killers.append("Open Worldwide" if "worldwide" in el or "anyone" in el else "Open to Foreigners")
    if re.search(r"no application fee|without application fee|no fee", blob):
        killers.append("No Application Fee")
    if is_course_list(f):
        killers.append("Start Anytime")
    if not killers and re.search(r"varies|channel", _caption_deadline(f), re.I):
        killers.append("Deadlines Vary")
    lead = _no_free(lead) or lead
    return {"lead": lead, "lead_kind": lead_kind, "verb": verb, "benefit": benefit,
            "purpose": purpose, "extras": extras, "who": who, "killers": killers,
            "stipend": bool(stipend), "country": country}

def _photo_extra(f, p):
    """Facts for hooks: institution name, place, level noun, benefit list."""
    t = _no_free(re.sub(r"\b(19|20)\d\d\b", "", f["Title"]).strip())
    inst = re.match(r"(.+?)\s+(?:Scholarships?|Courses?|Summer)\b", t)
    inst2 = re.match(r"(.+?\s+(?:Awards?|Programs?|Programme|Fellowships?|Internships?))\b", t)
    inst = (inst2.group(1).strip() if inst2 and len(inst2.group(1)) <= 26 else
            inst.group(1).strip() if inst else "")
    if inst and (len(inst) > 26 or inst.lower() == p["lead"].lower()):
        inst = ""
    place = re.sub(r"^the\s+", "", _country_display(p["country"]), flags=re.I) if p["country"] else ""
    lv = _news_levels(f)
    if re.search(r"research|internship|fellowship|course|award|volunteer|conference", type_of(f) + " " +
                 (p.get("purpose") or "").lower()) or is_course_list(f):
        lv = ""  # not a degree programme: no "Bachelor's" hooks
    level = {"BACHELOR'S": "a Bachelor's", "MASTER'S": "a Master's", "PHD": "a PhD"}.get(lv, "")
    if not level and lv:
        level = (lv.replace("BACHELOR'S", "Bachelor's").replace("MASTER'S", "Master's")
                 .replace("PHD", "PhD").replace(" & ", " or "))
    goods = []
    _src = " ".join([f["Title"], f.get("TitleTail", ""), f.get("Intro", "")] +
                    f.get("IntroParas", []) + f.get("Benefits", []))
    _pct = re.search(r"(\d{2})\s*(?:-|–|to)\s*(\d{2,3})\s*%\s*(?:of\s+)?(?:the\s+)?tuition", _src, re.I) or \
        re.search(r"up to\s+(\d{2,3})\s*%\s*(?:of\s+)?(?:the\s+)?tuition", _src, re.I)
    if _pct:
        p["pct"] = _pct.group(_pct.lastindex)
    for c in CITIES:
        if re.search(r"\b" + re.escape(c) + r"\b", f["Title"]):
            place = c
            break
    if p["stipend"]:
        goods.append("Stipend")
    _partial = re.search(r"(?i)\bhalf(?:\s+of)?\s+(?:the\s+)?tuition|partial tuition|tuition reduction|"
                         r"\b\d{2}\s*%\s*(?:of\s+)?(?:the\s+)?tuition", _src)
    if re.search(r"(?i)\bhalf(?:\s+of)?\s+(?:the\s+)?tuition", _src) and not p.get("pct"):
        p["pct"] = "50"
        p["half"] = True
    if ("Tuition" in p["benefit"] or "Tuition" in p["extras"]) and not _partial:
        goods.insert(0, "Tuition")
    goods += [x for x in p["extras"] if x in ("Housing", "Flights")]
    return inst, place, level, list(dict.fromkeys(goods))

def build_photo_hook(f, last=""):
    """Hook bank (Khalid 26 Dec: 'use 100+ hooks, every post new').
    ~40 openings x ~20 middles x ~15 endings, every phrase gated by a
    verified fact; random pick per job (JOB id seed) among the full,
    balanced combos; never the same opening, ending or box pattern as
    the last /photo post. Returns (lines, memory 'PAT:Eid:Oid')."""
    import random
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from render_photo_hook import fits, line_px, MAX_W
    p = _photo_parts(f)
    inst, place, level, goods = _photo_extra(f, p)
    lp = (last.split(":") + ["", "", "", ""])[:4]
    last_pat, last_end, last_open, last_mid = lp
    H = lambda t: (t, True)
    N = lambda t: (t, False)
    lead, who = p["lead"], p["who"]
    amt = p["benefit"] if p["verb"] == "Pays" else ""
    prize = p["benefit"] if p["verb"] == "Awards" else ""
    course = is_course_list(f)
    single = course and is_single_course(f)
    tuition = "Tuition" in goods
    stipend = p["stipend"]
    housing = "Housing" in goods
    flights = "Flights" in goods
    days = days_left(f)
    dl = _deadline_date(f)
    varies = bool(re.search(r"varies|example|rolling|channel", _caption_deadline(f), re.I))
    dshort = f"{dl.day} {dl.strftime('%b')}" if dl and not varies else ""
    if re.match(r"(?i)\s*(tied to|varies|depends|set by|each)\b", f.get("Deadline", "")):
        dshort = ""  # one channel's date is not the deadline (Nursing: ECU only)
    if _host_list(f):
        place = ""  # several universities in several countries
    is_open = f.get("Status", "").lower().startswith("open") or (days is not None and days >= 0)
    noun = p["purpose"] or level or ""
    lvl = level.replace("a ", "", 1) if level.startswith("a ") else level
    tl = (f["Title"] + " " + f.get("TitleTail", "")).lower()
    pct = p.get("pct", "")
    kind_t = type_of(f).title()
    if re.search(r"\bvisa\b|opportunity card|work permit|residence permit",
                 (f["Title"] + " " + f.get("TitleTail", "")).lower()):
        kind_t = "Visa"
    intl = bool(re.search(r"international|foreign|all nationalit|any nationalit",
                          (f.get("Who can apply", "") + " " + f.get("Intro", "")).lower()))
    intern = "internship" in type_of(f)
    summer = "summer" in tl
    research = "research" in tl
    blob = " ".join([f["Title"], f.get("What it covers", "")] + f.get("Benefits", [])).lower()
    no_ielts = bool(re.search(r"no ielts|without ielts|ielts not required|no english test", blob))
    subj = re.sub(r"^(?:a |\d+ )?No-Cost\s*|\s*Courses?$", "", p["benefit"]).strip() if course else ""
    name = inst or lead
    O, M, E = [], [], []  # (id, phrases)
    def _id(ph):
        # numbers ignored: "9 Weeks Left" and "5 Weeks Left" count as the same hook
        return hashlib.md5(re.sub(r"[\d,.]+", "#", " ".join(t for t, _h in ph).lower())
                           .encode()).hexdigest()[:6]
    def o(i, cond, *ph):
        if cond: O.append((_id(ph), list(ph)))
    def m(i, cond, *ph):
        if cond: M.append((_id(ph), list(ph)))
    def e(i, cond, *ph):
        if cond and _id(ph) not in [x[0] for x in E]: E.append((_id(ph), list(ph)))
    # ---- openings (line 1)
    o("O1", amt and lead, H(lead), N("Pays"), H(amt))
    o("O2", amt, N("Get Paid"), H(amt))
    o("O3", amt, N("Earn"), H(amt))
    o("O4", stipend and lead, H(lead), N("Will Pay You"))
    o("O5", stipend and place, N("Get Paid to Study in"), H(place))
    o("O6", tuition and place, H("Pay No Tuition"), N("in"), H(place))
    o("O7", tuition and place, H("Zero Tuition"), N("in"), H(place))
    o("O8", tuition and lead, H(lead), N("Covers Your Tuition"))
    o("O9", tuition and lead, H(lead), N("Will Pay Your Tuition"))
    o("O10", place and not course, N("Want to Study in"), H(place + "?"))
    o("O11", place and not course, N("Dream of"), H(place + "?"))
    o("O12", place and not course, H(place), N("Is Calling You"))
    o("O13", place and not course, N("Your Ticket to"), H(place))
    o("O14", level and place, N("Your"), H(lvl), N("in"), H(place))
    o("O15", level and place, N("Study"), H(level), N("in"), H(place))
    o("O16", False, N("Big News for"), H(who))  # weak (30 Dec)
    o("O17", days is not None and 0 < days <= 30, N("Only"), H(f"{days} Days"), N("Left"))
    o("O18", days is not None and 0 < days <= 45, H(f"{days} Days"), N("to Apply"))
    o("O19", days is not None and 0 < days <= 14 and name, N("Last Chance:"), H(name))
    o("O20", days is not None and 0 < days <= 21 and name, N("Closing Soon:"), H(name))
    o("O21", name and is_open and not course, H(name), N("Is Now Open"))
    o("O22", place and is_open and not course, N("Applications Open in"), H(place))
    o("O23", name and not course, N("Don't Miss"), H(name))
    o("O24", prize, N("Win"), H(prize))
    o("O25", prize and lead, H(lead), N("Awards"), H(prize))
    o("O26", intern and place, H("Paid Internship"), N("in"), H(place)) if stipend else None
    o("O27", intern and lead, H(lead), N("Wants Interns"))
    o("O28", summer and place, N("Spend Your Summer in"), H(place))
    o("O29", research and place, H("Research"), N("in"), H(place), N("This Summer")) if summer else None
    o("O30", course and subj, N("Learn"), H(subj), N("at No Cost"))
    o("O31", course and lead, H(lead), N(p["verb"]), H(p["benefit"]))
    o("O32", single and lead, N("Get Certified by"), H(lead))
    o("O33", course, N("Upskill in"), H(subj or "Minutes"), N("at No Cost")) if subj else None
    o("O34", course and lead, N("Study Online With"), H(lead))
    o("O41", course and subj, N("Master"), H(subj), N("From Home"))
    o("O42", course and subj, H(subj), N("Skills at No Cost"))
    o("O43", course and lead and not single, H(lead), N("Teach You"), H(subj or "Online"))
    o("O44", single and lead, H(lead), N("Teaches You"), H(subj or "Online"))
    o("O45", course, N("No Fees."), H("Just Learn."))
    o("O35", tuition and stipend and place, N("Study in"), H(place), N("and Get Paid"))
    o("O36", housing and place, N("Live and Study in"), H(place))
    o("O37", lead and not course and p["benefit"].lower() not in ("programme", "program", "opportunity", "")
      and not (p["verb"] == "Funds" and re.search(r"(?i)no funding|not funding", f.get("What it covers", ""))),
      H(lead), N(p["verb"]), H(p["benefit"])) if p["verb"] not in ("Pays", "Awards") else None
    o("O38", level and not course, N("Calling All"), H(lvl.replace("a ", "") + " Applicants")) if level and "," not in level else None
    o("O39", place and stipend, H(place), N("Pays International Students"))
    o("O40", no_ielts and place, N("No IELTS?"), N("Study in"), H(place))
    half = bool(p.get("half"))
    o("O55", half, N("Get"), H("Half Your Tuition"), N("Paid"))
    o("O56", half and lead, H(lead), N("Pays"), H("Half Your Tuition"))
    o("O46", pct and lead and not half, H(lead), N("Covers Up to"), H(f"{pct}% Tuition"))
    o("O47", pct and not half, N("Get Up to"), H(f"{pct}% Off Tuition"))
    o("O48", pct and place and not half, H(f"Up to {pct}% Tuition"), N("Covered in"), H(place))
    o("O49", lead and not course and p.get("lead_kind") != "country", N("Study at"), H(lead))
    o("O50", lead and not course, H(lead), N("Is Offering a"), H(kind_t))
    o("O51", place and not course, N("New"), H(kind_t), N("in"), H(place))
    o("O52", False, H(kind_t + " Alert:"), N(lead))  # "Programme Alert: Commonwealth" read badly (30 Dec)
    o("O53", inst and len(inst) <= 24, H(inst))
    o("O54", place and not course, N("Study in"), H(place))
    # ---- middles (line 2)
    m("M1", amt, N("+"), H(amt.replace("Up to ", "")) if False else H(amt)) if False else None
    m("M2", goods and len(goods) >= 2, H(" + ".join(goods)))
    m("M3", tuition and not stipend, N("With"), H("Your Tuition Covered"))
    m("M4", tuition and stipend, N("With"), H("Tuition + a Stipend"))
    m("M5", amt, N("With a"), H(amt), N("Stipend")) if amt and "a " in amt else None
    m("M6", amt, H(amt), N("+"), H(" & ".join([g for g in goods if g != "Stipend"][:2]))) if [g for g in goods if g != "Stipend"] else None
    m("M7", housing, N("Housing"), H("Included"))
    m("M8", flights and housing, H("Flights + Housing"), N("Paid"))
    m("M9", level and place, N("for"), H(level), N("in"), H(place))
    m("M10", level and inst and not re.search(r"government|ministry", inst, re.I),
      N("for"), H(level), N("at"), H(inst))
    m("M11", who, N("for"), H(who))
    m("M12", noun and not course, N("for"), H(noun))
    m("M13", tuition and level, N("Your"), H(lvl + " Tuition"), N("Covered"))
    m("M14", prize and p["purpose"], N("for"), H(p["purpose"]))
    m("M15", course and "With Certificate" in p["extras"], H("With Certificate"), N("at No Cost"))
    m("M16", course and subj and lead, H(subj), N("Course by"), H(lead))
    m("M17", course, N("Self-Paced"), H("Online"), N("Learning"))
    m("M22", course and "With Certificate" in p["extras"], N("Finish and Get a"), H("Certificate"))
    m("M23", course and not single and p["benefit"], H(p["benefit"]))
    m("M24", course, N("Learn at"), H("Your Own Pace"))
    m("M25", course and subj, N("Beginner-Friendly"), H(subj), N("Lessons"))
    m("M18", summer and research, H("Summer Research"), N("+"), H("Housing")) if housing else None
    m("M19", inst and place and place.lower()[:5] not in inst.lower() and not re.search(
        r"government|ministry", inst, re.I), N("at"), H(inst), N("in"), H(place))
    m("M20", tuition and stipend and housing, H("Tuition, Stipend & Housing"), N("Covered"))
    m("M21", place and not course, N("in"), H(place), N("for"), H(who or noun or "You"))
    m("M26", pct, N("Covers"), H(f"{pct}% of Tuition"))
    m("M32", half, N("With"), H("Half Tuition"), N("Covered"))
    m("M27", pct and level and not half, H(f"Up to {pct}% Off"), N("Your"), H(lvl))
    m("M28", intl and not course, N("for"), H("International Students"))
    m("M29", level and not course, N("Merit Funding for"), H(lvl))
    m("M30", level and not course, N("for"), H(lvl + " Applicants"))
    m("M31", kind_t and not course and (who or not re.search(r"(?i)professional|career|experience", f.get("Level", "") + f.get("Who can apply", ""))),
      H(kind_t), N("for"), H(who or "Talented Students"))
    # ---- endings (line 3)
    e("E1", dshort, H(f"Apply by {dshort}"))
    e("E2", dshort, N("Closes"), H(dshort))
    e("E3", dshort, N("Deadline:"), H(dshort))
    e("E4", days is not None and 1 < days <= 60, N("Only"), H(f"{days} Days Left"))
    e("E5", days is not None and 14 < days <= 90, H(f"{(days or 0) // 7} Weeks"), N("Left to Apply"))
    for i, k in enumerate(p["killers"]):
        if not k.startswith("Apply by"):
            e(f"K{i}", True, H(k))
    e("E6", who and dshort, H(who), N("|"), H(f"Apply by {dshort}"))
    _lk = (p["killers"] or [""])[-1]
    e("E7", who and _lk and not _lk.startswith("Apply"), H(who), N("|"), H(_lk))
    e("E8", "Open to Foreigners" in p["killers"] and dshort, H("Open to Foreigners"), N("|"), H(dshort))
    e("E9", "Open Worldwide" in p["killers"] and dshort, H("Open Worldwide"), N("|"), H(dshort))
    e("E10", course, H("Start Anytime"))
    # v32 endings that need no date (posts with no deadline field)
    _dlow = f.get("Deadline", "").lower()
    e("E17", intl and not course, N("Open to"), H("International Students"))
    e("E18", bool(re.search(r"\bmerit", blob)) and not course, H("Merit-Based"), N("|"), H(kind_t))
    _yrs = re.search(r"up to (one|two|three|four|five|\d) years?", blob)
    e("E19", bool(_yrs) and bool(tuition or stipend or amt or pct), H((f"Up to {_yrs.group(1).title()} Year" + ("" if _yrs.group(1).lower() in ("one", "1") else "s")) if _yrs else ""), N("of Support"))
    e("E20", (not dl) and bool(re.search(r"^\s*none\b|no (?:application )?deadline|rolling|any ?time|all year", _dlow)),
      H("No Deadline"), N("|"), H("Apply Anytime"))
    _dur = re.search(r"\b(\d{1,2})\s+(months?|weeks?)\b", f.get("TitleTail", ""), re.I)
    e("E21", bool(_dur), N("Stay"), H(f"{_dur.group(1)} {_dur.group(2).title()}" if _dur else ""))
    e("E11", course, H("Start Today"), N("|"), H("Online"))
    e("E15", course, H("Open to Everyone"))
    e("E16", course and "With Certificate" in p["extras"], H("Certificate Included"))
    e("E12", no_ielts, H("No IELTS Needed"))
    e("E13", is_open and not course and not dshort, H("Applications Open"))
    e("E14", "No Application Fee" in p["killers"] and dshort, H("No Fee"), N("|"), H(f"Apply by {dshort}"))
    # v32: visa / job / volunteer posts get their own verified phrases,
    # and no post that is not a study programme says "Study".
    _ttl = (f["Title"] + " " + f.get("TitleTail", "") + " " + type_of(f)).lower()
    visa = bool(re.search(r"\bvisa\b|opportunity card|work permit|job seeker|residence permit", _ttl))
    volunteer = "volunteer" in _ttl
    nonstudy = visa or volunteer or bool(re.search(
        r"internship|challenge|competition|award|conference|summit|summer|research|job", _ttl))
    _bl = " ".join([f.get("What it covers", "")] + f.get("Benefits", []) + f.get("Eligibility", [])).lower()
    _jobdur = re.search(r"(\d{1,2})\s+months?\s+to\s+find\s+a\s+job", _ttl)
    if visa and place:
        o("V1", True, N("Move to"), H(place))
        o("V2", True, N("Work in"), H(place))
        o("V3", True, H(place), N("Wants Skilled Workers")) if re.search(r"skilled", _bl + _ttl) else None
        o("V4", True, N("Your Visa to"), H(place))
        m("V5", "no job offer" in _bl or "without a job offer" in _bl, N("No"), H("Job Offer"), N("Needed"))
        m("V6", bool(_jobdur), H(f"{_jobdur.group(1)} Months" if _jobdur else ""), N("to Find a Job"))
        m("V7", re.search(r"part-time|20 hours", _bl), N("Work"), H("Part-Time"), N("While You Search"))
        m("V8", re.search(r"outside the eu|non-eu", (f.get("Who can apply", "") + _bl).lower()),
          N("for"), H("Non-EU Citizens"))
        m("V9", re.search(r"family|partner", _bl), N("Bring Your"), H("Family"))
        e("V10", re.search(r"points", _bl), N("Points-Based"), H("Self-Check"))
    if volunteer:
        o("U1", bool(lead), N("Volunteer With the"), H(lead))
        o("U2", True, H("Volunteer"), N("Online"))
        m("U3", re.search(r"anywhere|any device|remote", _bl), N("From"), H("Anywhere"), N("in the World"))
        m("U4", re.search(r"no travel", _bl), H("No Travel"), N("Needed"))
        m("U5", re.search(r"skill|experience", _bl), N("Use Your"), H("Skills"), N("for Good"))
        e("U6", re.search(r"open all year|all year", " ".join(v for _k, v in f.get("Dates", [])).lower()),
          H("Open All Year"))
        e("U7", re.search(r"at least 18|18 years|aged? 18", _bl), N("Open to"), H("Ages 18+"))
    O = [x for x in O if x]
    if nonstudy:
        _st = lambda L: re.search(r"\bStudy\b|\bStudying\b", " ".join(t for t, _ in L[1]))
        O = [x for x in O if not _st(x)]
        M[:] = [x for x in M if not _st(x)]
        E[:] = [x for x in E if not _st(x)]
    if os.environ.get("PHOTO_DEBUG"):
        print("O", [" ".join(t for t, _ in l) for _i, l in O])
        print("M", [" ".join(t for t, _ in l) for _i, l in M])
        print("E", [" ".join(t for t, _ in l) for _i, l in E])
    rnd = random.Random(f"{os.environ.get('JOB_ID', '')}|{f['Title']}|{last}")
    def slots(L):
        idx = [i for i, (_t, h) in enumerate(L) if h]
        out = {}
        if idx and idx[0] == 0:
            out["S"] = 0
        if idx and idx[-1] == len(L) - 1:
            out["E"] = len(L) - 1
        mids = [i for i in idx if 0 < i < len(L) - 1]
        if mids:
            out["M"] = mids[0]
        return out
    def words(L):
        return set(re.findall(r"[a-z0-9$£€¥]+", " ".join(t for t, _h in L).lower())) - {
            "a", "the", "in", "for", "to", "at", "and", "your", "of", "with", "is", "+", "|"}
    def collect(min12, min3, allow_repeat):
      out = []
      for oid, l1 in O:
          for mid, l2 in M:
              for eid, l3 in E:
                  lines = [l1, l2, l3]
                  if not all(fits(L) for L in lines):
                      continue
                  w1, w2, w3 = words(l1), words(l2), words(l3)
                  if (w1 & w2) or (w2 & w3) or (w1 & w3):
                      continue  # never repeat the same word/fact on two lines
                  px = [line_px(L) for L in lines]
                  if min(px[:2]) < min12 * MAX_W or px[2] < min3 * MAX_W:
                      continue
                  avail = [slots(L) for L in lines]
                  pats = [pt for pt in PATTERNS if all(c in av for c, av in zip(pt, avail))
                          and pt != last_pat]
                  if not pats:
                      if not allow_repeat:
                          continue
                      pats = [pt for pt in PATTERNS if all(c in av for c, av in zip(pt, avail))]
                      if not pats:
                          continue
                  if not allow_repeat and (oid == last_open or eid == last_end):
                      continue
                  out.append((min(px[:2]) / MAX_W - (0.3 if mid == last_mid else 0),
                                oid, mid, eid, lines, pats, avail))
      return out
    # ---- v33: whole 3-line hooks in styles (Khalid 27 Dec: "every post a
    # new hook and a new style; not the deadline every time"). Each template
    # is one coherent sentence set; facts gate every phrase. The deadline
    # appears only in the "urgent" style, which is used when the deadline
    # is near (<= 45 days) or about 1 post in 5. The style of the last
    # /photo post is never repeated.
    _fams = {"news", "question", "dream", "objection", "benefit", "who", "urgent", "course"}
    last_fams = {x for x in (lp[1], lp[3]) if x in _fams}
    if pct and p.get("half"):
        ben = "Half Your Tuition"
    elif pct:
        ben = f"Up to {pct}% Off Tuition"
    elif tuition and (stipend or amt):
        ben = "Tuition + Stipend"
    elif amt:
        ben = amt
    elif tuition:
        ben = "Tuition Covered"
    elif stipend:
        ben = "a Monthly Stipend"
    elif flights and housing:
        ben = "Flights + Housing"
    elif prize:
        ben = prize
    else:
        ben = ""
    who_t = who or ("International Students" if intl else "")
    if who_t and not re.search(r"(?i)student|grad|leader|people|youth|professional|learner|women|"
                               r"citizen|researcher|scientist|beginner|ages|nationals|engineer", who_t):
        who_t += " Students"
    # short institution/programme name: "NYU Abu Dhabi Master's" -> "NYU Abu Dhabi"
    name = re.sub(r"(?i)\s+(?:master['’]s|mba|phd|bachelor['’]s|scholarships?)$", "",
                  name or "").strip() or name
    is_country = (name.lower() in COUNTRY_THEME or name == place
                  or bool(re.search(r"(?i)government|ministry", name)))
    clead = p["lead"] if course else ""
    if re.search(r"(?i)master|phd|doctor", lvl or "") and re.search(r"(?i)undergrad|bachelor", who_t):
        who_t = lvl + " Students"  # QEC: master's award, not "Undergrads"
    kind_t = re.sub(r"['’]S\b", "'s", kind_t)
    if re.search(r"(?i)bachelor|master|phd", kind_t):
        kind_t = "Programme"
    wks = (days or 0) // 7
    urgent_ok = bool(dshort) and days is not None and 0 <= days and (
        days <= 10 or rnd.random() < 0.25)
    HK = []  # (family, tid, [l1, l2, l3])
    def _pick(line):
        """A line may be a tuple of versions (long -> short): keep the
        longest version that fits, so every line is a full line."""
        alts = list(line) if isinstance(line, tuple) else [line]
        alts = [list(a) for a in alts if a and all(t.strip() for t, _ in a)]
        ok = [a for a in alts if fits(a)]
        return max(ok, key=line_px) if ok else (alts[-1] if alts else [])
    def hk(fam, tid, cond, *ls):
        if cond:
            HK.append((fam, tid, [_pick(l) for l in ls]))
    st = not course and not nonstudy
    gov = bool(re.search(r"(?i)government|stipendium|national|ministry", f["Title"] + " " + f.get("Host", "")))
    # facts every post has even without money or a level
    _elig = " ".join([f.get("Who can apply", ""), f.get("Level", "")] + f.get("Eligibility", []))
    _ag = re.search(r"(?i)\bages?\s*(\d{2})\s*(?:[–-]|to)\s*(\d{2})\b", _elig) or \
        re.search(r"(?i)between (\d{2}) and (\d{2}) years", _elig)
    ages = f"Ages {_ag.group(1)}–{_ag.group(2)}" if _ag else ""
    _tt2 = html.unescape(f.get("TitleTail", ""))
    _pl = re.search(r"(?i)\b(\d{1,4})\s+(places|seats|spots|fellows|winners|awards)\b", _tt2 + " " + f.get("What it covers", ""))
    places_t = f"{_pl.group(1)} {_pl.group(2).title()}" if _pl else ""
    _ct = re.search(r"(?i)(?:places|seats|spots)?,?\s*(?:in\s+)?([A-Z][a-z]+(?:\s+(?:and|&)\s+[A-Z][a-z]+)+)\s*$", _tt2)
    cities = _ct.group(1) if _ct else ""
    _bl0 = ""
    for b in f.get("Benefits", []):
        lab = html.unescape(b.partition(":")[0]).strip()
        if ":" in b and 1 <= len(lab.split()) <= 3 and len(lab) <= 22 and not re.search(r"(?i)note|tip|not covered", lab):
            _bl0 = lab.title()
            break
    _yr = re.search(r"(?i)\b(two|three|four|2|3|4)[- ]year\b", f["Title"] + " " + f.get("Intro", "") + " " + f.get("What it covers", ""))
    yrs = ({"two": "2", "three": "3", "four": "4"}.get(_yr.group(1).lower(), _yr.group(1)) + "-Year") if _yr else ""
    world = bool(re.search(r"(?i)no nationality limit|from around the world|any country|all nationalities|any nationality|worldwide", _elig + " " + f.get("Intro", "")))
    pro = bool(re.search(r"(?i)professional|career", f.get("Level", "") + " " + f.get("Who can apply", "")))
    nm = re.sub(r"\s+20\d\d\b.*$", "", html.unescape(f["Title"])).strip()
    nm = re.sub(r"(?i)\s+(program|programme)$", "", nm) if len(nm) > 18 else nm
    nmx = name if (name and not is_country) else nm
    lvs = (lvl + " Students") if lvl and not re.search(r"(?i)student", lvl) else lvl
    # closing lines (line 3), each a full line; the deadline only when urgent
    C3 = []
    if intl or world:
        C3.append([N("Open to"), H("International Students")] if not pro else [H("Any Nationality"), N("Can Apply Now")])
    if ages:
        C3.append([N("If You Are"), H(ages.replace("Ages ", "Aged ")), N("Apply Now")])
    if places_t:
        C3.append([N("Only"), H(places_t), N("Available Worldwide" if world else "Available")])
    if urgent_ok and dshort:
        C3.append([N("Apply Before the"), H(dshort), N("Deadline")])
    if urgent_ok and days is not None and 0 < days <= 60:
        C3.append([N("Only"), H(f"{days} Days Left"), N("to Apply")] if (days or 0) > 1 else [H("Last Day"), N("to Apply")])
    def c3(i):
        return C3[(i + rnd.randrange(len(C3))) % len(C3)] if C3 else [N("Apply for This"), H(kind_t)]
    # ---- v35: competitor-style hooks (studied @fully.scholarships and
    # @scholarshipscorner, 30 Dec 2026). One flowing sentence split over 3
    # FULL lines, always naming the programme, packed with real selling
    # points: funding tag, duration, place, level, money, objection killers
    # ("Open to All", "No IELTS", "No Application Fee"). No "link in bio",
    # deadline only in the urgent version. Every fact comes from the post.
    cert = "certific" in (tl + " " + " ".join(f.get("Benefits", []))).lower()
    _blob2 = " ".join([f["Title"], f.get("TitleTail", ""), f.get("Intro", ""), f.get("What it covers", "")]
                      + f.get("Benefits", []) + f.get("Eligibility", []) + [f.get("Deadline", ""), f.get("How to apply", "")]).lower()
    _yr2 = re.search(r"\b(20\d\d(?:[/–-]\d{2,4})?)\b", html.unescape(f["Title"]))
    year = _yr2.group(1) if _yr2 else ""
    prog = re.sub(r"\s+20\d\d\b.*$", "", html.unescape(f["Title"])).strip()
    prog = _no_free(prog) or prog
    progY = f"{prog} {year}".strip()
    _du = re.search(r"\b(\d{1,2})[- ](days?|weeks?|months?|years?)\b", html.unescape(f.get("TitleTail", "") + " " + f["Title"]), re.I) \
        or re.search(r"\b(\d{1,2}|two|three|four|six|nine|ten|twelve)[- ](day|week|month|year)s?[- ](?:long )?(?:programme|program|master|master's|"
                     r"internship|course|summit|forum|fellowship|research|leadership|camp|conference|exchange|placement|degree)", _blob2)
    _nmap = {"two": "2", "three": "3", "four": "4", "six": "6", "nine": "9", "ten": "10", "twelve": "12"}
    if _du:
        _n = _nmap.get(_du.group(1).lower(), _du.group(1))
        _u = _du.group(2).lower().rstrip("s")
        dur_t = f"{_n} {_u.title()}{'s' if _n != '1' else ''}"
    else:
        dur_t = ""
    ffund = _ff(f["Title"] + " " + f.get("TitleTail", "") + " " + f.get("Intro", "") + " " + f.get("What it covers", ""))
    nofee = bool(re.search(r"no application fee|no fee to apply|application fee: none|free to apply|no registration fee|no enrollment fee", _blob2))
    open_all = bool(world or re.search(r"open to all nationalities|all nationalities|any nationality|open worldwide", _blob2))
    lv2 = (lvl or "").replace(" and ", " & ")
    money2 = (amt or "")
    sell = []  # strongest objection killers, in order
    if no_ielts:
        sell.append([("No IELTS Required", True)])
    if nofee:
        sell.append([("No Application Fee", True)])
    if open_all and not course:
        sell.append([("Open to All Nationalities", True)])
    def W(*parts):
        """parts: (text, highlight) -> word tokens"""
        out = []
        pid = 0
        _parts = []
        for t, hl in parts:
            if not t:
                continue
            m_y = re.match(r"^(.*\S)\s+(20\d\d\S*)$", t)
            if m_y and not re.search(r"[$€£¥%]", m_y.group(1)):
                _parts += [(m_y.group(1), hl), (m_y.group(2), False)]  # year is its own plain part
            else:
                _parts.append((t, hl))
        for t, hl in _parts:
            pid += 1
            for w in t.split():
                out.append((w, hl, pid))
        clean = []
        for w, hl, pi in out:
            if w in ("|", "–") and (not clean or clean[-1][0] in ("|", "–")):
                continue
            clean.append((w, hl, pi))
        while clean and clean[-1][0] in ("|", "–", "in", "With", "for", "the"):
            clean.pop()
        if len(clean) < 6:
            return None
        # pack more real selling points until the sentence fills 3 lines
        _txt = lambda tk: " ".join(x[0] for x in tk)
        extras = [x for x in (lv2, s0, s1, money2, ben, dur_t,
                              "Open to All Nationalities" if open_all and not course else "")
                  if x and x.lower() not in _txt(clean).lower()
                  and not (x.startswith("Open to All") and re.search(r"(?i)open to all", _txt(clean)))
                  and not (x == lv2 and x.split()[0].replace("’", "'").lower()[:6] in _txt(clean).replace("’", "'").lower())]
        while extras and line_px([(_txt(clean), False)]) < 2.2 * MAX_W:
            x = extras.pop(0)
            pid += 1
            clean.append(("|", False, pid))
            pid += 1
            for w in x.split():
                clean.append((w, True, pid))
        return clean
    CH = []  # (family, tid, tokens)
    BOUND = set()
    def ch(fam, tid, cond, *parts):
        if cond:
            tk = W(*parts)
            if tk:
                CH.append((fam, tid, tk))
    pl = place if place and place.lower() not in prog.lower() else ""
    # objection killers exactly as competitors write them (30 Dec refs)
    if open_all and no_ielts:
        KILL = [("Open to all", False), ("–", False), ("Without IELTS", True)]
    elif nofee and no_ielts:
        KILL = [("No Application Fee", False), ("|", False), ("No IELTS", True)]
    elif open_all and nofee:
        KILL = [("Open to all", False), ("–", False), ("No Application Fee", True)]
    elif open_all:
        KILL = [("Open to all", True)]
    elif nofee:
        KILL = [("No Application Fee", True)]
    elif no_ielts:
        KILL = [("Without IELTS", True)]
    else:
        KILL = []
    prog_rest0 = prog[len(nmx):].strip() if nmx and prog.lower().startswith(nmx.lower()) else ""
    kplural = ("Scholarships" if "scholar" in kind_t.lower() else "Internships" if "intern" in kind_t.lower()
               else "Fellowships" if "fellow" in kind_t.lower() else "")
    s0 = sell[0][0][0] if sell else ""
    s1 = sell[1][0][0] if len(sell) > 1 else ""
    # --- exact competitor patterns (his 30 Dec references) ---
    short_dur = dur_t and re.search(r"(?i)day|week|month", dur_t)
    ch("fund", "A1", short_dur and ffund and not course, (dur_t, False), ("Fully Funded", True), (prog, False),
       ((f"in {pl}" if pl else ""), True), ("–", False), *KILL)
    ch("fund", "A2", short_dur and ffund and not course, ("Fully Funded", True), (dur_t, False), (prog, True),
       ((f"in {pl}" if pl else ""), False), ("–", False), *KILL)
    if prog_rest0 and len(prog_rest0.split()) == 1:
        prog_rest0 = kplural or prog_rest0  # "has Announced Scholarships", not "[Scholarship]"
    _ann_ok = nmx and nmx != prog and len(nmx.split()) <= 4
    ch("announce", "B1", _ann_ok and not is_country and not course and (ffund or ben or lv2),
       (nmx, True), ("has Announced", False), ("Fully Funded" if ffund else "", False),
       (prog_rest0 or kplural or kind_t, True), ((f"in {pl}" if pl and pl.lower() not in nmx.lower() else ""), False),
       (("for " + lv2) if lv2 and lv2.split()[0].replace("’", "'").lower()[:6] not in (prog_rest0 or prog).replace("’", "'").lower() else "", False),
       ("–", False), *(KILL or [(ben, True)]))
    ch("course", "B2", course and clead and subj, (clead, True), ("Launched", False), (subj + " Online Courses", True),
       ("With", False), ("Certificates" if cert else "Lessons at No Cost", True), ("–", False), ("No Enrollment Fee", True))
    ch("open", "C1", is_open and not course, ("Applications Open For", False),
       ("Fully Funded" if ffund else "", True), (prog, True), ((f"in {pl}" if pl else ""), True), ("–", False),
       *(KILL or ([(lv2, True)] if lv2 else [(ben, True)])))
    ch("country", "D1", pl and nmx and not is_country and ffund and kplural and not course,
       (pl, False), ("Opens", False), ("Fully Funded", True), (kplural, True), (f"at {nmx}", False), ("–", False), *KILL)
    ch("money", "E1", money2 and not course, (prog, True), ((f"in {pl}" if pl else ""), False), ("|", False),
       (money2, True), ("–", False), *KILL)
    # funding-tag first ("Fully Funded Erasmus Mundus Scholarship 2027 in Europe | 2 Years")
    ch("fund", "f1", ffund and not course, ("Fully Funded", True), (progY, False), ((f"in {pl}" if pl else ""), True),
       ("|", False), (lv2 or dur_t or s0, False))
    ch("fund", "f2", ffund and not course and not pl, ("Fully Funded", True), (progY, False), ("|", False),
       (lv2 or dur_t, True), ("–", False), (s0 or "Apply Now", False))
    # duration first ("4 Days Fully Funded Young Economic Forum Dubai – Open to All, Without IELTS")
    ch("duration", "d1", dur_t and not course and re.search(r"(?i)day|week|month", dur_t), (dur_t, True),
       ("Fully Funded" if ffund else "", ffund), (progY, False), ((f"in {pl}" if pl else ""), True), ("–", False), (s0 or ben, False))
    ch("duration", "d2", dur_t and not course and not ffund and re.search(r"(?i)day|week|month", dur_t), (dur_t, True),
       (progY, False), ((f"in {pl}" if pl else ""), True), ("–", False), (s0 or ben or "Apply Now", False))
    ch("duration", "d3", dur_t and pl and not course and (st or not re.search(r"(?i)year", dur_t)), ("Spend", False), (dur_t, True), ((f"in {pl}" if pl else ""), False),
       ("With the", False), (progY, True), ("|", False), (money2 or ben or s0, False))
    # applications open ("Applications Open for Taiwan International Internship Program (NTD 30,000/Month + Airfare)")
    ch("open", "o1", is_open and not course, ("Applications Open for", False), (progY, True), ((f"in {pl}" if pl else ""), False),
       ("|", False), (ben or s0 or lv2, True))
    ch("open", "o2", is_open and not course and not pl, ("Applications Open for the", False), (progY, True),
       ("|", False), (ben or s0 or lv2, True))
    # study-in ("Study in Sweden With a Fully Funded Swedish Institute Scholarship")
    ch("study", "s1", pl and st and ben, ("Study in", False), (pl, True), ("With", False), (ben, True),
       ("Through the", False), (progY, False))
    ch("study", "s2", pl and st and ffund, ("Study in", False), (pl, True), ("With a Fully Funded", False), (prog, True),
       ("|", False), (lv2 or s0, False))
    # money ("Master Mind Scholarship 2027 in Belgium | Up to €10,750 in Funding")
    ch("money", "m1", money2 and not course, (progY, False), ((f"in {pl}" if pl else ""), True), ("|", False), (money2, True),
       ("–", False), (s0 or lv2, False))
    ch("money", "m2", money2 and (stipend or "month" in money2.lower() or "week" in money2.lower()) and pl and not course,
       ("Get Paid", False), (money2, True), ((f"in {pl}" if pl else ""), False), ("Through the", False), (progY, True))
    # institution news ("Harvard University Is Offering ... for Everyone – No Enrollment Fee")
    ch("news", "n1", nmx and ben and not course and not is_country, (nmx, True), ("Is Offering", False), (ben, True),
       ("for", False), (lvs or who_t or "International Students", False), ("–", False), (s0 or ("Apply by " + dshort if urgent_ok and dshort else ""), False))
    prog_rest = prog[len(nmx):].strip() if nmx and prog.lower().startswith(nmx.lower()) else prog
    ch("news", "n2", nmx and not course and not is_country and (s0 or ben) and len(prog_rest.split()) >= 2,
       (nmx, True), ("Opens Its" if prog_rest != prog else "Opens the", False), (prog_rest + (" " + year if year else ""), False),
       ("for", False), (lvs or who_t or "Applicants Worldwide", False), ("–", False), (s0 or ben, True))
    # calling ("Switzerland Is Calling: 3,486 CHF/Month Internship in Geneva")
    ch("calling", "c1", pl and (money2 or ben) and not course, (pl, True), ("Is Calling:", False), (progY, False),
       ("With", False), (money2 or ben, True))
    ch("calling", "c2", pl and flights and not course, ("Travel to", False), (pl, True), ("for the", False), (progY, False),
       ("|", False), ("Flights Covered" if not ffund else "Fully Funded", True))
    # urgent (only here a deadline)
    ch("urgent", "u1", urgent_ok and days is not None and 0 < days <= 30 and not course, (progY, False), ((f"in {pl}" if pl else ""), True),
       ("–", False), ((f"Only {days} Days Left" if (days or 0) > 1 else "Last Day"), True), ("to Apply", False))
    # courses ("Google Has Launched ... Course With Certificate – No Enrollment Fee"; never "Free")
    ch("course", "k1", course and clead and subj, (clead, True), ("Has Launched", False), (subj, True),
       ("Online Courses With", False), ("Certificates" if cert else "No Cost", True), ("– No Enrollment Fee", False))
    ch("course", "k2", course and clead, ("Stop Paying for Courses!", False), (clead, True), ("Offers", False),
       ((f"{len(f.get('CourseList', []))} Courses" if len(f.get("CourseList", [])) >= 2 else subj + " Courses"), True),
       ("With Certificates" if cert else "at No Cost", False))
    ch("course", "k3", course and subj, ("Learn", False), (subj, True), ("Online at No Cost and Earn a", False),
       ("Certificate" if cert else "Skill", True), ("– Open to Everyone", False))
    if nonstudy:
        CH = [c for c in CH if not any(t[0] == "Study" for t in c[2])]
    if is_list_article(f) or (_host_list(f) and not course):
        CH = [c for c in CH if c[0] in ("fund", "open", "urgent")]
    def _lighten(segs):
        """Khalid 30 Dec: too much yellow. Competitors box about a third to
        half of a line, with white words between boxes. Never box a whole
        line: joiners and generic words stay white, and a box covers at
        most ~62% of the line's letters."""
        words = [(w, hl) for t, hl in segs for w in t.split()]
        total = sum(len(w) for w, _ in words) or 1
        JOIN = {"in", "for", "the", "with", "to", "of", "–", "|", "and", "or", "&", "at", "from", "by", "a"}
        GEN = re.compile(r"(?i)^(scholarships?|programm?e?s?|fellowships?|internships?|awards?|"
                         r"grants?|courses?|20\d\d)$")
        def runs_of(ws):
            out, cur = [], []
            for k, (w, hl) in enumerate(ws):
                if hl:
                    cur.append(k)
                elif cur:
                    out.append(cur); cur = []
            if cur:
                out.append(cur)
            return out
        def share(ws):
            return sum(len(w) for w, hl in ws if hl) / total
        def edge_trim(pred):
            changed = True
            while changed:
                changed = False
                for r in runs_of(words):
                    if len(r) > 1 and pred(words[r[0]][0]):
                        words[r[0]] = (words[r[0]][0], False); changed = True
                    elif len(r) > 1 and pred(words[r[-1]][0]):
                        words[r[-1]] = (words[r[-1]][0], False); changed = True
        # separators never sit inside a box
        words = [(w, hl and w not in ("|", "–")) for w, hl in words]
        if share(words) > 0.62:
            # 1) joiners at the edge of a box go white ("in Belgium" -> in [Belgium])
            edge_trim(lambda w: w.lower() in JOIN)
        if share(words) > 0.62:
            # 1b) a place inside a box gets its own box: [KTH Scholarship] in [Sweden]
            for k in range(1, len(words) - 1):
                w, hl = words[k]
                if hl and w.lower() in ("in", "for", "with") and words[k - 1][1] and words[k + 1][1]:
                    words[k] = (w, False)
        if share(words) > 0.62:
            # 2) generic tail words go white ("[VLIR-UOS] Scholarship")
            for r in runs_of(words):
                while len(r) > 1 and GEN.match(words[r[-1]][0]):
                    words[r[-1]] = (words[r[-1]][0], False); r = r[:-1]
        if share(words) > 0.62 and len(runs_of(words)) > 1:
            # 3) still heavy: keep only the strongest box, never cut a phrase
            rs = sorted(runs_of(words), key=lambda r: -sum(len(words[k][0]) for k in r))
            for r in rs[1:]:
                if share(words) <= 0.62:
                    break
                for k in r:
                    words[k] = (words[k][0], False)
        rs = runs_of(words)
        if len(rs) > 2:
            keep2 = set(k for r in sorted(rs, key=lambda r: -sum(len(words[k][0]) for k in r))[:2] for k in r)
            words = [(w, hl and k in keep2) for k, (w, hl) in enumerate(words)]
        out = []
        for w, hl in words:
            if out and out[-1][1] == hl:
                out[-1] = (out[-1][0] + " " + w, hl)
            else:
                out.append((w, hl))
        return out
    def _wrap(tokens, strict):
        """split one sentence into 3 full lines (each 62-100% of width);
        one yellow box per line = the longest highlighted run on it"""
        n = len(tokens)
        best = None
        def _ok_cut(k):
            w0, h0, p0 = tokens[k - 1]
            w1, h1, p1 = tokens[k]
            if p0 != p1:
                return True  # between two phrases
            part = [t[0] for t in tokens if t[2] == p0]
            if re.search(r"[\d$€£¥%+]", " ".join(part)):
                return False  # never inside an amount or a number phrase
            if part and part[0] == "in":
                return False  # "in Saudi Arabia" stays together
            if w0 in ("Abu", "New", "Hong", "Saudi", "South", "North", "United", "Los", "San", "Sri", "El", "Al",
                      "Hong", "Costa", "Puerto", "Cape", "St.", "Rising", "Mundus"):
                return False  # never "Abu / Dhabi"
            pos = [t[0] for t in tokens].index(w0) if False else None
            k0 = sum(1 for t in tokens[:k] if t[2] == p0)
            if k0 < 2 or len(part) - k0 < 2:
                return False  # no one-word scraps of a name
            return len(part) >= 4  # only long names may break between words
        for i in range(1, n - 1):
            for j in range(i + 1, n):
                if not (_ok_cut(i) and _ok_cut(j)):
                    continue
                parts = [[t[:2] for t in tokens[:i]], [t[:2] for t in tokens[i:j]], [t[:2] for t in tokens[j:]]]
                # a separator at a line break is simply dropped
                parts = [[t for k, t in enumerate(pp) if not ((k == 0 or k == len(pp) - 1) and t[0] in ("|", "–"))] for pp in parts]
                if any(not pp for pp in parts):
                    continue
                if any(p[0][0] in ("|", "–", "in", "With", "for", "the") and k for k, p in enumerate(parts)) and strict:
                    pass
                if any(p[0][0] in ("|", "–") or p[-1][0] in ("|", "–", "in", "the", "for", "With", "a") for p in parts):
                    continue
                if any(re.fullmatch(r"20\d\d\S*", p[0][0]) for p in parts[1:]):
                    continue  # never "2027 | ..." at the start of a line
                _cuts = 0
                _mid = sum(1 for k in (i, j) if tokens[k - 1][2] == tokens[k][2])
                lines = []
                for p in parts:
                    segs = []
                    for w, hl in p:
                        if segs and segs[-1][1] == hl:
                            segs[-1] = (segs[-1][0] + " " + w, hl)
                        else:
                            segs.append((w, hl))
                    runs = [k for k, (t, hl) in enumerate(segs) if hl]
                    if not runs:
                        # no box on this line: box its strongest words (a
                        # number or the longest Capitalised run), like
                        # "[Applications] Open for ..." on competitor posts
                        ws = [w for w, _ in p]
                        stop = {"for", "the", "in", "with", "to", "a", "an", "and", "of", "|", "–", "at", "through", "is", "open"}
                        best_run, cur = [], []
                        for k, w in enumerate(ws):
                            if (w[:1].isupper() or w[:1].isdigit() or w[:1] in "$€£¥") and w.lower() not in stop:
                                cur.append(k)
                            else:
                                if len(" ".join(ws[c] for c in cur)) > len(" ".join(ws[c] for c in best_run)):
                                    best_run = cur
                                cur = []
                        if len(" ".join(ws[c] for c in cur)) > len(" ".join(ws[c] for c in best_run)):
                            best_run = cur
                        if not best_run:
                            break
                        segs = []
                        for k, w in enumerate(ws):
                            hl = k in best_run
                            if segs and segs[-1][1] == hl:
                                segs[-1] = (segs[-1][0] + " " + w, hl)
                            else:
                                segs.append((w, hl))
                        runs = [k for k, (t, hl) in enumerate(segs) if hl]
                    keep = set(sorted(runs, key=lambda k: -len(segs[k][0]))[:2])  # 1-2 boxes per line
                    segs = [(t, hl and k in keep) for k, (t, hl) in enumerate(segs)]
                    segs = _lighten(segs)
                    # merge neighbouring plain text
                    m2 = []
                    for t, hl in segs:
                        if m2 and not hl and not m2[-1][1]:
                            m2[-1] = (m2[-1][0] + " " + t, False)
                        else:
                            m2.append((t, hl))
                    lines.append(m2)
                if os.environ.get("WRAP_DEBUG"):
                    print("  try", [" ".join(t for t, _ in L) for L in lines], [round(line_px(L) / MAX_W, 2) for L in lines] if len(lines) == 3 else len(lines))
                if len(lines) != 3 or not all(fits(L) for L in lines):
                    continue
                px = [line_px(L) for L in lines]
                lo = 0.66 if strict else 0.55
                if min(px) < lo * MAX_W:
                    continue
                score = max(px) - min(px) + _cuts * 0.35 * MAX_W + _mid * 0.6 * MAX_W
                # a box that is only a year or a tiny word looks broken
                if any(re.fullmatch(r"\[?20\d\d\S*|&.*|[A-Z][a-z]{0,3}", t) for L in lines for t, hl in L if hl):
                    score += 0.5 * MAX_W
                if best is None or score < best[0]:
                    best = (score, lines)
        return best[1] if best else None
    def _slot(L):
        k = [i for i, (_t, hl) in enumerate(L) if hl][0]
        return "S" if k == 0 else ("E" if k == len(L) - 1 else "M")
    if os.environ.get("PHOTO_DEBUG"):
        for c in CH:
            print("CH", c[0], c[1], " ".join(("[" + t[0] + "]") if t[1] else t[0] for t in c[2]), "->",
                  _wrap(c[2], False))
    _cfams = {"fund", "duration", "open", "study", "money", "news", "calling", "urgent", "course"}
    _last2 = {x for x in (lp[1], lp[3] if len(lp) > 3 else "") if x in _cfams}
    def _variants(tk):
        """full sentence first, then shorter: no year, then without the
        last '| ...' selling point, then both"""
        out = [tk]
        noyear = [t for t in tk if not re.fullmatch(r"20\d\d\S*", t[0])]
        def cut_last(x):
            idx = [k for k, t in enumerate(x) if t[0] in ("|", "–")]
            return x[:idx[-1]] if idx and idx[-1] > len(x) * 0.5 else x
        for v in (noyear, cut_last(tk), cut_last(noyear), cut_last(cut_last(noyear))):
            if v and v not in out and len(v) >= 5:
                out.append(v)
        return out
    def _wrapv(tk, strict):
        for v in _variants(tk):
            r = _wrap(v, strict)
            if r:
                return r
        return None
    for strict, avoid in ((True, True), (False, True), (True, False), (False, False)):
        pool = []
        for fam, tid, tk in CH:
            if (avoid and fam in _last2) or tid == lp[2]:
                continue
            L3 = _wrapv(tk, strict)
            if L3:
                pool.append((fam, tid, L3))
        _np = [x for x in pool if "".join(_slot(L) for L in x[2]) != (lp[0] or "")[:3]]
        pool = _np  # box positions must differ from the last post (else try the next pass)
        if pool:
            fams = sorted({x[0] for x in pool})
            fam = rnd.choice(fams)
            fam, tid, L3 = rnd.choice([x for x in pool if x[0] == fam])
            pat = "".join(_slot(L) for L in L3)
            prev = lp[1] if lp[1] in _cfams else ""
            mem = f"{pat}:{fam}:{tid}" + (f":{prev}" if prev else "")
            print(f"photo hook: competitor style {fam}/{tid} ({len(pool)} options, {len(fams)} styles) memory={mem}")
            return L3, mem
    # ---- full 3-line hooks; each line lists versions long -> short
    kn = "" if kind_t.lower() in nm.lower() else kind_t  # never "KTH Scholarship Scholarship"
    lvl_s = ("Bachelor's to PhD" if re.search(r"(?i)bachelor", lvl or "") and re.search(r"(?i)phd|doctor", lvl or "")
             else lvl)
    lvs_s = (lvl_s + " Students") if lvl_s and "student" not in lvl_s.lower() else lvl_s
    G2 = lambda: ([N("Get"), H(ben), N("at"), H(nmx)], [N("Get"), H(ben), N("If Selected")],
                  [N("You Could Get"), H(ben)], [N("Get"), H(ben)])
    hk("news", "n1", nmx and ben and not course and (not is_country or gov),
       ([H(nmx), N("Is Offering a"), H(kind_t)], [H(nmx), N("Offers a"), H(kind_t)], [H(nmx), N("Offers a"), H("Scholarship" if "scholar" in kind_t.lower() else kind_t)]),
       ([N("With"), H(ben), N("for"), H(lvs or who_t or "Students")], [N("With"), H(ben), N("for"), H(lvs_s or who_t or "Students")],
        [N("With"), H(ben), N("If Selected")], [N("With"), H(ben)]), c3(1))
    hk("news", "n2", nmx and not course and is_open and (lvs or who_t),
       ([N("Big News From"), H(nmx)], [N("News From"), H(nmx)], [H(nmx)]),
       ([N("Now Accepting"), H(lvs or who_t), N("Applicants")], [N("Now Accepting"), H(lvs_s or who_t)], [N("Now Accepting"), H("Applicants")]), c3(2))
    hk("news", "n3", places_t and nm,
       ([N("Only"), H(places_t), N("in the"), H(nm)], [N("Only"), H(places_t), N("in"), H(nm)], [N("Only"), H(places_t), N("Available")]),
       ([N("For"), H(who_t or ("Young Professionals" if pro else "Applicants")), N("Worldwide")] if world else [N("For"), H(who_t or ages or "Applicants")],
        [N("For"), H(who_t or ages or "Applicants")]), c3(3))
    hk("question", "q1", place and st,
       ([N("Want to Study in"), H(place + "?")],),
       G2() if ben else ([N("Apply to"), H(nmx or place), N("This Year")], [N("Apply to"), H(nmx or place)]), c3(4))
    hk("question", "q2", lvl and place and st,
       ([N("Planning Your"), H(lvl), N("Abroad?")], [N("Planning Your"), H(lvl_s), N("Abroad?")], [N("Planning Your"), H(lvl_s + "?")]),
       ([N("Do It in"), H(place), N("With"), H(ben)], [N("Do It in"), H(place), N("With Support")], [N("Do It in"), H(place), N("This Year")]) if ben
       else ([N("Do It in"), H(place), N("at"), H(nmx)], [N("Do It in"), H(place), N("This Year")]), c3(5))
    hk("question", "q3", pro and nm,
       ([N("Are You an"), H("Ambitious Professional?")],),
       ([H(nm), N("Wants You to Apply")], [H(nm), N("Wants You")]), c3(6))
    hk("dream", "d1", place and lvl and st,
       ([N("Picture Yourself Studying in"), H(place)], [N("Picture Yourself in"), H(place)]),
       ([N("Your"), H(lvl), N("With"), H(ben)], [N("Your"), H(lvl_s), N("With"), H(ben)], [N("With"), H(ben), N("If Selected")], [N("With"), H(ben)]) if ben
       else ([N("Your"), H(lvl), N("at"), H(nmx)], [N("Your"), H(lvl_s), N("Starts Here")]), c3(7))
    hk("dream", "d2", cities and nm,
       ([N("Your Next Stop:"), H(cities)], [N("Next Stop:"), H(cities)]),
       ([N("With the"), H(nm), N(kn)], [N("With the"), H(nm)]), c3(8))
    hk("objection", "x1", tuition and not pct and nmx and not is_country,
       ([N("Can't Afford"), H("Tuition"), N("Abroad?")],),
       ([H(nmx), N("Covers Your"), H("Tuition Fees")], [H(nmx), N("Covers Your"), H("Tuition")], [N("This"), H(kind_t), N("Covers It")]), c3(9))
    hk("objection", "x2", pct and nmx,
       ([N("Is Tuition"), H("Too Expensive"), N("for You?")], [N("Is Tuition"), H("Too Expensive?")]), G2(), c3(10))
    hk("objection", "x3", (stipend or amt) and nmx and st,
       ([N("Worried About"), H("Living Costs"), N("Abroad?")], [N("Worried About"), H("Living Costs?")]),
       ([H(nmx), N("Pays You"), H(amt or "a Monthly Stipend")], [N("They Pay You"), H(amt or "a Monthly Stipend")], [N("Get"), H(amt or "a Monthly Stipend")]), c3(11))
    hk("objection", "x4", intl and nmx and not course and not is_country,
       ([N("Not a Local Student?"), H("No Problem")], [N("Not a Local?"), H("No Problem at All")]),
       ([H(nmx), N("Welcomes"), H("International Students")], [H(nmx), N("Welcomes"), H("Foreigners")], [N("Foreigners Are"), H("Welcome to Apply")]), c3(12))
    hk("objection", "x5", world and nm,
       ([H("Any Nationality"), N("Can Apply for")],),
       ([N("the"), H(nm), N(kn)], [N("the"), H(nm)], [H(nmx), N("This Year")]), c3(13))
    hk("benefit", "b1", ben and place and st,
       ([N("Study"), H(lvl), N("in"), H(place)], [N("Study"), H(lvl_s), N("in"), H(place)], [N("Go Study in"), H(place), N("This Year")], [N("Study in"), H(place)]),
       ([N("With"), H(ben), N("at"), H(nmx)], [N("With"), H(ben), N("Included")], [N("With"), H(ben), N("If Selected")], [N("With"), H(ben)]), c3(14))
    hk("benefit", "b2", _bl0 and nm and not re.search(r"(?i)basis|access|eligib|merit|length|duration|validity|time|period|who|how", _bl0),
       ([H(_bl0), N("and More From")],),
       ([N("the"), H(nm), N(f"({yrs})")] if yrs else [N("the"), H(nm), N(kn)], [N("the"), H(nm)]), c3(15))
    hk("benefit", "b3", ben and nmx and (lvs or who_t),
       ([N("Get"), H(ben), N("This Year")], [N("Get"), H(ben)]),
       ([N("at"), H(nmx), N("for"), H(lvs or who_t)], [N("at"), H(nmx), N("for"), H(lvs_s or who_t)], [N("at"), H(nmx)]), c3(16))
    hk("who", "w1", (who_t or lvs) and nmx and ben,
       ([N("Calling All"), H(who_t or lvs)], [N("Calling All"), H(lvs_s or who_t)]),
       ([H(nmx), N("Offers"), H(ben)], [N("Get"), H(ben), N("If Selected")], [N("Get"), H(ben)]), c3(17))
    hk("who", "w2", lvs and place and st,
       ([H(lvs), N("Wanted in"), H(place)], [H(lvs_s), N("Wanted in"), H(place)], [N("Students Wanted in"), H(place)]),
       ([N("For a"), H(kind_t), N("at"), H(nmx)], [N("Apply for This"), H(kind_t), N("Today")]) if nmx and not is_country
       else ([N("Apply for This"), H(kind_t), N("Today")],), c3(18))
    hk("urgent", "u1", urgent_ok and days is not None and 0 < days <= 60 and nmx,
       ([N("Only"), H(f"{days} Days Left"), N("to Apply")] if (days or 0) > 1 else [H("Last Day"), N("to Apply")],),
       ([N("for the"), H(nmx), N(kind_t)] if kind_t.lower() not in nmx.lower() else [N("for the"), H(nmx)], [N("for the"), H(nmx)]),
       ([N("Get"), H(ben), N("If Selected")], [N("Get"), H(ben)]) if ben else ([N("Applications Close"), H(dshort)],))
    hk("urgent", "u2", urgent_ok and ben and nmx and dshort,
       ([N("Closing Soon:"), H(nmx), N(kind_t)], [N("Closing Soon:"), H(nmx)]),
       ([N("Get"), H(ben), N("If Selected")], [N("Get"), H(ben)]),
       ([N("Apply Before the"), H(dshort), N("Deadline")],))
    cert = "certific" in (tl + " " + " ".join(f.get("Benefits", []))).lower()
    if clead and (clead.lower() in COUNTRY_THEME or clead in CITIES):
        clead = ""  # "Dubai Teach It" -> a place is not a teacher
    hk("course", "c1", course and subj and cert,
       ([N("Learn"), H(subj), N("Online From Home")], [N("Learn"), H(subj), N("Online")]),
       ([N("With a"), H("Certificate"), N("at No Cost")], [H("Certificate Included"), N("at No Cost")]),
       ([N("Courses From"), H(clead)], [N("Start"), H("Anytime You Want")]) if clead else ([N("Start"), H("Anytime You Want")],))
    hk("course", "c2", course and subj and clead and cert,
       ([N("Stop Paying for"), H(subj + " Courses")], [N("Stop Paying for"), H(subj)]),
       ([H(clead), N("Teach It Online")], [H(clead), N("Teach It")]),
       ([H("Certificate Included"), N("at No Cost")],))
    hk("course", "c3", course and subj and cert,
       ([N("Want to Learn"), H(subj), N("This Year?")], [N("Want to Learn"), H(subj + "?")]),
       ([N("Start Online at"), H("No Cost"), N("Today")], [N("Start Online at"), H("No Cost")]),
       ([N("And Get a"), H("Certificate"), N("When Done")], [N("And Get a"), H("Certificate")]))
    hk("course", "c4", course and subj and cert,
       ([N("Beginner?"), H(subj), N("Is Easier Than")], ),
       ([N("You Think:"), H("Learn It Online")],),
       ([N("At"), H("No Cost"), N("With a Certificate")], [N("At"), H("No Cost")]))
    HK = [h for h in HK if all(L and any(hh for _t, hh in L) for L in h[2])
          and all(t.strip() and t.strip() not in ("?", "for", "of") for L in h[2] for t, _ in L)]
    # weak lines he rejected (30 Dec): never used again
    HK = [h for h in HK if h[1] not in ("b2", "n2", "x5", "w2", "q4", "d2", "g2", "g3", "g4", "g5", "g6")]
    HK = [h for h in HK if not re.search(r"If Selected|Apply for This|Now Accepting|and More From|Can Apply for$",
                                          " | ".join(" ".join(t for t, _ in L) for L in h[2]))]
    if is_list_article(f) or (_host_list(f) and not course):
        HK = []  # lists / several universities: no single institution to name
    if is_country and not gov:
        # "Australia Offers / Accepts" is wrong when a university, not the
        # country, gives the award
        HK = [h for h in HK if not any(L[0][0] == name and len(L) > 1 for L in h[2])]
    _multi = bool(_host_list(f))
    if _multi:
        _bad = {w for w in (lead, p.get("country", "")) if w}
        _has = lambda x: any(b in " ".join(t for t, _h in x[1]) for b in _bad)
        O[:] = [x for x in O if not _has(x)] or O
        M[:] = [x for x in M if not _has(x)] or M
        E[:] = [x for x in E if not _has(x)] or E
    if os.environ.get("PHOTO_DEBUG"):
        for h in HK:
            print("HK", h[0], h[1], [" ".join(t for t, _ in L) for L in h[2]],
                  [fits(L) for L in h[2]], [round(line_px(L) / MAX_W, 2) for L in h[2]])
    if nonstudy:
        HK = [h for h in HK if not re.search(r"\bStudy", " ".join(t for L in h[2] for t, _ in L))]
    def _okhk(h, strict):
        lines = h[2]
        if not all(fits(L) for L in lines):
            return None
        px = [line_px(L) for L in lines]
        # Khalid: all 3 lines must be full lines, never short ones
        if min(px) < (0.68 if strict else 0.58) * MAX_W:
            return None
        w = [words(L) for L in lines]
        if (w[0] & w[1]) or (w[1] & w[2]) or (w[0] & w[2]):
            return None
        avail = [slots(L) for L in lines]
        pats = [pt for pt in PATTERNS if all(c in av for c, av in zip(pt, avail))]
        if strict:
            pats = [pt for pt in pats if pt != last_pat] or pats
        elif not pats:
            pats = ["".join(sorted(av)[0] for av in avail)]  # any one box per line
        return (pats, avail) if pats else None
    for strict in (True, False):
        pool = [(h, _okhk(h, strict)) for h in HK if h[0] not in last_fams and h[1] != lp[2]]
        if strict is False and not [x for x in pool if _okhk(x[0], False)]:
            pool = [(h, _okhk(h, False)) for h in HK if h[1] != lp[2]]
        pool = [(h, r) for h, r in pool if r]
        if pool:
            fams = sorted({h[0] for h, _r in pool})
            fam = rnd.choice(fams)  # style first, so every style gets its turn
            (fam, tid, lines), (pats, avail) = rnd.choice([x for x in pool if x[0][0] == fam])
            pat = sorted(pats, key=lambda pt: (pt == last_pat, len(set(pt)) < 3, rnd.random()))[0]
            final = [[(t, i == a[c]) for i, (t, _h) in enumerate(L)] for L, c, a in zip(lines, pat, avail)]
            prev = lp[1] if lp[1] in _fams else ""
            mem = f"{pat}:{fam}:{tid}" + (f":{prev}" if prev else "")
            print(f"photo hook: style {fam}/{tid} ({len(pool)} styled options, {len(fams)} styles) memory={mem}")
            return final, mem
    if not urgent_ok:
        _nd = [x for x in E if not re.search(r"\d{1,2} [A-Z][a-z]{2}|Days|Weeks|Deadline|Apply by|Closes",
                                              " ".join(t for t, _h in x[1]))]
        if _nd:
            E[:] = _nd
    cands = []
    for rule in ((0.68, 0.62, False), (0.6, 0.55, False), (0.6, 0.55, True), (0.5, 0.45, True), (0.38, 0.3, True)):
        cands = collect(*rule)
        if cands:
            break
    if not cands:
        # last resort, never fail: name / one fact / status, verified only
        _nm = re.sub(r"\s+20\d\d\b.*$", "", html.unescape(f["Title"])).strip()
        _w = _nm.split()
        while len(_w) > 2 and not fits([("x", False), (" ".join(_w), True)]):
            _w = _w[:-1]
        _fact = (ben if 'ben' in dir() and ben else "") or (p["benefit"] if p["verb"] in ("Pays", "Awards") else "") \
            or (who_t if 'who_t' in dir() and who_t else "") or kind_t
        _end = [N("Apply by"), H(dshort)] if dshort and urgent_ok else [H("Applications Open")] if is_open else [H(kind_t)]
        lines = [[N("New:"), H(" ".join(_w))], [H(_fact)] if _fact != kind_t else [N("A"), H(kind_t)], _end]
        if all(fits(L) for L in lines):
            avail = [slots(L) for L in lines]
            pat = "".join(sorted(a)[0] for a in avail)
            final = [[(t, i == a[c]) for i, (t, _h) in enumerate(L)] for L, c, a in zip(lines, pat, avail)]
            print("photo hook: last-resort hook (few facts in this post)")
            return final, f"{pat}:last:r1"
        return None, ""
    # random among the fuller half, so every post gets a new hook
    cands.sort(key=lambda c: -c[0])
    pool = cands[:max(12, len(cands) // 2)]
    _q, oid, mid, eid, lines, pats, avail = rnd.choice(pool)
    pat = sorted(pats, key=lambda pt: (len(set(pt)) < 3, rnd.random()))[0]
    final = [[(t, i == a[c]) for i, (t, _h) in enumerate(L)] for L, c, a in zip(lines, pat, avail)]
    print(f"photo hook: {len(cands)} possible hooks for this post; picked {oid}/{mid}/{eid} memory={pat}:{eid}:{oid}:{mid}")
    return final, f"{pat}:{eid}:{oid}:{mid}"

def _no_free(text):
    t = re.sub(r"(?i)\bfree of charge\b", "at no cost", text)
    t = re.sub(r"(?i)\bfree(?:\s+online)?\s+(course|courses|certificate|certification|lessons?)\b",
               lambda m: "no-cost " + m.group(1).lower(), t)
    t = re.sub(r"(?i)\btuition[- ]free\b", "tuition-covered", t)
    t = re.sub(r"(?i)\bfree\s+(tuition)\b", r"\1 covered", t)
    t = re.sub(r"(?i)\bfree,\s*", "", t)
    t = re.sub(r"(?i)\bfree\s+", "", t)
    t = re.sub(r"(?i)\bfree\b", "no-cost", t)
    return re.sub(r"\s{2,}", " ", t).strip()

def caption_photo(f, keyword):
    """Khalid's photo-poster caption format (26 Dec 2026), Opportunities
    Arena disclaimer, no 'Free', 2-3 emojis (flag + link)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from render_visual import FLAGS
    country = country_of(f)
    code = (FLAGS.get((country or "").lower()) or ("",))[0]
    flag = "".join(chr(0x1F1E6 + ord(c) - 65) for c in code.upper()) if len(code) == 2 else "🌍"
    p = f.get("_photo_parts") or _photo_parts(f)
    name = _no_free(_caption_text(f["Title"], 120))
    tag = ("Paid Stipend" if p["stipend"] else "Prize Award" if _is_award(f) else
           "With Certificate" if is_course_list(f) else
           "Tuition Covered" if "Tuition" in p["benefit"] else "Funded")
    org = re.split(r",\s+|\s+(?:with|managed by|run by)\b", f.get("Host") or "")[0].strip(" .") \
        or _caption_org(f)
    summary = _no_free(_news_sentence(" ".join(f.get("IntroParas", [])[1:2]) or f.get("Intro", ""), 170))
    level = _no_free(_caption_text(f.get("Level", "") or "See official page", 160))
    _fund = _caption_funding(f).split("Not covered:")[0].strip().rstrip(".")
    _heads = [re.split(r"(?<=[.!?])\s", b.partition(":")[2].strip())[0].rstrip(".")
              for b in f.get("Benefits", []) if b.lower().startswith("not cov")]
    _heads = [h[0].lower() + h[1:] if h[:2] != h[:2].upper() else h for h in _heads if h][:4]
    funding = _no_free(_fund)
    funding = (funding[:1].upper() + funding[1:] + ". Not covered: " +
               (", ".join(_heads) if _heads else "not stated") + ".")
    elig = _no_free(_caption_text(f.get("Who can apply", "") or "", 180))
    deadline = _caption_deadline(f)
    link = "https://insurab.com" + (re.sub(r"^https?://[^/]+", "", URL or "").rstrip("/") or "")
    cslug = re.sub(r"[^a-z0-9]", "", (re.sub(r"^the\s+", "", _country_display(country) if country else "",
                                             flags=re.I)).lower())
    _acr = re.search(r"\(([A-Z]{2,8})\)", org)
    oslug = (_acr.group(1).lower() if _acr else
             re.sub(r"[^a-z0-9]", "", " ".join(org.split()[:2]).lower()))[:20]
    year = next(iter(re.findall(r"\b20\d\d\b", f["Title"])), "")
    tags = ["#scholarships", f"#{cslug}" if cslug else "", "#studyabroad", "#fundedprograms",
            f"#{oslug}" if oslug else "", "#internationalstudents", "#opportunities",
            f"#{year}" if year else ""]
    if org.lower().startswith("the "):
        tags[4] = ""
    if is_course_list(f):
        tags[0], tags[2], tags[3] = "#onlinecourses", "#upskill", "#certificate"
    tags = " ".join(dict.fromkeys(t for t in tags if t and not _FREE.search(t)))
    org = _no_free(org)
    # Short photo caption (Khalid 30 Dec): not the long Insurab format.
    # Hook line, one sentence, 3 short facts (the table poster's verified
    # one-line rows), link, one-line disclaimer, 5 tags.
    try:
        _rows = build_table_content(f)[0]["table"]["rows"]
    except Exception:
        _rows = []
    _skip = ("Host", "Status", "Location", "How to Apply", "Deadline", "Tuition", "Organization", "Organiser")
    _ico = {"Level": "🎓", "Funding": "💰", "Stipend": "💰", "Benefits": "💰", "Open To": "👥",
            "Who": "👥", "Eligibility": "👥", "Duration": "⏳", "Provider": "🏛", "Courses": "📚"}
    facts = [f"{_ico.get(l, '✅')} {l}: {_no_free(v)}" for l, v in _rows if l not in _skip and v][:3]
    dl_s = re.split(r"\s*\(", deadline)[0].strip()
    if dl_s and not re.search(r"(?i)none|not stated|no deadline", dl_s):
        facts.append(f"📅 Deadline: {dl_s}")
    sent = re.split(r"(?<=[.!?])\s", summary.replace("…", "").strip())[0].strip()
    if len(sent) > 150:
        cut = max(sent.rfind(", ", 0, 150), sent.rfind(" for ", 0, 150), sent.rfind(" who ", 0, 150))
        sent = (sent[:cut].rstrip(",") + ".") if cut > 60 else ""
    tags5 = " ".join(tags.split()[:5])
    lines = [f"{flag} {name} | {tag}", sent, "\n".join(facts),
             f"🔗 Link in Bio or visit: {link}",
             (f"Source: {org}. Opportunities Arena is not affiliated. Official terms apply."
              if org and not org.lower().startswith("the ") else
              "Opportunities Arena is not affiliated with the provider. Official terms apply."),
             tags5]
    lines = [x for x in lines if x]
    return "\n\n".join(lines)

def caption_carousel(f, keyword):
    """Short /carousel caption (Khalid 30 Dec 2026): the /photo caption
    format plus the Comment KEYWORD line the last slide promises."""
    cap = caption_photo(f, keyword)
    parts = cap.split("\n\n")
    i = next((k for k, x in enumerate(parts) if x.startswith("🔗 ")), len(parts) - 2)
    parts.insert(i + 1, f"Comment {keyword.upper()} and we will send you the link. 📩")
    if nomination_date(f):
        nom = nomination_date(f).strftime("%d %b %Y").lstrip("0")
        if nom not in "\n\n".join(parts):
            parts = [x.replace("\n📅 Deadline:", f"\n🗳 Nomination: {nom}\n📅 Deadline:") if "📅 Deadline:" in x else x
                     for x in parts]
            if nom not in "\n\n".join(parts):
                parts.insert(min(3, len(parts)), f"🗳 Nomination: {nom}")
    if is_course_list(f) and "," in (f.get("Host") or ""):
        # several providers: never credit only the first one
        parts = [re.sub(r"^Source: [^.]+\. ", "Source: the course providers. ", x) for x in parts]
    out = []
    for k, x in enumerate(parts):
        bad = any(validate_line(l, 420) for l in x.splitlines() if l.strip()) \
            or re.search(r"\b(?:articles?|guides?)\b", x, re.I)
        if bad and x.startswith("Source: "):
            out.append("Opportunities Arena is not affiliated with the provider. Official terms apply.")
        elif bad and k == 1:
            continue  # summary sentence cut or about the post itself: drop it
        else:
            out.append(x)
    return "\n\n".join(out)

def _caption_short_ok(cap, keyword):
    parts = (cap or "").split("\n\n")
    return (len(parts) >= 5 and " | " in parts[0]
            and any(p.startswith("🔗 Link in Bio or visit: https://insurab.com") for p in parts)
            and any(p == f"Comment {keyword.upper()} and we will send you the link. 📩" for p in parts)
            and "not affiliated" in parts[-2] and parts[-1].startswith("#")
            and len(parts[-1].split()) <= 5
            and not _FREE.search("\n".join(l for l in cap.splitlines() if "https://" not in l))
            and not re.search(r"\b(?:articles?|guides?)\b", cap, re.I)
            and "\n\n\n" not in cap)

def _photo_status(f):
    days = days_left(f)
    dl = _caption_deadline(f)
    if days is not None and days < 0:
        st = "Closed"
    elif days is not None and days <= 14:
        st = "Closing soon"
    else:
        st = "Open"
    official = "not checked"
    html_src = f.get("_html", "")
    for m in re.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', html_src, re.I | re.S):
        href, txt = m.group(1), re.sub(r"<[^>]+>", "", m.group(2))
        if "insurab.com" in href or not re.search(r"official|apply|website|portal|programme|program", txt, re.I):
            continue
        try:
            r = urllib.request.urlopen(urllib.request.Request(href, headers={
                "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120"}), timeout=12)
            official = f"official page opened ({urllib.parse.urlparse(href).netloc}, HTTP {r.status})"
        except Exception as e:
            official = f"official page could not be read ({urllib.parse.urlparse(href).netloc})"
        break
    return st, (f"Status: {st}, as of {today_dubai().strftime('%d %b %Y')} (Dubai). Deadline: {dl}. "
                f"Source: insurab.com post; {official}.")

def _last_hook():
    if os.environ.get("LAST_HOOK") is not None:  # offline tests
        return os.environ["LAST_HOOK"]
    try:
        req = urllib.request.Request(os.environ["WORKER_URL"].rstrip("/") + "/last-hook",
                                     headers={"x-callback-secret": os.environ["CALLBACK_SECRET"],
                                              "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120"})
        with urllib.request.urlopen(req, timeout=10) as r:
            v = r.read().decode().strip()
        return v if re.fullmatch(r"[SME]{3}(:[A-Za-z0-9]{1,12}){1,3}", v) else ""
    except Exception:
        return ""

def _photo_file(outdir):
    if os.environ.get("PHOTO_PATH"):
        return os.environ["PHOTO_PATH"]
    req = urllib.request.Request(
        os.environ["WORKER_URL"].rstrip("/") + f"/photo-src/{JOB}",
        headers={"x-callback-secret": os.environ["CALLBACK_SECRET"],
                 "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120"})
    data = urllib.request.urlopen(req, timeout=30).read()
    path = os.path.join(outdir, "photo-src.jpg")
    with open(path, "wb") as fh:
        fh.write(data)
    return path

def qa_checklist_photo(content, f):
    checks = []
    add = lambda n, ok, d="": checks.append((n, bool(ok), d))
    lines = content["lines"]
    text = " ".join(t for L in lines for t, _h in L)
    add("photo: hook written (3 lines)", lines and len(lines) == 3, str(lines))
    cap_nolink = re.sub(r"https?://\S+", "", content["caption"])
    add("photo: no word 'Free' on poster or caption",
        not _FREE.search(text) and not _FREE.search(cap_nolink),
        str([l for l in cap_nolink.splitlines() if _FREE.search(l)] + _FREE.findall(text)))
    add("photo: max ~40 chars per line",
        all(len(" ".join(t for t, _h in L)) <= 41 for L in lines),
        str([len(" ".join(t for t, _h in L)) for L in lines]))
    add("photo: 'Will Pay You' only with a real stipend",
        "Will Pay You " not in text + " " or f.get("_photo_parts", {}).get("stipend"), text)
    add("photo: 'Fully Funded' only when the post says so",
        not _ff(text + " " + content["caption"])
        or _ff(f["Title"] + " " + f.get("Intro", "") + " ".join(f.get("Benefits", []))))
    money = r"(?:[€$£¥]|\b(?:CNY|RMB|HUF|JPY|KRW|USD|EUR|GBP|AED|QAR|SAR|CHF|SEK|S\$))\s?\d[\d,]*"
    norm = lambda x: re.sub(r"\s", "", x).rstrip(",")
    src = " ".join([f.get("Title", ""), f.get("TitleTail", ""), f.get("Intro", ""),
                    f.get("What it covers", "")] + f.get("Benefits", []) + f.get("IntroParas", []))
    stated = {norm(x) for x in re.findall(money, src)}
    wrong = [norm(x) for x in re.findall(money, text) if norm(x) not in stated]
    add("photo: every amount matches the post", not wrong, ", ".join(wrong))
    add("photo: no link on poster", not re.search(r"https?://|www\.|\.com\b", text), text)
    add("photo: visual QA (size, margins, centred, 1-2 boxes per line, gradient)",
        f.get("_rendered") and not f.get("_visual_qa"), str(f.get("_visual_qa")))
    add("photo: box positions differ from the last post",
        content.get("pattern", "")[:3] != (content.get("last") or "")[:3], content.get("pattern"))
    return checks

def render_photo(f, outdir="out"):
    f["_style"] = "photo"
    os.makedirs(outdir, exist_ok=True)
    st, note = _photo_status(f)
    print(note)
    if st == "Closed":
        raise SystemExit("Closed: " + note)
    f["_photo_parts"] = _photo_parts(f)
    last = _last_hook()
    lines, pattern = build_photo_hook(f, last)
    if not lines:
        raise SystemExit("photo QA FAILED: no 3-line hook fits 32 chars/line with these facts")
    photo = _photo_file(outdir)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from render_photo_hook import render_photo_poster
    slug = re.sub(r"[^a-z0-9]+", "-", f["Title"].lower()).strip("-")[:60] or "poster"
    out_png = os.path.join(outdir, slug + ".png")
    f["_visual_qa"] = render_photo_poster(photo, lines, out_png)
    f["_rendered"] = True
    keyword = keyword_for(f)
    content = {"style": "photo", "lines": lines, "pattern": pattern, "last": last,
               "keyword": keyword, "note": note, "caption": caption_photo(f, keyword)}
    f["_photo_content"] = content
    f["_graphic"] = "photo"
    with open(os.path.join(outdir, "content.json"), "w") as fh:
        json.dump(content, fh, ensure_ascii=False, indent=1)
    checks = qa_checklist_photo(content, f)
    report = "\n".join(f"{'PASS' if ok else 'FAIL'} {n}" + (f" :: {d}" if d and not ok else "")
                       for n, ok, d in checks)
    print(report)
    with open(os.path.join(outdir, "slide-text.txt"), "w") as fh:
        fh.write(note + "\n" + "\n".join(" ".join(f"[{t}]" if h else t for t, h in L)
                                         for L in lines) + "\n\n" + report + "\n")
    return [out_png], content, keyword


def slide_text_dump(content):
    if content.get("style") == "news":
        return news_text_dump(content)
    if content.get("style") == "table":
        t = content["table"]
        lines = ["--- table poster ---",
                 "TAG: " + " / ".join(t["tag"]),
                 "ORG: " + t["org_name"],
                 "REDLINE: " + t["redline"],
                 "TITLE: " + " / ".join(t["title_lines"])]
        lines += [f"{k}: {v}" for k, v in t["rows"]]
        lines += ["FOOTER: " + t["footer"],
                  f"CTA: comment {content['keyword'].upper()} / {CTA_TEXT}",
                  "FOOTER URL: https://insurab.com"]
        return "\n".join(lines)
    lines = []
    for i, s in enumerate(content["slides"], 1):
        lines.append(f"--- slide {i} ({s.get('kind') or s['type']}) "
                     f"tag={s.get('tag','')} ---")
        if s["type"] == "hook" and s.get("hook"):
            lines.append("HOOK: " + s["hook"]["text"].replace("[[", "*").replace("]]", "*"))
            lines.append("SUB: " + s.get("sub", ""))
            lines.append(f"BIG: {s['big']['value']} {s['big']['label']}")
            if s.get("warning"):
                lines.append("WARNING: " + html.unescape(s["warning"]))
        for r in s.get("rows", []):
            lines.append(f"{r.get('n','')} {html.unescape(r.get('b',''))}"
                         + (f" — {html.unescape(r['s'])}" if r.get("s") else ""))
        if s.get("warning") and s["type"] == "dates":
            lines.append("WARNING: " + html.unescape(s["warning"]))
        if s.get("save"):
            lines.append("SAVE: " + s["save"])
        if s.get("documents"):
            lines.append("DOCUMENTS: " + ", ".join(s["documents"]))
        if s["type"] == "cta":
            lines.append(f"CTA: {s.get('cta_eyebrow', CTA_EYEBROW)} / "
                         f"comment {s['keyword'].upper()} / "
                         f"{s.get('cta_text', CTA_TEXT)}")
            lines.append("PATH: insurab.com" + s.get("path", ""))
    return "\n".join(lines)

FILLER = re.compile(r"check the guide|see the full guide for the exact|"
                    r"check the full guide before you apply", re.I)

def validate_content(content):
    if content.get("style") == "news":
        return validate_news(content)
    if content.get("style") == "table":
        issues = []
        t = content.get("table") or {}
        rows = t.get("rows", [])
        if len(content.get("slides", [])) != 1:
            issues.append("table: must be exactly 1 poster")
        if not 5 <= len(rows) <= 7:
            issues.append(f"table: {len(rows)} rows (need 5-7)")
        if not rows or rows[-1][0] != "Deadline":
            issues.append("table: Deadline row must be last")
        if content.get("keyword", "").lower() in GENERIC_KW:
            issues.append(f"generic keyword: {content.get('keyword')!r}")
        if content.get("keyword", "") != content.get("keyword", "").upper():
            issues.append("keyword not uppercase")
        if not content.get("path") or content["path"] == "/":
            issues.append("table: exact path missing")
        texts = [("tag", " ".join(t.get("tag", []))),
                 ("org", t.get("org_name", "")),
                 ("redline", t.get("redline", "")),
                 ("footer", t.get("footer", "")),
                 ("path", "https://insurab.com")]
        texts += [("title", x) for x in t.get("title_lines", [])]
        _tl = t.get("title_lines", [])
        if not 1 <= len(_tl) <= 3 or any(len(x) > 38 for x in _tl):
            issues.append(f"table title lines overflow risk: {_tl!r}")
        for label, value in rows:
            texts += [("row label", label), ("row value", value)]
            if len(value) > 46:
                issues.append(f"table row too long (would wrap): {value!r}")
        for where, txt in texts:
            if where == "row label":
                if txt not in ("Host", "Organization", "Level", "Mode",
                               "Location", "Tuition", "Stipend",
                               "Allowance", "Housing", "Duration",
                               "Also Covers", "Open To", "Cost",
                               "Funding", "Certificate", "Benefits",
                               "How to Apply", "Status", "Deadline",
                               "Age", "Prize", "Finalists", "Experience"):
                    issues.append(f"table row label not standard: {txt!r}")
                continue
            if txt and FILLER.search(txt):
                issues.append(f"table {where}: filler: {txt!r}")
            if txt and re.search(r"\barticles?\b|\bguide\b", txt, re.I) \
                    and where in ("footer", "redline"):
                issues.append(f"table {where}: guide/article word: {txt!r}")
            if txt and where != "title" and validate_line(txt, 110):
                issues.append(f"table {where}: {validate_line(txt, 110)}: {txt!r}")
        return issues
    issues = []
    if len(content["slides"]) != 5:
        issues.append(f"slide count {len(content['slides'])} != 5")
    slides = content["slides"]
    if slides:
        hook = (slides[0].get("hook") or {}).get("text", "")
        if not hook:
            issues.append("slide 1: missing hook (programme-title fallback)")
        if re.search(r"\bprogramme\b", hook, re.I) and \
                "programme" not in html.unescape(slides[0].get("pill", "")).lower():
            issues.append(f"slide 1: generic programme hook: {hook!r}")
        date = html.unescape(slides[0].get("date", ""))
        if len(date) > 20 or date.lower().startswith("none"):
            issues.append(f"slide 1: cover date/blob text overflow: {date!r}")
        big = slides[0].get("big") or {}
        if len(str(big.get("value", ""))) > 12 or len(str(big.get("label", ""))) > 28:
            issues.append(f"slide 1: blob/sticker text overflow: {big!r}")
    if content.get("keyword", "").lower() in GENERIC_KW:
        issues.append(f"generic keyword: {content.get('keyword')!r}")
    if content.get("keyword", "") != content.get("keyword", "").upper():
        issues.append(f"keyword not uppercase: {content.get('keyword')!r}")
    _cta = next((x for x in slides if x.get("type") == "cta"), {})
    if _cta:
        if _cta.get("keyword", "").lower() in GENERIC_KW:
            issues.append(f"generic CTA keyword: {_cta.get('keyword')!r}")
        if (_cta.get("cta_eyebrow"), _cta.get("cta_heading"),
                _cta.get("cta_text")) != (CTA_EYEBROW, CTA_HEADING, CTA_TEXT):
            issues.append(f"CTA wording not professional: {_cta!r}")
        if re.search(r"\bguide\b", " ".join(str(_cta.get(k, "")) for k in
                     ("cta_eyebrow", "cta_heading", "cta_text")), re.I):
            issues.append(f"guide word in CTA: {_cta!r}")
    for idx, minimum in ((1, 2), (2, 2), (3, 1)):
        if len(slides) > idx and len(slides[idx].get("rows", [])) < minimum:
            issues.append(f"slide {idx + 1}: only "
                          f"{len(slides[idx].get('rows', []))} real rows "
                          f"(need {minimum}, filler not allowed)")
    if len(slides) > 2:
        for d in slides[2].get("documents", []):
            if not _is_real_doc_chip(d):
                issues.append(f"slide 3: fake document chip: {d!r}")
    for i, s in enumerate(content["slides"], 1):
        texts = []  # (where, line) — EVERY displayed line is validated
        if s.get("hook"):
            texts += [("hook", s["hook"]["text"].replace("[[", "").replace("]]", "")),
                      ("sub", html.unescape(s.get("sub", "")))]
        for key in ("warning", "pill", "date", "save", "tag", "plain",
                    "accent"):
            if s.get(key):
                texts.append((key, html.unescape(s[key])))
        if s.get("big"):
            texts += [("big value", str(s["big"].get("value", ""))),
                      ("big label", str(s["big"].get("label", "")))]
        for d in s.get("documents", []):
            texts.append(("document chip", d))
        if s["type"] == "cta":
            texts += [("keyword", s.get("keyword", "")),
                      ("cta eyebrow", s.get("cta_eyebrow", "")),
                      ("cta heading", s.get("cta_heading", "")),
                      ("cta text", s.get("cta_text", "")),
                      ("path", "insurab.com" + s.get("path", ""))]
        for r in s.get("rows", []):
            texts.append((f"row {r.get('n')} heading",
                          html.unescape(r.get("b", ""))))
            if r.get("s"):
                texts.append((f"row {r.get('n')} text",
                              html.unescape(r["s"])))
            if r.get("note"):
                texts.append((f"row {r.get('n')} note",
                              html.unescape(r["note"])))
        for where, t in texts:
            if t and FILLER.search(t):
                issues.append(f"slide {i} {where}: filler card: {t!r}")
            if t and re.search(r"\barticles?\b", t, re.I):
                issues.append(f"slide {i} {where}: article word: {t!r}")
            if t and re.search(r"comment this|i.ll dm|dm you", t, re.I):
                issues.append(f"slide {i} {where}: unprofessional CTA: {t!r}")
            if t and validate_line(t, 110):
                issues.append(f"slide {i} {where}: "
                              f"{validate_line(t, 110)}: {t!r}")
        if s["type"] == "rows" and not s.get("rows"):
            issues.append(f"slide {i}: empty rows")
        _heading = re.sub(r"[^a-z0-9 ]", "", (html.unescape(s.get("plain","")) + " " + html.unescape(s.get("accent",""))).lower()).strip()
        _seen = set()
        for r in s.get("rows", []):
            _hb = re.sub(r"[^a-z0-9 ]", "", html.unescape(r.get("b","")).lower()).strip()
            if _hb and (_hb == _heading or _hb in _seen):
                issues.append(f"slide {i}: duplicate heading: {r.get('b')!r}")
            _seen.add(_hb)
        _sub = html.unescape(s.get("sub", ""))
        if _sub and re.search(r"[.!?]\s+[a-z]", _sub):
            issues.append(f"slide {i}: sentence capitalization: {_sub!r}")
        for r in s.get("rows", []):
            if s["type"] == "rows" and not html.unescape(r.get("s", "")).strip():
                issues.append(f"slide {i} row {r.get('n')}: empty description card")
    return issues


def qa_checklist_table(content, f=None):
    """QA gate for /table: FAIL blocks the preview (see main)."""
    t = content["table"]
    rows = t["rows"]
    dump = slide_text_dump(content)
    checks = []
    def add(name, ok, detail=""):
        checks.append((name, bool(ok), detail))
    add("table: exactly 1 poster", len(content["slides"]) == 1)
    _issues = validate_content(content)
    if f:
        for line in caption(f, content["keyword"]).splitlines():
            if line.strip() and validate_line(line, 420):
                _issues.append(f"caption: {validate_line(line, 420)}: {line!r}")
            if re.search(r"\barticles?\b|comment this|i.ll dm|full guide",
                         line, re.I):
                _issues.append(f"caption: article/guide/unprofessional: {line!r}")
    add("table: no truncated/duplicated/hedged/filler lines",
        not _issues, "; ".join(_issues))
    if f:
        money = r"(?:[€$£¥]|\b(?:CNY|RMB|HUF|JPY|KRW|USD|EUR|GBP|AED|QAR|SAR))\s?\d[\d,]*"
        norm = lambda x: re.sub(r"\s", "", x).rstrip(",")
        source = " ".join([f.get("Title", ""), f.get("TitleTail", ""),
                           f.get("Intro", ""), f.get("What it covers", "")]
                          + f.get("Benefits", []) + f.get("Eligibility", [])
                          + [f"{a} {b}" for a, b in f.get("Dates", [])]
                          + [str(it) for it in f.get("ListItems", [])]
                          + f.get("IntroParas", []))
        stated = {norm(x) for x in re.findall(money, source)}
        wrong = [norm(x) for _k, v in rows for x in re.findall(money, v)
                 if norm(x) not in stated]
        add("table: every amount matches the article", not wrong, ", ".join(wrong))
    add("table: 5-7 rows, Deadline last (peach)",
        5 <= len(rows) <= 7 and rows[-1][0] == "Deadline", str(rows))
    add("table: row values short, one line, no wrap",
        all(len(v) <= 46 and "\n" not in v for _k, v in rows),
        str([v for _k, v in rows if len(v) > 46]))
    add("table: specific keyword (not generic/country)",
        content["keyword"].lower() not in GENERIC_KW
        and content["keyword"] == content["keyword"].upper(),
        content["keyword"])
    try:
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "render_table.py")).read()
    except Exception:
        src = ""
    # Footer = website URL only (Khalid 2026-12-21); exact article
    # link must stay in caption (checked below), not on poster.
    add("table: footer website URL only, no comment pill/full article link on poster",
        "FOOTER URL: https://insurab.com" in dump
        and ("insurab.com" + content.get("path", "")) not in dump
        and bool(content.get("path")) and content["path"] != "/"
        and ">https://insurab.com</span>" not in src  # via footer_url var
        and 'footer_url = "https://insurab.com"' in src
        and "insurab.com{esc(content['path'])}" not in src
        and "footer-not-website-url-only" in src and 'class="kw-pill"' not in src and ".kw-pill{" not in src
        and "comment-pill-on-poster" in src and "poster-not-full-fill" in src
        and "side-margin-cramped" in src and "spacing-cramped" in src
        and "org-card-clipped" in src and "org-card-not-centred" in src
        and "tag-overlaps-org-card" in src,
        content.get("path", ""))
    _blob = " ".join([f.get("Title", ""), f.get("Intro", "")]
                     + f.get("Benefits", [])).lower() if f else ""
    add("table: no fake fully-funded claim",
        not _ff(dump) or _ff(_blob), dump[:120])
    if f and is_list_article(f):
        add("table: deadline range matches list items",
            rows[-1][1] == list_range_display(f), rows[-1][1])
    elif f and _deadline_date(f):
        add("table: deadline date matches article",
            _deadline_date(f).strftime("%d %b %Y").lstrip("0") in rows[-1][1],
            rows[-1][1])
    if f and is_course_list(f):
        add("table: course deadline honest (no deadline, open now)",
            rows[-1][1] == "No deadline, open now"
            or (_deadline_date(f) is not None
                and _deadline_date(f).strftime("%d %b %Y").lstrip("0") in rows[-1][1]),
            rows[-1][1])
    try:
        src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "render_table.py")).read()
    except Exception:
        src = ""
    add("table: designed graphic related, no people/stock/building photos",
        "mini_graphic_html(kind" in src and "graphic_kind_for" in src
        and "fetch_real_photos" not in src and "treat_hero" not in src
        and 'class="photo' not in src
        and (not f or (f.get("_photo") is None and f.get("_photo_cta") is None
                       and (bool(f.get("_graphic")) or not f.get("_rendered")))),
        str((f or {}).get("_graphic")))
    add("table: NO handle, Insurab ICON only top-right hero row, "
        "no full logo text/stat badge, red decoration only",
        "@opportunities.arena" not in src and 'class="handle"' not in src
        and "insurab-icon.png" in src and "insurab-logo.png" not in src
        and "insurab-logo-white.png" not in src
        and 'class="logo-icon"' in src and "stat-badge" not in src
        and ".logo-icon{width:120px;height:120px" in src.replace(" ", "")
        and "justify-self:center" in src.replace(" ", "")
        and "justify-content:flex-start" in src.replace(" ", "") and "flex:1;display:flex" in src.replace(" ", "")
        and "vertical-space-unequal" in src
        and "justify-self:end" not in src.replace(" ", "")
        and src.find('class="tag"') < src.find('class="org-card"')
        < src.find('class="logo-icon"')
        and "background:none" in src.replace(" ", "")
        and ".redline{" in src.replace(" ", "") and "#b01820" in src
        and ".trow.deadline.tlabel{background:#fde0c4" in src.replace(" ", ""))
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from render_visual import contrast_ratio
        from render_table import TABLE_PALETTES, table_palette_for
        _pal = (f or {}).get("_palette_data") or table_palette_for(
            (f or {}).get("ArticleUrl", ""), (f or {}).get("Title", ""))
        _allowed = {"#16324f", "#0e4a55", "#14532d",
                    "#1c3f94", "#0b3d3a"}
        _samples = {
            table_palette_for("https://insurab.com/free-ai-courses-with-certificates/",
                              "Free AI Courses")["name"],
            table_palette_for("https://insurab.com/utrip-summer-internship/",
                              "UTRIP Summer Internship")["name"]}
        _colour_ok = (len(TABLE_PALETTES) >= 4
                      and all(x["accent"] in _allowed and x["bg"] == "#f3f6fb"
                              for x in TABLE_PALETTES)
                      and _pal["accent"] in _allowed
                      and contrast_ratio(_pal["accent"], _pal["bg"]) >= 4.5
                      and contrast_ratio("#ffffff", _pal["accent"]) >= 4.5
                      and contrast_ratio("#16130e", _pal["tint"]) >= 7)
        _detail = _pal["name"] + " " + _pal["accent"]
    except Exception as _exc:
        _colour_ok, _detail = False, str(_exc)
    add("table: professional navy/teal/green only, no purple/pastel",
        _colour_ok and "table_palette_for(" in src
        and "TABLE_PALETTES" in src, _detail)
    add("table: long title auto-fit/wrap, 2-3 balanced lines, no overflow",
        1 <= len(t.get("title_lines", [])) <= 3
        and all(len(x) <= 38 for x in t.get("title_lines", []))
        and "title-autofit" in src and "def _table_title_lines" in open(
            os.path.abspath(__file__)).read()
        and (not f or not [x for x in f.get("_visual_qa", [])
                           if "title" in x]),
        " / ".join(t.get("title_lines", [])))
    _country = t.get("country", "")
    _labels = [r[0] for r in rows]
    if f and is_course_list(f):
        _ref_ok = (t.get("tag") == ["Free Online", "Course"]
                   and t.get("footer", "").startswith("APPLY NOW & "))
    elif f and is_list_article(f):
        _ref_ok = t.get("footer") == "APPLY NOW & STUDY ABROAD!"
    elif f and _is_award(f):
        _ref_ok = (t.get("footer", "").startswith("APPLY NOW & WIN")
                   and t.get("tag", ["", ""])[1] == "Award")
    elif _country:
        _ref_ok = (t.get("tag") == ["Study in",
                                    _country_display(_country)]
                   and t.get("footer") == "APPLY NOW & STUDY IN "
                   + _country_display(_country).upper() + "!"
                   and _labels[0] == "Host"
                   and "flag_html(country)" in src
                   and 'class="tag-flag"' in src)
    else:
        _ref_ok = t.get("footer", "").startswith("APPLY NOW & STUDY")
    add("table: reference pattern flag/Study-in left, org centre, "
        "icon right, specific rows, APPLY NOW footer, no comment",
        _ref_ok and "comment" not in t.get("footer", "").lower()
        and src.find('class="tag"') < src.find('class="org-card"')
        < src.find('class="logo-icon"')
        and ".redline{" in src.replace(" ", ""),
        f"tag={t.get('tag')} footer={t.get('footer')} rows={_labels}")
    add("table: no centre logo watermark",
        'class="watermark"' not in src
        and ".watermark{" not in src.replace(" ", "")
        and "watermark-present" in src
        and (not f or not [x for x in f.get("_visual_qa", [])
                           if "watermark" in x]))
    add("table: visual QA no overflow/clip/overlap",
        "_visual_qa" in src and (not f or not f.get("_visual_qa")),
        str((f or {}).get("_visual_qa")))
    if f:
        cap = caption(f, content["keyword"])
        add("table: caption exact link + keyword + disclaimer",
            ("insurab.com" + content["path"]) in cap
            and f"Comment {content['keyword'].upper()}" in cap
            and "is not affiliated with" in cap
            and "full guide" not in cap.lower(), cap[:160])
        add("caption: Khalid style structure + line breaks (all styles)",
            _caption_structure_ok(cap, content["keyword"]), cap[:200])
    return checks

def qa_checklist(content, f=None):
    """Pre-preview QA checklist: every item PASS/FAIL, logged before
    the preview is sent. A FAIL stops the preview (see main)."""
    if content.get("style") == "table":
        return qa_checklist_table(content, f)
    if content.get("style") == "news":
        return qa_checklist_news(content, f)
    if content.get("style") == "photo":
        return qa_checklist_photo(content, f)
    slides = content["slides"]
    dump = slide_text_dump(content)
    checks = []
    def add(name, ok, detail=""):
        checks.append((name, bool(ok), detail))
    add("exactly 5 slides", len(slides) == 5, str(len(slides)))
    _issues = validate_content(content)
    if f:  # caption lines are validated too
        for line in caption(f, content["keyword"]).splitlines():
            if line.strip() and validate_line(line, 420):
                _issues.append(f"caption: {validate_line(line, 420)}: {line!r}")
            if re.search(r"\barticles?\b|comment this|i.ll dm", line, re.I):
                _issues.append(f"caption: article/unprofessional CTA: {line!r}")
    add("no truncated/duplicated/hedged lines",
        not _issues, "; ".join(_issues))
    tags = [s.get("tag", "") for s in slides]
    if f:
        if f.get("_v3"):
            add("caption: short /carousel structure (title|tag, facts, link, Comment, disclaimer, 5 tags; no Free/article/guide)",
                _caption_short_ok(caption(f, content["keyword"]), content["keyword"]),
                caption(f, content["keyword"])[:300])
        else:
            add("caption: Khalid style structure + line breaks (all styles)",
                _caption_structure_ok(caption(f, content["keyword"]),
                                      content["keyword"]),
                caption(f, content["keyword"])[:200])
    add("per-slide tags (Benefits/Eligibility·Documents/Deadlines)",
        tags[1] in ("Benefits", "First deadlines")
        and "Eligibility" in tags[2]
        and ("Documents" in tags[2]) == bool(slides[2].get("documents"))
        and tags[3] == "Deadlines", str(tags))
    if f and is_list_article(f):
        _names = {_list_display_name(it["name"]).lower()
                  for it in f["ListItems"]}
        _s2 = slides[1].get("rows", [])
        add("list article: slide2 real list items + deadlines, no filler",
            len(_s2) >= 3
            and all(html.unescape(r["b"]).lower() in _names for r in _s2)
            and all(re.search(r"\d{1,2} [A-Z][a-z]{2}\b",
                              html.unescape(r["s"])) for r in _s2)
            and not re.search(r"\(\w+\) \d+ (full|fully|tuition)",
                              dump, re.I)
            and str(len(f["ListItems"])) in (slides[0].get("hook") or {}).get("text", "")
            and content["keyword"] not in ("CLOSING", "FREE"),
            f"rows={[r.get('b') for r in _s2]} keyword={content['keyword']}")
    add("no filler/empty cards (real rows only)",
        not FILLER.search(dump)
        and len(slides[1].get("rows", [])) >= 2
        and len(slides[2].get("rows", [])) >= 2
        and len(slides[3].get("rows", [])) >= 1,
        str([len(s.get("rows", [])) for s in slides]))
    add("cover blob/date text fits (no deadline-none overflow)",
        len(html.unescape(slides[0].get("date", ""))) <= 20
        and not html.unescape(slides[0].get("date", "")).lower().startswith("none")
        and "deadline none" not in dump.lower(),
        slides[0].get("date", ""))
    if f and is_single_course(f):
        _hook = (slides[0].get("hook") or {}).get("text", "").lower()
        add("single course: hook not plural 'courses', keyword not COURSES",
            "courses" not in _hook and _hook.strip() != ""
            and content["keyword"] != "COURSES",
            f"{_hook} / {content['keyword']}")
    elif f and is_course_list(f):
        _hook = (slides[0].get("hook") or {}).get("text", "").lower()
        add("course-list hook + keyword (not programme/FREE)",
            "courses" in _hook and "programme" not in _hook
            and content["keyword"] == "COURSES",
            f"{_hook} / {content['keyword']}")
    add("specific keyword (not country/common)",
        content["keyword"].lower() not in GENERIC_KW, content["keyword"])
    add("CTA shows exact path",
        bool(content.get("path")) and content["path"] != "/", content.get("path", ""))
    _cta_src = ""
    for _name in ("render_visual.py", "render_carousel2.py"):
        try:
            _cta_src += open(os.path.join(
                os.path.dirname(os.path.abspath(__file__)), _name)).read()
        except Exception:
            pass
    _cta_slide = slides[4] if len(slides) > 4 else {}
    add("v25 professional CTA both styles (get the link / comment KEYWORD / send you the link, no guide/article/dm/generic FREE)",
        _cta_src.count("get the link") >= 2
        and _cta_src.count("We will send you the link.") >= 2
        and "full guide" not in _cta_src.lower()
        and "FULL GUIDE" not in _cta_src
        and "comment this" not in _cta_src.lower()
        and "dm you the link" not in _cta_src.lower()
        and "link to the article" not in _cta_src.lower()
        and _cta_slide.get("cta_eyebrow") == CTA_EYEBROW
        and _cta_slide.get("cta_heading") == CTA_HEADING
        and _cta_slide.get("cta_text") == CTA_TEXT
        and content["keyword"].lower() not in GENERIC_KW
        and content["keyword"] == content["keyword"].upper()
        and not re.search(r"\barticles?\b", dump, re.I),
        f"{content['keyword']} / {_cta_slide.get('cta_text', '')}")
    if f and nomination_date(f):
        _nom = nomination_date(f).strftime("%d %b %Y").lstrip("0")
        _cand = _deadline_date(f).strftime("%d %b %Y").lstrip("0")
        _dates_dump = " ".join(html.unescape(r.get("b","")) + " " +
                               html.unescape(r.get("s",""))
                               for r in slides[3].get("rows", []))
        add("nomination date separate on dates slide + caption, "
            "candidate date only on cover",
            _nom in _dates_dump and _cand in _dates_dump
            and html.unescape(slides[0].get("date","")) == _cand
            and _nom in caption(f, content["keyword"])
            and "nominat" not in html.unescape(slides[0].get("date","")).lower(),
            f"cand={_cand} nom={_nom} cover={slides[0].get('date')}")
    if f and re.search(r"\bCNY\s?[\d,]+", f.get("TitleTail","") + f.get("Intro","")):
        add("main CNY allowance in hook, not pocket allowance",
            "CNY" in dump and "US$80" not in (slides[0].get("hook") or {}).get("text",""),
            (slides[0].get("hook") or {}).get("text",""))
    add("save prompt on dates slide", bool(slides[3].get("save")))
    add("documents real chips or section omitted",
        all(_is_real_doc_chip(d) for d in slides[2].get("documents", []))
        and ("Documents" in tags[2]) == bool(slides[2].get("documents")),
        str(slides[2].get("documents")))
    dates = slides[3].get("rows", [])
    add("dates: header never data, label/value paired",
        bool(dates) and all(html.unescape(r["b"]).lower() not in
                            ("event", "date", "program", "deadline")
                            for r in dates))
    add("dates: full time + timezone kept",
        all(r["s"].count("(") == r["s"].count(")") for r in dates))
    add("one date format (25 Dec 2026)",
        not re.search(r"\b(January|February|March|April|June|July|"
                      r"August|September|October|November|December) \d{4}\b|"
                      r"\d{1,2} (January|February|March|April|June|July|"
                      r"August|September|October|November|December)\b", dump))
    add("funding numbers or 'amount not confirmed'",
        all(not (MONEY_LABEL.search(html.unescape(r["b"]))
                 and not HAS_NUMBER.search(html.unescape(r["b"] + " " + r["s"]))
                 and "amount not confirmed" not in html.unescape(r["s"]).lower())
            for r in slides[1].get("rows", [])))
    hook = (slides[0].get("hook") or {}).get("text", "")
    add("hook names opportunity type",
        (type_of(f) in hook.lower()
         or type_of(f) in html.unescape(slides[0].get("pill", "")).lower())
        if f else True, hook)
    add("no vague funded claim",
        "funded" not in hook.lower() or "fully" in hook.lower(), hook)
    # v8.1 checks
    if f:
        dl, days = _deadline_date(f), days_left(f)
        expect = (dl - today_dubai()).days if dl else None
        add("days-left = deadline minus today (Asia/Dubai)",
            days == expect and (days is None or days > 14 or days < 0
                                or str(days) in dump),
            f"days={days} expect={expect} today={today_dubai()}")
        blob = (" ".join(f.get("Benefits", [])) + " " + dump).lower()
        if re.search(r"[\d,]{5,}\s+to\s+[\d,]{5,}|depending on your home region", blob):
            add("range allowance says 'up to' on cover",
                "up to" in html.unescape(slides[0].get("sub", "")).lower(),
                slides[0].get("sub", ""))
        inq = inquiry_date(f)
        if inq and inq >= today_dubai():
            add("inquiry deadline warning on cover + dates",
                bool(slides[0].get("warning")) and bool(slides[3].get("warning")))
    sub = html.unescape(slides[0].get("sub", ""))
    money_in_hook = re.findall(r"[€$£¥][\d,]+", hook)
    add("cover subline does not repeat hook money",
        not any(m in sub for m in money_in_hook), sub)
    add("date notes split from main date",
        all("not stated" not in html.unescape(r.get("s", ""))
            for r in slides[3].get("rows", [])))
    try:
        css_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                    "render_visual.py")).read()
    except Exception:
        css_src = ""
    try:
        c2_all_src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                       "render_carousel2.py")).read()
    except Exception:
        c2_all_src = ""
    m = re.search(r"\.slide\{[^}]*padding:52px 64px (\d+)px", css_src) or \
        re.search(r"\.slide\{[^}]*padding:[^;}]*?(\d+)px\}", css_src)
    add("footer bottom margin >=56px, no clipping",
        bool(m) and int(m.group(1)) >= 56 and ".foot{flex-shrink:0" in css_src.replace(" ", ""),
        m.group(0) if m else "no slide padding found")
    add("cards aligned (no stagger offset)",
        "nth-child(even){margin-left" not in css_src.replace(" ", ""))
    add("keyword pill cream with accent text",
        ".cta .kw{" in css_src and "background:#f7f1e3" in css_src.replace(" ", ""))
    add("v24 designed graphics only, no people/stock/building photos (both styles)",
        "def designed_graphic_html" in css_src
        and "def graphic_kind_for" in css_src
        and "designed_graphic_html(kind" in css_src
        and "designed_graphic_html(kind" in c2_all_src
        and "fetch_real_photos" not in css_src
        and "fetch_real_photos" not in c2_all_src
        and "treat_hero" not in css_src
        and "treat_hero" not in c2_all_src
        and 'class="photo' not in css_src
        and 'class="photo' not in c2_all_src
        and (not f or (f.get("_photo") is None and f.get("_photo_cta") is None
                       and (bool(f.get("_graphic")) or not f.get("_rendered")))),
        str((f or {}).get("_graphic")))
    add("v24 CTA text clear of designed graphic (no overlap)",
        ".designed-graphic{position:absolute" in css_src.replace(" ", "")
        and ".designed-graphic{position:absolute" in c2_all_src.replace(" ", "")
        and ".cta.side-left.cta-card{margin-left:456px}" in css_src.replace(" ", "")
        and ".cta.side-left.cta-card{margin-left:456px}" in c2_all_src.replace(" ", "")
        and "['.designed-graphic','.cta-card']" in css_src
        and "['.designed-graphic','.cta-card']" in c2_all_src)
    add("v24 full highlight + smaller blob + sentence capitalization",
        ".mark{background:__HL__;border-radius:18px" in css_src.replace(" ", "")
        and "h1.mark{background:__HL__;border-radius:18px" in c2_all_src.replace(" ", "")
        and ".blob{margin-top:auto;z-index:8;width:430px;min-height:300px" in css_src.replace(" ", "")
        and ".blob{width:430px;min-height:300px" in c2_all_src.replace(" ", "")
        and not re.search(r"[.!?]\s+[a-z]", html.unescape(slides[0].get("sub", ""))),
        html.unescape(slides[0].get("sub", "")))
    add("v24 inner professional cards spacing/icon/tint/stripe, no watermark clutter",
        "def row_icon" in css_src and ".row.tint0" in css_src
        and ".row.watermark{display:none}" in css_src.replace(" ", "")
        and ".row.watermark{display:none}" in c2_all_src.replace(" ", "")
        and "gap:22px" in css_src.replace(" ", "")
        and "gap:22px" in c2_all_src.replace(" ", "")
        and "border-radius:32px" in c2_all_src.replace(" ", "")
        and 'class="watermark"' not in css_src
        and 'class="watermark"' not in c2_all_src)
    add("v18 card text not clipped by stripe/icon",
        "padding:30px40px30px76px" in css_src.replace(" ", "")
        and "card-text-clipped" in css_src
        and "card-icon-clipped" in css_src)
    add("v24 graphic side rotates, cover/CTA graphic differ",
        "def graphic_side_for" in css_src
        and ".graphic-left{left:22px;right:auto}" in css_src.replace(" ", "")
        and "cta=True" in css_src and "cta=True" in c2_all_src
        and (not f or f.get("_graphic_side") in (None, "left", "right")),
        str((f or {}).get("_graphic_side")))
    add("v25 small designed graphics every inner slide, CTA graphic, no guide in CTA",
        "def mini_graphic_html" in css_src
        and ".mini-graphic{position:absolute" in css_src.replace(" ", "")
        and ".mini-graphic{position:absolute" in c2_all_src.replace(" ", "")
        and css_src.count("mini_graphic_html(kind") >= 2
        and c2_all_src.count("mini_graphic_html(kind") >= 2
        and "mini-graphic" in css_src and "mini-graphic" in c2_all_src
        and "['.mini-graphic','h2']" in css_src
        and "['.mini-graphic','h2']" in c2_all_src
        and "We will send you the link." in css_src
        and "We will send you the link." in c2_all_src
        and "full guide" not in css_src.lower()
        and "full guide" not in c2_all_src.lower()
        and not re.search(r"\bguide\b", _cta_slide.get("cta_text", ""), re.I)
        and _cta_slide.get("cta_text") == "We will send you the link.")
    add("v25 CTA designed graphic differs from cover graphic (all styles)",
        "def _g_icon_cta" in css_src
        and "_g_icon_cta(kind) if cta" in css_src
        and 'data-graphic-variant="{variant}"' in css_src
        and 'variant = "cta" if cta else "cover"' in css_src
        and "designed_graphic_html(kind, cta_side, country, cta=True" in css_src
        and "designed_graphic_html(kind, cta_side, country, cta=True" in c2_all_src)
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from render_visual import hook_font_size, hook_plain_lines
        _hook_lines = hook_plain_lines(hook)
        _hook_words = len(hook.replace("[[", "").replace("]]", "").split())
        _hook_ok = (len(_hook_lines) == min(3, _hook_words)
                    and all(_hook_lines)
                    and " ".join(_hook_lines) == " ".join(
                        hook.replace("[[", "").replace("]]", "").lower().split())
                    and 64 <= hook_font_size(hook, base=142, width=620) <= 142)
    except Exception:
        _hook_lines, _hook_ok = [], False
    add("v26 hook balanced 3 lines, auto-fit, highlight preserved (both styles)",
        _hook_ok
        and "def hook_lines" in css_src
        and "def balanced_hook_html" in css_src
        and "balanced_hook_html(text.lower())" in css_src
        and "balanced_hook_html(text, mark_numeric_only=True)" in c2_all_src
        and "h1 .hook-line{display:block;white-space:nowrap}" in css_src
        and "h1 .hook-line{display:block;white-space:nowrap}" in c2_all_src
        and "hook_font_size(hook_text, base=142, width=620) if cover_variant == 0" in css_src
        and "hook_font_size(hook_text, base=142, width=620) if cover_variant == 0" in c2_all_src
        and "hook-line-overflow" in css_src
        and "hook-line-overflow" in c2_all_src
        and "hook-autofit" in css_src
        and "hook-autofit" in c2_all_src,
        " / ".join(_hook_lines))
    # v27 colour variation: new palette per opportunity, slight
    # variation every slide, cream brand + readable contrast.
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from render_visual import (PALETTES, contrast_ratio, palette_for,
                                   slide_accents)
        _pal = (f or {}).get("_palette_data") or palette_for(
            (f or {}).get("ArticleUrl", ""), (f or {}).get("Title", ""),
            (f or {}).get("_style", "carousel"))
        _accents = slide_accents(_pal)
        _combos = list(zip(_accents, _pal["bgs"]))
        _contrast_ok = all(
            contrast_ratio(a, bg) >= 4.5
            and contrast_ratio("#ffffff", a) >= 4.5
            and contrast_ratio("#16130e", bg) >= 7
            for a, bg in _combos)
        _contrast_ok = _contrast_ok and all(
            contrast_ratio("#16130e", t) >= 7 for t in _pal["tints"])
        _contrast_ok = _contrast_ok and \
            contrast_ratio("#16130e", _pal["highlight"]) >= 4.5
        _all_palettes_ok = all(
            contrast_ratio(a, "#f7f1e3") >= 4.5
            and contrast_ratio("#ffffff", a) >= 4.5
            for pal in PALETTES
            for a in (pal["accent"], pal["accent2"], pal["accent3"]))
        _sample_palettes = {
            palette_for("https://insurab.com/free-ai-courses-with-certificates/",
                        "Free AI Courses", "carousel2")["name"],
            palette_for("https://insurab.com/utrip-summer-internship/",
                        "UTRIP Summer Internship", "carousel2")["name"]}
        _colour_ok = (
            len(PALETTES) >= 10 and _all_palettes_ok and _contrast_ok
            and len(set(_pal["bgs"])) == 5
            and len(set(_combos)) == 5
            and _accents[0] != _accents[-1]
            and _pal["bgs"][0] == "#f7f1e3"
            and len(_sample_palettes) == 2)
        _colour_detail = (f"{_pal['name']} accents={_accents} "
                          f"bgs={_pal['bgs']}")
    except Exception as _exc:
        _colour_ok, _colour_detail = False, str(_exc)
    add("v27 new palette per opportunity, slide colour variation, cream brand, contrast (both styles)",
        _colour_ok
        and "PALETTES = [" in css_src
        and "def palette_for" in css_src
        and "def slide_palette_vars" in css_src
        and "def apply_palette_to_section" in css_src
        and "background:var(--slide-bg" in css_src.replace(" ", "")
        and "background:var(--slide-bg" in c2_all_src.replace(" ", "")
        and "var(--tint0" in css_src and "var(--tint0" in c2_all_src
        and "apply_palette_to_section(sec, palette, idx)" in css_src
        and "apply_palette_to_section(sec, palette, idx)" in c2_all_src
        and 'class="handle">@opportunities.arena' in css_src
        and ".logo{height:68px" in css_src.replace(" ", ""),
        _colour_detail)
    # v28 CTA fill: giant heading + serif accent, big keyword pill,
    # larger graphic, link card + background shape, both styles.
    def _cta_big_size(src):
        m = re.search(r"^\.cta \.big\{[^}]*font-size:(\d+)px", src, re.M) or \
            re.search(r"^\.big\{[^}]*font-size:(\d+)px", src, re.M)
        return int(m.group(1)) if m else 0
    add("v28 CTA fills slide (giant heading/serif, big keyword/graphic/card/shape, both styles)",
        _cta_big_size(css_src) >= 148 and _cta_big_size(c2_all_src) >= 148
        and '<span class="serif">below.</span>' in css_src
        and '<span class="serif">below.</span>' in c2_all_src
        and ".cta.big.serif{" in css_src.replace(" ", "")
        and ".cta.big.serif{" in c2_all_src.replace(" ", "")
        and "font-family:SerifIt" in css_src and "font-family:SerifIt" in c2_all_src
        and "kw_size=70iflen(kw)>9else82iflen(kw)>6else92" in css_src.replace(" ", "")
        and "kw_size=70iflen(kw)>9else82iflen(kw)>6else92" in c2_all_src.replace(" ", "")
        and ".cta.kw{" in css_src.replace(" ", "")
        and "padding:28px76px" in css_src.replace(" ", "")
        and "padding:28px76px" in c2_all_src.replace(" ", "")
        and ".cta.designed-graphic{width:470px;height:531px" in css_src.replace(" ", "")
        and ".cta.designed-graphic{width:470px;height:531px" in c2_all_src.replace(" ", "")
        and 'class="cta-card"' in css_src and 'class="cta-card"' in c2_all_src
        and 'class="cta-shape"' in css_src and 'class="cta-shape"' in c2_all_src
        and 'class="cta-ring"' in css_src and 'class="cta-ring"' in c2_all_src
        and ".cta-shape{" in css_src.replace(" ", "")
        and ".cta-shape{" in c2_all_src.replace(" ", "")
        and ".ctap{" in css_src.replace(" ", "")
        and "font-size:48px" in css_src.replace(" ", "")
        and "font-size:48px" in c2_all_src.replace(" ", "")
        and ".cta.path{" in css_src.replace(" ", "")
        and "font-size:35px" in css_src.replace(" ", "")
        and "font-size:35px" in c2_all_src.replace(" ", "")
        and "save this post" in css_src and "save this post" in c2_all_src
        and "['.designed-graphic','.big']" in css_src
        and "['.designed-graphic','.big']" in c2_all_src
        and "['.cta-card','.foot']" in css_src
        and "['.cta-card','.foot']" in c2_all_src,
        f"big={_cta_big_size(css_src)}/{_cta_big_size(c2_all_src)}")
    # v29 arch big-title + certificate cards: rotating variant
    # only (cover_variant 0, ~1 in 3), never every opportunity.
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from render_visual import certificate_cards_html, cover_variant_for
        _cv = (f or {}).get("_cover_variant")
        _samples = [cover_variant_for(f"https://insurab.com/sample-{k}/",
                                      f"Sample {k}", "carousel2")
                    for k in range(30)]
        _arch_share = _samples.count(0) / len(_samples)
        _cert_html = certificate_cards_html(f) if f else ""
        _cert_ok = True
        if f and is_course_list(f) and _cv == 0:
            _cert_ok = ('class="cert-cards"' in _cert_html
                        and 'class="cert-ribbon"' in _cert_html
                        and _cert_html.count('class="cert-card"') >= 2)
        if f and not is_course_list(f):
            _cert_ok = _cert_html == ""
        _v29_ok = (0.1 <= _arch_share <= 0.6 and _cert_ok
                   and _cv in (None, 0, 1, 2))
        _v29_detail = f"cover_variant={_cv} arch_share={_arch_share:.2f}"
    except Exception as _exc:
        _v29_ok, _v29_detail = False, str(_exc)
    add("v29 arch big-title + cert cards rotating variant only, subline serif mix (both styles)",
        _v29_ok
        and "def cover_variant_for" in css_src
        and "def subline_mix_html" in css_src
        and "def certificate_cards_html" in css_src
        and "arch=(cover_variant == 0)" in css_src
        and "arch=(cover_variant == 0)" in c2_all_src
        and 'certificate_cards_html(f) if cover_variant == 0' in css_src
        and 'certificate_cards_html(f) if cover_variant == 0' in c2_all_src
        and ".hero.cover-v29.designed-graphic.arch-graphic{" in css_src.replace(" ", "")
        and ".hero.cover-v29.designed-graphic.arch-graphic{" in c2_all_src.replace(" ", "")
        and "border-radius:999px999px34px34px" in css_src.replace(" ", "")
        and "border-radius:999px999px34px34px" in c2_all_src.replace(" ", "")
        and ".sub.sub-serif{font-family:SerifIt" in css_src.replace(" ", "")
        and ".sub.sub-serif{font-family:SerifIt" in c2_all_src.replace(" ", "")
        and ".cert-cards{display:flex" in css_src.replace(" ", "")
        and ".cert-cards{display:flex" in c2_all_src.replace(" ", "")
        and ".cert-ribbon{" in css_src.replace(" ", "")
        and "background:#b42318" in css_src.replace(" ", "")
        and "data-arch-graphic" in css_src
        and "cover-classic" in css_src and "cover-classic" in c2_all_src
        and "fetch_real_photos" not in css_src
        and 'class="photo' not in css_src,
        _v29_detail)

    # v30 inner slides 2-4: big question title, one idea, big stat
    # band, max 3 short rows, small graphic, colour variation.
    _titles=[(html.unescape(x.get("plain",""))+" "+html.unescape(x.get("accent",""))).strip().lower()
             for x in slides[1:4]]
    add("v30 inner big question title, stat band, max3 short rows (both styles)",
        len(_titles)==3 and all(t.endswith("?") for t in _titles)
        and "def stat_band_html" in css_src and "def select_inner_rows" in css_src
        and "def short_desc" in css_src and "def inner_title_html" in css_src
        and ".stat-band{" in css_src.replace(" ","")
        and ".stat-band{" in c2_all_src.replace(" ","")
        and ".slide.inner-v30h2{font-size:104px" in css_src.replace(" ","")
        and ".slide.inner-v30h2{font-size:102px" in c2_all_src.replace(" ","")
        and "inner-v30" in css_src and "inner-v30" in c2_all_src
        and "stat_band_html(s" in css_src and "stat_band_html(s" in c2_all_src
        and "mini_graphic_html" in css_src,
        " | ".join(_titles))
    add("v12 decor rotation (blob/cert/sticker, no skyline/arch)",
        "def decor_for" in css_src and ".blob{" in css_src
        and ".cert{" in css_src and "skyline_svg" not in css_src
        and ".skyline{" not in css_src and ".arch-photo{" not in css_src
        and (not f or f.get("_decor") in (None, 0, 1, 2, 3)),
        str((f or {}).get("_decor")))
    add("v12 inner decor accents (sticker/scribble/ruled/dots)",
        ".sticker{" in css_src and "scribble_svg" in css_src
        and "rows ruled" in css_src and 'class="dots"' in css_src)
    add("v14 handle LEFT no bg, transparent logo RIGHT no badge bigger",
        'class="handle">@opportunities.arena' in css_src
        and 'class="logo-badge"' not in css_src
        and ".logo-badge" not in css_src
        and ".logo{height:68px" in css_src.replace(" ", "")
        and "background:none" in css_src.replace(" ", "")
        and "insurab-logo-white.png" in css_src
        and "insurab-logo.png" in css_src
        and 'class="brand"' not in css_src)
    add("v12 no grid background, no inner photo strip",
        "background-size:72px72px" not in css_src.replace(" ", "")
        and ".inner-photo{" not in css_src and 'class="grain"' not in css_src)
    add("v12 documents spacing + visual overlap QA",
        ".docs{flex-shrink:0;margin-top:30px;padding-top:24px" in css_src.replace(" ", "")
        and "_visual_qa" in css_src
        and (not f or not f.get("_visual_qa")),
        str((f or {}).get("_visual_qa")))
    add("v13 no empty description cards",
        all(html.unescape(r.get("s", "")).strip()
            for s in slides if s["type"] == "rows" for r in s.get("rows", [])))
    _hook_obj = slides[0].get("hook") or {}
    add("v31 hook variety rotation (not same money formula every post)",
        _hook_obj.get("formula") in (
            "urgency", "course-list", "list-deadlines", "country-pays",
            "benefit-stack", "identity", "number-countries", "countdown",
            "stop-paying", "tuition-waived", "fully-funded", "no-ielts",
            "no-fee", "conditional-waiver", "money-zero", "money-place",
            "open", "place-type", "course-place", "course-place-cert",
            "course-cert", "course-free", "prize-win", "prize-award", "prize-youth",
            "deadline-date", "weeks-left", "duration", "title-number", "level-place",
            "no-deadline", "benefit-lead", "doc-count", "open-world")
        and (is_course_list(f) or is_list_article(f)
             or len(_hook_obj.get("candidates", [])) >= 4)
        if f else True,
        f"{_hook_obj.get('formula')} from {_hook_obj.get('candidates')}")
    add("v13 certificate decor only courses/certificates",
        "def decor_for" in css_src and "certificate|course" in css_src
        and (not f or (f.get("_decor") != 1
                       or re.search(r"certificate|course|certification|training",
                                    f.get("Title", ""), re.I))),
        str((f or {}).get("_decor")))
    add("v13 badge not over graphic, no duplicate big+badge",
        ".sticker.sticker-cover{position:relative" in css_src.replace(" ", "")
        and "sticker_html(s.get" not in css_src)
    add("v13 dates readable (not all italic serif)",
        ".date-row.when{font-weight:800" in css_src.replace(" ", ""))
    add("v13 category tag clear pill",
        ".category{" in css_src and "border:2pxsolid" in css_src.replace(" ", ""))
    add("v24 correct row icons (credential award, X only not-covered)",
        "credential|certificate|certification|badge|diploma" in css_src
        and css_src.index("credential|certificate") < css_src.index("^not covered")
        and "no certificate" not in css_src.split("_ROW_ICONS")[1].split("]")[0])
    add("v24 no duplicate slide/row headings",
        not any("duplicate heading" in x for x in _issues),
        "; ".join(x for x in _issues if "duplicate" in x))
    add("v19 flag sometimes + subtle confetti decor",
        "def flag_html" in css_src and ".flag-badge{" in css_src
        and ".flag-big{" in css_src and "def confetti_html" in css_src
        and ".confetti{" in css_src and "eyebrow_html(hook, country)" in css_src
        and "for k in range(8)" in css_src,
        str((f or {}).get("_decor")))
    if (f or {}).get("_style") == "carousel2":
        try:
            c2_src = open(os.path.join(
                os.path.dirname(os.path.abspath(__file__)),
                "render_carousel2.py")).read()
        except Exception:
            c2_src = ""
        c2_flat = c2_src.replace(" ", "")
        add("carousel2 warm off-white every slide, no navy slide",
            "background:#f2ece0" in c2_flat
            and "#0a2a66" not in c2_src.lower()
            and "background:navy" not in c2_flat.lower())
        add("carousel2 body Inter dark readable (no small italic yellow)",
            ".rtextp{font-size:39px" in c2_flat
            and "color:#2a251c" in c2_flat
            and ".sub{font-size:40px" in c2_flat)
        add("carousel2 giant lowercase headline + serif accent",
            "h1{font-size:var(--hook-size,118px)" in c2_flat
            and "text-transform:lowercase" in c2_flat
            and "font-family:SerifIt" in c2_flat)
        add("carousel2 decoration every slide (scribble/tint/icon/dots/decor, no watermark)",
            "scribble_svg()" in c2_src and ".row.tint0" in c2_src
            and "row_icon(" in c2_src and 'class="dots"' in css_src
            and "_decor_html(" in c2_src and ".watermark{display:none}" in c2_flat)
        add("carousel2 designed graphic only, no people photo",
            "designed_graphic_html(kind" in c2_src
            and "fetch_real_photos" not in c2_src
            and "treat_hero" not in c2_src
            and ".designed-graphic{position:absolute" in c2_flat,
            str((f or {}).get("_graphic")))
        add("carousel2 v19 flag + confetti cover decor",
            "flag_html" in c2_src and "confetti_html(" in c2_src
            and ".flag-badge{" in c2_flat and "eyebrow_html(hook, country)" in c2_src)
        add("carousel2 handle LEFT logo RIGHT transparent",
            "head(i,n,0" in c2_flat and "foot(" in c2_src)
    return checks

def qa_report(content, f=None):
    lines = ["QA CHECKLIST (before preview)"]
    for name, ok, detail in qa_checklist(content, f):
        lines.append(f"[{'PASS' if ok else 'FAIL'}] {name}"
                     + (f" — {detail}" if detail and not ok else ""))
    return "\n".join(lines)

def _caption_text(text, max_len=240):
    """Complete caption text only; never a truncated/hedged line."""
    t = re.sub(r"\s+", " ", html.unescape(str(text or ""))).strip()
    t = re.sub(r"\barticles\b", "guides", t, flags=re.I)
    t = re.sub(r"\barticle\b", "guide", t, flags=re.I)
    t = re.sub(r"\s+([,.!?;:])", r"\1", t)
    t = re.sub(r"The pages I checked list no (.+?) requirement\.?$",
               r"No \1 limit listed.", t)
    t = t.replace("The pages I checked list", "The guide lists")
    t = t.replace("The pages I checked do not confirm",
                  "The guide does not confirm")
    if not t:
        return ""
    if len(t) <= max_len and not validate_line(t, max_len):
        return t
    return clean_slide_line(t, max_len)

def _caption_sentence(text, max_len=240):
    t = _caption_text(text, max_len)
    if t and not t.endswith((".", "!", "?")):
        t += "."
    return t

def _caption_not_covered(f):
    items = []
    for item in f.get("Benefits", []):
        label, sep, rest = str(item).partition(":")
        if sep and label.strip().lower().startswith("not covered"):
            sent = _caption_sentence(rest, 220)
            if sent and sent not in items:
                items.append(sent)
    # List items carry their own honest not-covered text.
    for item in f.get("ListItems", []):
        if item.get("not_covered"):
            sent = _caption_sentence(item["not_covered"], 180)
            if sent and sent not in items:
                items.append(sent)
    if items:
        # Keep the caption readable: first two explicit exclusions.
        picked = items[:1] if is_list_article(f) else items[:2]
        picked = [picked[0]] + [x[:1].upper() + x[1:] for x in picked[1:]]
        return " ".join(picked)
    blob = " ".join([f.get("What it covers", ""), f.get("Intro", "")]
                    + f.get("Benefits", [])).lower()
    if "partially free" in blob:
        return "the wider path is only partially free."
    if "not fully funded" in blob:
        return "this is not fully funded; check what you must pay."
    return "none stated in the guide."

def _caption_funding(f):
    if is_course_list(f):
        total, cred = course_counts(f)
        if total and cred:
            base = (f"{total} self-paced courses, {cred} with a free "
                    f"certificate or badge.")
        elif total:
            base = f"{total} self-paced courses."
        else:
            _first_benefit = next((str(x).partition(":")[2].strip()
                                   for x in f.get("Benefits", [])
                                   if not str(x).lower().startswith(
                                       "not covered")), "")
            base = _caption_sentence(f.get("What it covers", ""), 200) or \
                _caption_sentence(_first_benefit, 220)
    elif is_list_article(f):
        base = ("Coverage varies by award. Check each scholarship "
                "for tuition, stipend and housing.")
    else:
        covers = _caption_text(f.get("What it covers", ""), 240)
        if covers:
            base = covers[0].upper() + covers[1:]
            money = _money_fact(f)
            # Name the main amount, not only "monthly allowance".
            _amt = re.search(r"[\d,]{3,}", money or "")
            if money and money.split(" a ")[0].lower() not in base.lower() \
                    and not (_amt and _amt.group(0) in base):
                base = re.sub(r"\b(monthly allowance|stipend|allowance)\b",
                              rf"\1 ({money})", base, count=1, flags=re.I)
                if money.lower() not in base.lower():
                    base = base.rstrip(".") + f", {money}."
            base = _caption_sentence(base, 280)
        else:
            labels = []
            for item in f.get("Benefits", []):
                label, sep, _rest = str(item).partition(":")
                if sep and not label.strip().lower().startswith("not covered"):
                    label = label.strip()
                    if label and label.lower() not in [x.lower() for x in labels]:
                        labels.append(label)
            base = _caption_sentence(", ".join(labels[:6]), 240) if labels else ""
    # The post's own "X is not covered" sentence would repeat the
    # Not covered line (Aalto duplicate), so it is dropped here.
    base = re.sub(r"\s*[^.]*\b(?:are|is) not (?:covered|included)\.?", "", base or "").strip()
    if base and base[-1] not in ".!?":
        base += "."
    if not base:
        base = "Check the official page for funding details."
    return f"{base} Not covered: {_caption_not_covered(f)}"

def _caption_deadline(f):
    if is_list_article(f):
        rng = list_range_display(f)
        return (f"{rng}. Check each scholarship deadline and time zone."
                if rng else "Check each scholarship deadline and time zone.")
    if deadline_display(f) == "SELF-PACED":
        return "None stated (self-paced)"
    raw = _caption_text(fmt_date(f.get("Deadline", "")), 240)
    if raw:
        if _deadline_date(f) and not re.search(
                r"\b(UTC|GMT|CET|CEST|EST|EDT|PST|PDT|JST|KST|IST|GST|"
                r"Paris time|Japan time|UK time|local time|time zone)\b",
                raw, re.I):
            raw = raw.rstrip(".") + " (time zone not stated)"
        nom = nomination_date(f)
        if nom:
            # Keep the second date and actor separate (Stipendium Hungaricum:
            # students 15 Jan 2027, sending partner nominations 28 Feb 2027).
            nom_s = nom.strftime("%d %b %Y").lstrip("0")
            if nom_s not in raw:
                raw = raw.rstrip(".") + f". Nominations due: {nom_s}"
        return raw
    return "Not stated in the guide"

def _caption_org(f):
    """Funder/host name for Credit and Disclaimer; never a cut bracket
    (Eiffel: 'A French higher education institution that nominates you (programme of ...')."""
    org = _caption_org_raw(f)
    if org and org.count("(") != org.count(")"):
        m = re.search(r"\((?:a )?(?:programme|program|initiative|scheme) of (?:the )?([^,)]+)", f.get("Host", ""), re.I)
        org = m.group(1).strip() if m else re.sub(r"\s*\([^)]*$", "", org).strip()
    if org and re.match(r"(?i)an?\s", org):
        m = re.search(r"\((?:a )?(?:programme|program|initiative|scheme) of (?:the )?([^,)]+)", f.get("Host", ""), re.I)
        if m:
            org = m.group(1).strip()
    return org

def _caption_org_raw(f):
    if is_list_article(f):
        return "the organisations listed"
    host = re.sub(r"\s+", " ", f.get("Host", "")).strip()
    # "UNESCO and the Government of China, at selected Chinese
    # universities" -> credit the organisations, not the venue tail.
    host = re.split(r",\s+at\s+|\s+at selected\s+|,\s+for\s+|,\s+with\s+", host, flags=re.I)[0].strip()
    if host:
        cut = _caption_text(host, 90).rstrip(".")
        if cut:
            return cut
        if is_course_list(f) and not is_single_course(f):
            return "the course providers listed"
        first = re.split(r",\s+|\s+and\s+", host)[0].strip(" .")
        if first:
            return first
    blob = f.get("Title", "") + " " + f.get("Intro", "")
    for name in ("Google", "Microsoft", "IBM", "Amazon", "Meta",
                 "Harvard", "Stanford", "UNESCO", "United Nations"):
        if re.search(rf"\b{re.escape(name)}\b", blob):
            return name
    return "the provider listed"

CAPTION_GAPS = [1, 2, 6, 8, 9]  # blank line after these content lines

def _caption_structure_ok(cap, keyword):
    raw = (cap or "").splitlines()
    lines = [l for l in raw if l.strip()]
    if len(lines) != 10:
        return False
    # exact layout: one blank line between sections, nowhere else
    expect, n = [], 0
    for i, l in enumerate(lines, 1):
        expect.append(l)
        if i in CAPTION_GAPS:
            expect.append("")
    if raw != expect:
        return False
    prefixes = ["🎓 ", None, "🎓 Level: ", "💰 Funding: ",
                "🌍 Eligibility: ", "📅 Deadline: ",
                "🔗 Details & Application: Link in Bio or visit: "
                "https://insurab.com",
                f"Comment {keyword.upper()}. {CTA_TEXT} 📩",
                "Credit: ", "#"]
    for line, prefix in zip(lines, prefixes):
        if prefix and not line.startswith(prefix):
            return False
        if not line.strip():
            return False
    return ("Not covered:" in lines[3]
            and "Disclaimer: Opportunities Arena is not affiliated with" in lines[8]
            and "subject to official terms." in lines[8])

def _news_titlecase(text):
    small = {"for", "and", "of", "in", "to", "a", "an", "the", "or", "with"}
    keep = {"PHD": "PhD", "AI": "AI", "UN": "UN", "MBA": "MBA", "USA": "USA",
            "UK": "UK", "UAE": "UAE", "EU": "EU", "STEM": "STEM"}
    out = []
    for i, w in enumerate(text.split()):
        core = re.sub(r"[^A-Za-z]", "", w).upper()
        if core in keep:
            out.append(w.upper().replace(core, keep[core]))
        elif core in ("HUF", "CNY", "USD", "EUR", "GBP", "AED", "SAR", "QAR",
                      "CHF", "SEK", "JPY", "KRW", "SGD", "CAD", "AUD", "ECTS"):
            out.append(w)  # currency code next to an amount: HUF, CNY
        elif i and w.lower() in small:
            out.append(w.lower())
        else:
            out.append(w[:1].upper() + w[1:].lower())
    return " ".join(out).replace("’S", "’s").replace("'S", "'s")

def caption_news(f, keyword):
    """/news caption (Khalid 26 Dec 2026): different from the carousel
    caption, short and SEO-led. Search keyword phrase first (title +
    country), one plain intro, top 3 benefits, deadline, same
    insurab.com link, comment CTA, one-line disclaimer, 5 hashtags.
    Same verified poster facts; nothing new is stated."""
    n = f["_news_content"]["news"]
    std_tags = caption(f, keyword, _plain=True).split("\n\n")[-1].split()
    ov = {a: b for a, b in n["overview"]}
    head = _caption_text(n["title"], 90)
    sub = _news_titlecase(n["subtitle"])
    if sub and sub.lower() not in head.lower() and len(head) + len(sub) <= 120:
        head = f"{head}: {sub}"
    link = "https://insurab.com" + (f["_news_content"].get("path") or "/")
    ben = [b for b in n["benefits"] if not b.lower().startswith("not covered")][:3]
    org = next((v for k, v in n["overview"] if k in
                ("Host", "University", "Provider", "Providers", "Organiser", "Funder")), "")
    who = ov.get("Eligibility", "")
    facts = "\n".join([f"✅ {b}" for b in ben] +
                      ([f"👥 {who}"] if who else []) +
                      [f"📅 Deadline: {n['deadline']}"])
    # SEO hashtags: 5, most specific first (keyword, year, country, niche)
    year = next((t for t in std_tags if re.search(r"20\d\d$", t)), "")
    country = next((t for t in std_tags if t.lower() in
                    ("#" + re.sub(r"[^a-z0-9]", "", (n.get("country") or "").lower()),)), "")
    tags = [f"#{keyword.lower()}", year, country] + [
        t for t in std_tags if t not in (year, country, f"#{keyword.lower()}")]
    if _is_award(f):
        tags = [t for t in tags if t not in ("#scholarships", "#studyabroad")] + ["#awards"]
    tags = list(dict.fromkeys(t for t in tags if t and len(t) > 1))[:5]
    disclaimer = (f"Source: {org}. Opportunities Arena is not affiliated. "
                  if org else "Opportunities Arena is not affiliated with the organiser. ") + \
        "Official terms apply."
    tags = [t for t in tags if not re.search(r"(?i)free", t)]
    parts = [_no_free(f"📰 {head}"), _no_free(n["intro"]), "\n".join(_no_free(x) for x in facts.split("\n")),
             f"🔗 Apply: Link in Bio or visit: {link}\nComment {keyword.upper()}. {CTA_TEXT} 📩",
             disclaimer, " ".join(tags)]
    return "\n\n".join(p for p in parts if p.strip())

def caption(f, keyword, _plain=False):
    """Khalid caption style (2026-12-21), same for every style:
    title / intro / Level / Funding + Not covered / Eligibility /
    Deadline / Details link / Comment keyword / Credit + Disclaimer /
    hashtags. Exact line breaks as his Google course example.
    Facts only from the guide; nothing invented."""
    if not _plain and f.get("_style") == "news" and f.get("_news_content"):
        return caption_news(f, keyword)
    if not _plain and f.get("_style") == "photo" and f.get("_photo_content"):
        return f["_photo_content"]["caption"]
    if not _plain and f.get("_style") == "carousel" and f.get("_v3"):
        return caption_carousel(f, keyword)
    title = _caption_text(f.get("Title", ""), 140) or "Insurab opportunity"
    tail = _caption_text(f.get("TitleTail", ""), 80)
    if tail and tail.lower() not in title.lower():
        title = f"{title} | {tail}"
    # Drop the "Last checked: <date>" lead and never use a cut-off
    # intro (WP REST excerpts end mid-sentence: "... for bachelor's,").
    _intro_src = re.sub(r"^\s*Last checked:?\s*\d{1,2}\s+\w+\s+20\d{2}\.?\s*", "",
                        html.unescape(f.get("Intro", "") or ""), flags=re.I)
    intro = complete_sentence(_intro_src, 240)
    if intro and not re.search(r"[.!?]$", intro.strip()):
        intro = ""
    intro = intro \
        or _caption_sentence(f.get("What it covers", ""), 200) \
        or "Full details are in the guide."
    intro = re.sub(r"\barticles\b", "guides", intro, flags=re.I)
    intro = re.sub(r"\barticle\b", "guide", intro, flags=re.I)
    intro = re.sub(r"\s+([,.!?;:])", r"\1", intro)
    level = _caption_text(f.get("Level", ""), 140)
    if not level:
        level = ("Course" if is_course_list(f)
                 else "Scholarships" if is_list_article(f)
                 else type_of(f).title())
    eligibility = _caption_text(f.get("Who can apply", ""), 240)
    if not eligibility and f.get("Eligibility"):
        first = str(f["Eligibility"][0])
        _label, sep, rest = first.partition(":")
        eligibility = _caption_text(rest if sep else first, 240)
    if not eligibility:
        eligibility = ("Learners worldwide" if is_course_list(f)
                       else "Check the guide for who can apply")
    path = re.sub(r"^https?://[^/]+", "", URL or "").rstrip("/")
    link = "https://insurab.com" + path if path else "https://insurab.com"
    org = _caption_org(f)
    country = country_of(f)
    credit_org = org
    if country and country.lower() not in org.lower() \
            and not is_list_article(f):
        credit_org = f"{org}, {country}"
    disclaimer_org = ("the programmes listed" if is_list_article(f) else org)
    year_m = re.search(r"\b(20\d{2})\b", title) or (
        re.search(r"\b(20\d{2})\b", f.get("Deadline", "")))
    year = year_m.group(1) if year_m else ""
    if is_course_list(f):
        tags = ["#freecourses", "#onlinelearning"]
        if country:
            tags.append("#" + re.sub(r"[^a-z0-9]", "", country.lower()))
        if re.search(r"certificat", f.get("Title", "") + " "
                     + f.get("TitleTail", ""), re.I):
            tags.append("#freecertificate")
    else:
        tags = ["#scholarships"]
        if country:
            tags.append("#" + re.sub(r"[^a-z0-9]", "", country.lower()))
        tags += ["#studyabroad"]
    if is_course_list(f):
        pass
    elif is_list_article(f):
        tags += ["#scholarshipdeadlines", "#opportunities"]
    else:
        tags += ["#" + re.sub(r"[^a-z0-9]", "", keyword.lower()),
                 "#internationalstudents", "#opportunities"]
    if year:
        # Number-only tags like #2027 do not work on Instagram/Telegram;
        # use a real tag with the year: #scholarships2027, #freecourses2027.
        if is_course_list(f):
            word = "freecourses"
        elif is_list_article(f):
            word = "scholarships"
        else:
            _tw = re.search(r"\b(scholarship|fellowship|internship|course|"
                            r"conference|summit|competition)s?\b",
                            f.get("Title", "") + " " + f.get("TitleTail", "")
                            + " " + f.get("Intro", "")[:200], re.I)
            word = (_tw.group(1).lower() if _tw else
                    re.sub(r"[^a-z]", "", type_of(f).lower()) or "opportunities")
            if word not in ("scholarship", "fellowship", "internship", "course",
                            "conference", "summit", "competition",
                            "scholarships", "fellowships", "internships",
                            "courses", "conferences", "summits",
                            "competitions", "exchange", "summer school"):
                word = "opportunities"
            word = word.replace(" ", "")
            if not word.endswith("s"):
                word += "s"
        tags.append("#" + word + year)
    # De-duplicate, keep Khalid's lower-case hashtag style.
    tags = list(dict.fromkeys(t for t in tags if len(t) > 1))[:8]
    lines = [
        f"🎓 {title}",
        intro,
        f"🎓 Level: {level}",
        f"💰 Funding: {_caption_funding(f)}",
        f"🌍 Eligibility: {eligibility}",
        f"📅 Deadline: {_caption_deadline(f)}",
        f"🔗 Details & Application: Link in Bio or visit: {link}",
        f"Comment {keyword.upper()}. {CTA_TEXT} 📩",
        f"Credit: {credit_org}. Disclaimer: Opportunities Arena is not affiliated "
        f"with {disclaimer_org}. Eligibility, benefits and deadlines "
        f"are subject to official terms.",
        " ".join(tags),
    ]
    # Blank line between sections (Khalid, 22 Dec 2026: "no gaps"):
    # title / intro / Level-Funding-Eligibility-Deadline / link+comment /
    # credit / hashtags. Same 10 lines, same order, never merged.
    groups = [lines[0:1], lines[1:2], lines[2:6], lines[6:8], lines[8:9], lines[9:10]]
    return "\n\n".join("\n".join(g) for g in groups)

_LONG_MONTHS = ("January","February","March","April","June","July","August",
                "September","October","November","December")
def _norm_months_text(t):
    """Slides use one date format: 3-letter months (25 Dec 2026, 12 Jan,
    Apr or May 2027). Only months next to a day, a year, or another
    month are touched, so ordinary words stay as written."""
    if not isinstance(t, str) or not t:
        return t
    mon = "|".join(_LONG_MONTHS + ("May",))
    def ab(w): return w[:3].title()
    t = re.sub(r"\b(\d{1,2})\s+(" + mon + r")\b",
               lambda m: f"{m.group(1)} {ab(m.group(2))}", t)
    t = re.sub(r"\b(" + mon + r")(\s+\d{4}\b|\s+\d{1,2}\b|\s*(?:or|to|and|–|-)\s*(?:" + mon + r"|\d))",
               lambda m: ab(m.group(1)) + m.group(2), t)
    t = re.sub(r"\b(?:or|to|and|–)\s+(" + mon + r")\b",
               lambda m: m.group(0)[:-len(m.group(1))] + ab(m.group(1)), t)
    return t

def _norm_months(obj):
    if isinstance(obj, str):
        return _norm_months_text(obj)
    if isinstance(obj, list):
        return [_norm_months(x) for x in obj]
    if isinstance(obj, dict):
        return {k: (v if k in ("url", "link", "img", "photo") else _norm_months(v))
                for k, v in obj.items()}
    return obj

def render_carousel(f, outdir="out", style="carousel"):
    import subprocess
    f["_style"] = style
    content, keyword = build_content(f)
    content = _norm_months(content)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "content.json"), "w") as fh:
        json.dump(content, fh, ensure_ascii=False, indent=1)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    # v2 'Departure' design (approved 22 Dec 2026) for /carousel and
    # /carousel2. Same verified content and QA; new visual system with
    # its own browser QA. A QA failure raises and blocks the preview.
    # No fallback to the old renderers (old look was rejected).
    if style == "carousel":
        return _render_carousel_v3(f, content, keyword, outdir)
    from render_v2 import render_v2
    meta = {"days": days_left(f), "level": level_of(f), "type": type_of(f),
            "money": _money_fact(f), "deadline": deadline_display(f),
            "is_list": is_list_article(f), "is_course": is_course_list(f),
            "course_counts": course_counts(f) if is_course_list(f) else None,
            "list_dates": ([d for d in list_item_dates(f) if d >= today_dubai()]
                           or list_item_dates(f)) if is_list_article(f) else [],
            "today": today_dubai(),
            "avoid_palette": last_style()[0], "avoid_cover": last_style()[1]}
    files = render_v2(f, content, outdir, country_of(f), URL, style, meta)
    report = qa_report(content, f); print(report)
    with open(os.path.join(outdir, "slide-text.txt"), "w") as fh:
        fh.write(slide_text_dump(content) + "\n\n" + report + "\n")
    with open(os.path.join(outdir, "qa-checklist.txt"), "w") as fh:
        fh.write(report + "\n")
    return files, content, keyword
    if style == "carousel2":  # pre-v2 renderers kept below, not used
        # type-led designer renderer; no blue-grid fallback (wrong style)
        from render_carousel2 import render_carousel2
        files = render_carousel2(f, content, outdir, country_of(f), URL)
        f["_rendered"] = True
        report = qa_report(content, f); print(report)
        with open(os.path.join(outdir, "slide-text.txt"), "w") as fh:
            fh.write(slide_text_dump(content) + "\n\n" + report + "\n")
        with open(os.path.join(outdir, "qa-checklist.txt"), "w") as fh:
            fh.write(report + "\n")
        return files, content, keyword
    try:
        from render_visual import render_visual_carousel
        files = render_visual_carousel(f, content, outdir, country_of(f), URL)
    except Exception as exc:
        print(f"visual renderer failed, falling back to blue-grid: {exc}")
        subprocess.run([sys.executable,
            "styles/skills/insurab-carousel/scripts/render.py",
            os.path.join(outdir, "content.json"), outdir], check=True)
        files = sorted(os.path.join(outdir, x) for x in os.listdir(outdir)
                       if x.endswith(".png"))
    f["_rendered"] = True
    report = qa_report(content, f); print(report)
    with open(os.path.join(outdir, "slide-text.txt"), "w") as fh:
        fh.write(slide_text_dump(content) + "\n\n" + report + "\n")
    with open(os.path.join(outdir, "qa-checklist.txt"), "w") as fh:
        fh.write(report + "\n")
    return files, content, keyword


def _render_carousel_v3(f, content, keyword, outdir):
    """v3 (30 Dec 2026): Khalid's own cover picture cut out and blended,
    rotating hook + cover layout, structure from the post's facts."""
    from render_v3 import render_v3
    try:
        photo = _photo_file(outdir)
    except Exception as exc:
        print(f"v3: no cover picture ({exc}); type-only cover")
        photo = None
    meta = {"cp": sys.modules[__name__], "url": URL, "photo": photo, "single_course": is_single_course(f),
            "money": _money_fact(f), "deadline": deadline_display(f), "type": type_of(f),
            "country": country_of(f), "is_list": is_list_article(f), "is_course": is_course_list(f),
            "course_counts": course_counts(f) if is_course_list(f) else None,
            "today": today_dubai(),
            "avoid_palette": last_style()[0], "avoid_cover": last_style()[1]}
    files = render_v3(f, content, outdir, meta)
    report = qa_report(content, f); print(report)
    with open(os.path.join(outdir, "slide-text.txt"), "w") as fh:
        fh.write("\n\n".join(f.get("_v3", {}).get("texts", [])) + "\n\n" + report + "\n")
    with open(os.path.join(outdir, "qa-checklist.txt"), "w") as fh:
        fh.write(report + "\n")
    return files, content, keyword


def render_table(f, outdir="out"):
    f["_style"] = "table"
    content, keyword = build_table_content(f)
    os.makedirs(outdir, exist_ok=True)
    with open(os.path.join(outdir, "content.json"), "w") as fh:
        json.dump(content, fh, ensure_ascii=False, indent=1)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
    from render_table import render_table_poster
    files = render_table_poster(f, content, outdir, country_of(f), URL)
    f["_rendered"] = True
    report = qa_report(content, f); print(report)
    with open(os.path.join(outdir, "slide-text.txt"), "w") as fh:
        fh.write(slide_text_dump(content) + "\n\n" + report + "\n")
    with open(os.path.join(outdir, "qa-checklist.txt"), "w") as fh:
        fh.write(report + "\n")
    return files, content, keyword

_LAST_STYLE = []
def last_style():
    """(colour, cover graphic) of the last preview, kept by the Worker, so
    two previews in a row never share either. Any problem -> (None, None)."""
    if not _LAST_STYLE:
        raw = last_palette() or ""
        pal, _, cov = raw.partition("|")
        _LAST_STYLE.extend([pal or None, cov or None])
    return tuple(_LAST_STYLE)

def last_palette():
    try:
        req = urllib.request.Request(
            os.environ["WORKER_URL"].rstrip("/") + "/last-style",
            headers={"x-callback-secret": os.environ["CALLBACK_SECRET"],
                     "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) Chrome/120"})
        with urllib.request.urlopen(req, timeout=10) as r:
            name = r.read().decode().strip()
        return name if re.fullmatch(r"[a-z]{3,12}(\|[a-z]{0,12})?", name) else None
    except Exception:
        return None

def main():
    _html = fetch(URL)
    f = facts(_html)
    f["_html"] = _html
    _st = f.get("Status", "").lower()
    if _st.startswith("closed") or (re.search(r"\b(?:applications?|application period|round|call)\s+(?:is |are |has |have )?(?:now )?closed\b", _st)
                                    and not re.search(r"\bnot closed\b|\breopen", _st)):
        print("Article status closed, stopping"); sys.exit(1)
    # A single opportunity whose only stated deadline has passed must
    # not go out as "open" (Nusuk 20 Dec, UTRIP 25 Dec still said Open).
    _dl0 = None if (is_list_article(f) or is_course_list(f)) else _deadline_date(f)
    if _dl0 and _dl0 < today_dubai() and not re.search(
            r"(?i)rolling|year-round|all year|open all|any ?time",
            f.get("Deadline", "") + " " + f.get("Status", "")):
        print(f"Deadline passed ({_dl0.strftime('%d %b %Y').lstrip('0')}), stopping. "
              "Update the post with the new deadline or mark it closed.")
        sys.exit(1)
    if not (f.get("Host") or f.get("Deadline") or f.get("Status")
            or f.get("ListItems") or f.get("CourseList")):
        print("This post has no quick-facts box (Host, Deadline, Status), so the bot "
              "cannot read it safely. Add the facts box to the post, then send it again.")
        sys.exit(1)
    if is_list_article(f) and not [d for d in list_item_dates(f) if d >= today_dubai()]:
        print("Every dated deadline in this list has passed, stopping. "
              "Update the list with new deadlines, then send it again.")
        sys.exit(1)
    if not (is_list_article(f) or is_course_list(f)) and not f.get("Benefits") \
            and not f.get("What it covers") and f.get("Benefits") is not None:
        print("This post has no Benefits section or 'What it covers' fact, so the "
              "poster cannot show what you get. Add a Benefits section, then send it again.")
        sys.exit(1)
    if is_course_list(f) and not (f.get("Eligibility") or f.get("Who can apply") or f.get("Level")):
        print("This course list has no 'Who can apply' or Level fact, so the "
              "eligibility slide would be empty. Add it to the post, then send it again.")
        sys.exit(1)
    # Guides and data studies (no benefits, no eligibility, no list, no
    # host/deadline facts) are not one opportunity: stop with a clear
    # reason instead of a confusing QA failure.
    if not (f.get("Benefits") or f.get("Eligibility") or f.get("ListItems")
            or f.get("CourseList")) and not re.search(
            r"(?i)scholarship|fellowship|internship|award|course|grant|programme|program\b|challenge",
            f.get("Title", "")):
        print("Not an opportunity post (guide or study): no benefits, eligibility, "
              "deadline or list found, so no poster is made. Send an opportunity link.")
        sys.exit(1)
    os.makedirs("out", exist_ok=True)
    if STYLE in ("carousel", "carousel2", "table", "news", "photo"):
        if STYLE == "photo":
            files, _content, keyword = render_photo(f)
        elif STYLE == "table":
            files, _content, keyword = render_table(f)
        elif STYLE == "news":
            files, _content, keyword = render_news(f)
        else:
            files, _content, keyword = render_carousel(f, style=STYLE)
        failed = [(n, d) for n, ok, d in qa_checklist(_content, f) if not ok]
        if failed:
            print("QA FAILED, preview not sent:")
            for name, detail in failed:  # exact failing line(s)
                print(f"  FAIL {name}: {detail}")
            sys.exit(1)
    else:
        raise SystemExit(f"Renderer for style '{STYLE}' is phase 2. Facts OK: {json.dumps(f, default=str)[:300]}")
    from PIL import Image
    jpgs = []
    for x in files:
        y = x.rsplit(".", 1)[0] + ".jpg"
        Image.open(x).convert("RGB").save(y, quality=92); jpgs.append(y)
    images = [base64.b64encode(open(y, "rb").read()).decode() for y in jpgs]
    req = urllib.request.Request(os.environ["WORKER_URL"].rstrip("/") + "/preview-ready",
        data=json.dumps({"job_id": JOB, "images_b64": images, "caption": caption(f, keyword),
                         "note": (f.get("_photo_content") or {}).get("note", ""),
                         "hook": (f.get("_photo_content") or {}).get("pattern", ""),
                         "palette": ("{}|{}".format(f["_graphic"].get("palette", ""), f["_graphic"].get("cover", ""))
                                     if isinstance(f.get("_graphic"), dict) else "")}).encode(),
        headers={"content-type": "application/json", "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
                 "x-callback-secret": os.environ["CALLBACK_SECRET"]})
    print(urllib.request.urlopen(req, timeout=30).read().decode())

if __name__ == "__main__":
    main()
