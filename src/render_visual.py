#!/usr/bin/env python3
"""Insurab carousel v7 (stronger hooks + small blended single photo): real photo, rotating design, new colours per post.

Competitor pattern (inspired, not copied): huge lowercase benefit hook with
italic serif accent word, one badge, low text, one idea per slide.
Every post differs: 3 layout variants chosen by article-URL hash
(0 cream editorial / 1 solid accent / 2 white grid), palette from
country/funder accent + complementary highlight. All variants share the
competitor photo treatment: one faded/desaturated student/campus photo
edge-blended into the right side of the background (no card, no band),
Inter Black tight hook type, @insurab.global top-left corner, category
top-right, deadline bottom-left, slide count + arrow bottom-right.
Real photo: Pixabay API first (when PIXABAY_API_KEY secret is set),
then Openverse API (CC0/BY), Wikimedia Commons (CC0/BY only)
fallback, article og:image last. BY credit recorded in f['_photo'] and
photo-credit.txt; create_post adds it to the caption. Facts only from
create_post.build_content(); nothing invented, not-covered kept.
"""
import colorsys
import hashlib
import html as html_mod
import json
import os
import re
import urllib.parse
import urllib.request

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


def highlight_for(accent_hex):
    """Harmonious marker highlight: warm editorial gold for every accent.
    The serif accent word carries the accent colour; the marker stays a
    consistent warm gold so it never clashes (no coral/green complements)."""
    return "#ffd23f"


# ---------- real photo fetching (license-safe) ----------

def _get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": API_UA,
                                               "Accept": "application/json"})
    return json.loads(urllib.request.urlopen(req, timeout=25).read())


def _photo_queries(f, country):
    """Single student portrait or landmark only (competitor way):
    no group, party or conference photos."""
    qs = []
    if country:
        qs += [f"{country} university campus",
               f"{country} student portrait university",
               f"{country} graduate portrait",
               f"{country} university landmark tower",
               f"{country} university campus landmark"]
    if country.lower() == "europe":
        qs = ["Bruges", "Erasmus", "Vilnius landmarks", "European Parliament building",
              "European university landmark tower"] + qs
    if country.lower() == "qatar":
        qs = ["Qatar University campus landmark",
              "Education City Doha landmark"] + qs
    if country.lower() in ("korea", "south korea"):
        qs = ["Seoul National University", "Korea University graduate portrait",
              "Korea University landmark tower"] + qs
    qs += [f"{country} university" if country else "university campus",
           "graduate student portrait university",
           "university landmark tower campus"]
    return qs


BAD_PHOTO = re.compile(
    r"logo|map|diagram|ranking|infographic|coat of arms|flag of|seal|chart|army|military|"
    r"concert|band|speech|prime minister|president|minister|ambassador|secretary|deputy|consul|envoy|protest|war|"
    r"funeral|signing|ceremony|official|summit|conference|addresses|"
    r"soldier|army|navy|air force|marines|troops|"
    r"audience|inauguration|politician|delegation|meeting|lecture hall|"
    r"group photo|group portrait|group|party|celebration party|crowd|students posing|faculty|professor|board|committee|"
    r"building exterior|aerial|panorama|skyline|eating|archive|roundabout|"
    r"historical|vintage|dpla|portrait of|svalbard|rifle|gun|snow|ski|polar|"
    r"prophecy|painting|engraving|manuscript|etching|\.tiff?$|\b1[0-9]{3}\b|\b19\d\d\b", re.I)
GOOD_PHOTO = re.compile(
    r"graduation|graduate|students|student life|campus life|young|"
    r"smiling|celebrat|throwing caps|gown", re.I)


def _photo_score(title, w, h):
    score = 3 * len(GOOD_PHOTO.findall(title))
    if re.search(r"student portrait|graduate portrait|graduate student|landmark|tower", title, re.I):
        score += 6
    if not re.search(r"student|graduate|landmark|tower|campus|university", title, re.I):
        score -= 4
    if re.search(r"group|party|crowd|students|celebrat", title, re.I):
        score -= 8
    if re.search(r"campus|university|college", title, re.I):
        score += 1
    if h >= w * 0.85:
        score += 2
    return score


def _pixabay_photo(queries, country="", seed=""):
    """Pixabay free API (automation allowed). Key comes only from the
    PIXABAY_API_KEY environment secret; without it this returns None and
    the existing Openverse/Commons fallbacks run unchanged.

    Variety fix: the single highest-scoring hit is the same graduate
    portrait for almost every article, so we collect eligible hits
    across many varied searches (per_page=50), keep one photo per
    photographer, take the top 15 by score, then pick deterministically
    by SHA256(article URL + title). Same article always gets the same
    photo; a different article gets a different person/photo."""
    key = os.environ.get("PIXABAY_API_KEY", "").strip()
    if not key:
        return None
    searches = []
    if country:
        searches += [f"{country} university student",
                     f"{country} graduation student",
                     f"{country} university campus student",
                     f"{country} student library"]
    searches += ["university student graduation",
                 "student library university",
                 "young researcher university",
                 "student campus smiling",
                 "graduate student portrait",
                 "student studying university",
                 "international student university",
                 "university campus student walking"]
    seen, cands = set(), []
    for idx, search in enumerate(dict.fromkeys(searches)):
        params = urllib.parse.urlencode({
            "key": key, "q": search[:100], "image_type": "photo",
            "safesearch": "true", "per_page": 50, "order": "popular",
            "min_width": 900})
        try:
            data = _get_json(f"https://pixabay.com/api/?{params}")
        except Exception as exc:
            print(f"pixabay search failed: {exc}")
            continue
        for hit in data.get("hits", []):
            tags = hit.get("tags", "")
            url = hit.get("largeImageURL") or hit.get("webformatURL")
            hid = hit.get("id") or url
            if not url or hid in seen or BAD_PHOTO.search(tags):
                continue
            seen.add(hid)
            w = hit.get("imageWidth") or hit.get("webformatWidth") or 0
            h = hit.get("imageHeight") or hit.get("webformatHeight") or 0
            if w < 900 or h < 600:
                continue
            score = _photo_score(tags, w, h)
            if country and country.lower() in tags.lower():
                score += 4
            if score < 5:
                continue
            cands.append({"id": hid, "url": url, "source": "Pixabay",
                          "license": "Pixabay Content License",
                          "creator": hit.get("user") or "",
                          "landing": hit.get("pageURL") or "",
                          "title": tags, "_score": score})
    if not cands:
        return None
    # one photo per photographer so the pool is different people,
    # not five shots of the same person
    cands.sort(key=lambda c: (-c["_score"],
                              c["id"] if isinstance(c["id"], int) else 10**12))
    pool, creators = [], set()
    for cand in cands:
        creator = cand["creator"].lower()
        if creator and creator in creators:
            continue
        creators.add(creator)
        pool.append(cand)
        if len(pool) >= 15:
            break
    seed_text = (seed or country or "insurab").strip().lower()
    pick = int(hashlib.sha256(seed_text.encode()).hexdigest(), 16) % len(pool)
    best = pool[pick]
    print(f"pixabay pool={len(pool)} pick={pick} id={best['id']} "
          f"score={best['_score']} tags={best['title']}")
    best.pop("_score", None)
    return best


def _openverse_photo(queries):
    """One search attempt only: anonymous quota is tiny (10/day/IP)."""
    q = urllib.parse.quote(queries[0])
    url = (f"https://api.openverse.org/v1/images/?q={q}"
           "&license=cc0,by&filter_dead=false&page_size=10"
           "&fields=title,url,foreign_landing_url,license,license_version,"
           "creator,width,height")
    data = _get_json(url)
    results = [r for r in data.get("results", [])
               if not BAD_PHOTO.search(r.get("title", ""))]
    results.sort(key=lambda r: -_photo_score(r.get("title", ""),
                                             r.get("width") or 0,
                                             r.get("height") or 0))
    for r in results:
        if (r.get("width") or 0) >= 900 and (r.get("height") or 0) >= 600:
            lic = (r.get("license") or "").upper()
            ver = r.get("license_version") or ""
            return {"url": r["url"], "source": "Openverse",
                    "license": f"CC {lic} {ver}".strip() if lic != "CC0" else "CC0",
                    "creator": r.get("creator") or "",
                    "landing": r.get("foreign_landing_url") or "",
                    "title": r.get("title") or ""}
    return None


SYNONYMS = {"korea": ["korea", "korean", "seoul"], "south korea": ["korea", "korean", "seoul"],
            "qatar": ["qatar", "doha", "education city"],
            "europe": ["bruges", "erasmus", "vilnius", "tartu", "college of europe", "european parliament"],
            "usa": ["usa", "america", "united states"], "uk": ["london", "britain", "england"],
            "uae": ["dubai", "abu dhabi", "emirates"]}

def _commons_photo(queries, country=""):
    """Wikimedia Commons fallback, CC0 / CC BY only (no SA/NC/ND).

    Collects candidates across all queries and picks the most
    student-like (graduation/young/smiling), never officials/ceremonies.
    """
    words = SYNONYMS.get(country.lower(), [country.lower()]) if country else []
    all_cands, seen = [], set()
    for query in queries:
        q = urllib.parse.quote(query + " filetype:bitmap")
        url = ("https://commons.wikimedia.org/w/api.php?action=query&format=json"
               f"&generator=search&gsrsearch={q}&gsrnamespace=6&gsrlimit=20"
               "&prop=imageinfo&iiprop=url%7Csize%7Cextmetadata&iiurlwidth=1280")
        try:
            data = _get_json(url)
        except Exception:
            continue
        for p in (data.get("query", {}).get("pages", {}) or {}).values():
            ii = (p.get("imageinfo") or [{}])[0]
            em = ii.get("extmetadata", {}) or {}
            lic = clean((em.get("LicenseShortName") or {}).get("value", ""))
            if not (lic == "CC0" or lic == "Public domain"
                    or re.fullmatch(r"CC BY( \d\.\d)?", lic)):
                continue
            title = p.get("title", "")
            desc0 = clean((em.get("ImageDescription") or {}).get("value", ""))
            artist0 = clean((em.get("Artist") or {}).get("value", ""))
            if title in seen or BAD_PHOTO.search(title) or re.search(
                    r"army|soldier|military|minister|president|politician|"
                    r"signing ceremony|official visit",
                    desc0[:300] + " " + artist0, re.I):
                continue
            if (ii.get("width") or 0) < 800 or (ii.get("height") or 0) < 520:
                continue
            seen.add(title)
            artist = clean((em.get("Artist") or {}).get("value", ""))
            score = _photo_score(title, ii["width"], ii["height"])
            desc = clean((em.get("ImageDescription") or {}).get("value", ""))
            country_match = bool(words) and any(
                w in (title + " " + desc).lower() for w in words)
            if country_match:
                score += 4
                if re.search(r"university|campus|college|landmark|gate|tower|city hall|building|architecture",
                             title + " " + desc, re.I):
                    score += 6
            if country.lower() == "europe" and "dubai" in title.lower():
                continue
            all_cands.append({"url": ii.get("thumburl") or ii.get("url"),
                              "source": "Wikimedia Commons", "license": lic,
                              "creator": artist[:80],
                              "landing": ii.get("descriptionurl", ""),
                              "title": title.replace("File:", ""),
                              "_score": score, "_cm": country_match})
        # good enough: country-matched student photo found
        if any(c["_cm"] and c["_score"] >= 14 for c in all_cands):
            break
    if not all_cands:
        return None
    # relevant country photo beats a generic student photo; a weak
    # generic photo is worse than the article featured image fallback
    all_cands.sort(key=lambda c: (not c["_cm"], -c["_score"]))
    best = all_cands[0]
    if (words and not best["_cm"]) or best["_score"] < 5:
        print(f"commons photo rejected (score={best['_score']} cm={best['_cm']}): {best['title']}")
        return None
    print(f"commons photo score={best['_score']} cm={best['_cm']} "
          f"title={best['title']}")
    best.pop("_score", None); best.pop("_cm", None)
    return best


def download_image(url, dest, min_w=700):
    if not url:
        return None
    try:
        ua = API_UA if "wikimedia.org" in url else UA
        data = None
        for attempt in range(3):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": ua})
                data = urllib.request.urlopen(req, timeout=30).read()
                break
            except Exception:
                if attempt == 2:
                    raise
                import time; time.sleep(4 * (attempt + 1))
        raw = dest + ".raw"
        with open(raw, "wb") as fh:
            fh.write(data)
        from PIL import Image
        im = Image.open(raw).convert("RGB")
        os.remove(raw)
        if im.width < min_w:
            return None
        im.save(dest, quality=90)
        return dest
    except Exception as exc:
        print(f"image download failed: {exc}")
        return None


def fetch_real_photo(f, country, outdir, url=""):
    """Returns (path, credit_dict). Falls back to article og:image."""
    queries = _photo_queries(f, country)
    credit = None
    seed = (url or f.get("ArticleUrl", "")) + "|" + f.get("Title", "")
    for finder in (_pixabay_photo, _openverse_photo, _commons_photo):
        try:
            if finder is _pixabay_photo:
                credit = finder(queries, country, seed)
            elif finder is _openverse_photo:
                credit = finder(queries)
            else:
                credit = finder(queries, country)
        except Exception as exc:
            print(f"photo search {finder.__name__} failed: {exc}")
            credit = None
        if credit:
            path = download_image(credit["url"],
                                  os.path.join(outdir, "photo.jpg"))
            if path:
                print(f"photo: {credit['source']} {credit['license']} "
                      f"{credit['title']} by {credit['creator']} "
                      f"{credit['landing']}")
                return path, credit
            credit = None
    return None, None


# ---------- photo treatments per variant ----------

def _crop_cover(im, w, h, focus_y=0.38):
    scale = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * scale) + 1, int(im.height * scale) + 1))
    x = (im.width - w) // 2
    y = int((im.height - h) * focus_y)
    return im.crop((x, y, x + w, y + h))


def _blend_alpha(w, h, peak=238):
    """Edge-faded alpha: transparent on the left, full on the right,
    soft fade at top and bottom so the photo melts into the background."""
    from PIL import Image, ImageFilter
    small_w, small_h = 160, 200
    alpha = Image.new("L", (small_w, small_h), 0)
    px = alpha.load()
    for y in range(small_h):
        fy = min(1.0, y / 34.0) * min(1.0, (small_h - y) / 30.0)
        for x in range(small_w):
            fx = min(1.0, max(0.0, (x - 55) / 80.0)) ** 1.6
            px[x, y] = int(peak * fx * fy)
    return alpha.resize((w, h)).filter(ImageFilter.GaussianBlur(6))


def treat_photo(src, outdir, accent, variant):
    """One treatment for every variant (competitor style): faded,
    desaturated real photo blended into the right side of the slide
    background. No card, no band, no arch. Text on the left wins.
    Returns (cover_path, cta_path)."""
    from PIL import Image, ImageOps, ImageEnhance
    im = Image.open(src).convert("RGB")
    accent_rgb = tuple(int(accent[i:i + 2], 16) for i in (1, 3, 5))
    # background the photo melts into, per variant
    bg = {0: tuple(int(CREAM[i:i + 2], 16) for i in (1, 3, 5)),
          1: accent_rgb,
          2: (253, 252, 248)}[variant]

    def blended(w, h, peak):
        base = _crop_cover(im, w, h, focus_y=0.32)
        # desaturate hard, then tint shadows toward accent / lights to bg
        gray = ImageEnhance.Contrast(ImageOps.grayscale(base)).enhance(1.05)
        duo = ImageOps.colorize(gray, black=accent_rgb, white=bg,
                                mid=tuple((a + b) // 2 for a, b in
                                          zip(accent_rgb, bg)))
        # keep a whisper of real colour so it still reads as a photo
        soft = Image.blend(duo, ImageEnhance.Color(base).enhance(0.15), 0.14)
        soft.putalpha(_blend_alpha(w, h, peak))
        return soft

    cover = os.path.join(outdir, "photo-cover.png")
    blended(460, 820, 198).save(cover)
    cta = os.path.join(outdir, "photo-cta.png")
    blended(420, 760, 175).save(cta)
    return cover, cta


CSS = """
@font-face{font-family:Inter;src:url(__FONTS__/Inter.ttf);font-weight:100 900}
@font-face{font-family:SerifIt;src:url(__FONTS__/NotoSerifDisplay-BoldItalic.ttf);font-style:italic}
*{margin:0;padding:0;box-sizing:border-box;font-family:Inter,sans-serif}
body{background:#ddd}
.slide{width:1080px;height:1350px;position:relative;overflow:hidden;display:flex;flex-direction:column;padding:52px 64px 44px}
.head{width:100%;display:flex;justify-content:space-between;align-items:flex-start;z-index:8}
.brand{display:flex;align-items:center;gap:7px}
.brand img{height:21px;opacity:.85}.brand span{font-weight:700;font-size:19px;letter-spacing:.4px;text-transform:lowercase;opacity:.82}
.category{max-width:540px;text-align:right;font-size:17px;font-weight:700;letter-spacing:3px;
 text-transform:uppercase;line-height:1.5;opacity:.66}
.eyebrow{display:none}
h1{margin-top:86px;font-size:124px;line-height:.96;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8;max-width:900px}
.serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;letter-spacing:-1px}
.mark{background:linear-gradient(transparent 56%,__HL__ 56%,__HL__ 94%,transparent 94%);padding:0 10px}
h1.hook-long{font-size:104px}h1.hook-xlong{font-size:90px;letter-spacing:-3px}
.sub{margin-top:38px;font-size:35px;font-weight:650;line-height:1.35;max-width:660px;z-index:8}
.badge{position:absolute;z-index:9;width:218px;height:218px;border-radius:50%;display:flex;flex-direction:column;
 align-items:center;justify-content:center;text-align:center;transform:rotate(8deg);padding:24px;
 box-shadow:0 24px 48px rgba(0,0,0,.28)}
.badge b{font-size:43px;font-weight:900;letter-spacing:-1px;line-height:1.05}
.badge small{font-size:21px;font-weight:700;letter-spacing:2px;text-transform:uppercase;margin-top:8px}
.foot{margin-top:auto;display:flex;justify-content:space-between;align-items:center;z-index:8;
 padding-top:26px;font-size:25px;font-weight:700;letter-spacing:2px;text-transform:uppercase}
.foot .arrow{font-size:52px;line-height:1;letter-spacing:0}
.foot .count{display:flex;align-items:center;gap:22px;white-space:nowrap;margin-left:auto;padding-left:40px}
h2{margin-top:86px;font-size:98px;line-height:.98;font-weight:900;letter-spacing:-4px;text-transform:lowercase;z-index:8}
.rows{margin-top:58px;z-index:8;display:flex;flex-direction:column}
.row{display:flex;gap:36px;align-items:flex-start}
.row .n{font-family:SerifIt,serif;font-style:italic;font-size:58px;line-height:1;min-width:86px}
.row h3{font-size:46px;font-weight:850;letter-spacing:-1px;line-height:1.12;text-transform:lowercase;letter-spacing:-.5px}
.row p{margin-top:10px;font-size:30px;font-weight:500;line-height:1.35;opacity:.85;max-width:740px}
.note{margin-top:36px;padding-left:8px;z-index:8;font-size:29px;font-weight:700}
.note .serif{font-size:34px}
.date-row .when{font-family:SerifIt,serif;font-style:italic;font-size:52px;min-width:330px;line-height:1.05}
.cta{align-items:flex-start}
.cta .big{margin-top:110px;font-size:130px;line-height:.96;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8}
.cta .kw{position:relative;display:inline-block;margin-top:44px;font-size:92px;font-weight:800;padding:22px 52px;
 border-radius:999px;transform:rotate(-2deg);z-index:8}
.cta p{position:relative;z-index:8;margin-top:50px;font-size:35px;font-weight:600;line-height:1.4;max-width:760px;z-index:8}
.photo{position:absolute;z-index:1}
/* ---- variant 0: cream editorial ---- */
.v0{background:__CREAM__;color:__INK__}
.v0 .grain{position:absolute;inset:0;opacity:.5;background-image:radial-gradient(rgba(22,19,14,.07) 1.2px,transparent 1.3px);background-size:26px 26px}
.v0 .eyebrow,.v0 .serif,.v0 .row .n,.v0 .date-row .when,.v0 .foot .arrow{color:__ACCENT__}
.photo{right:-8px;bottom:110px;width:460px;height:820px}
.v0 .badge{left:64px;bottom:170px;background:__ACCENT__;color:#fff}
.v0 .foot{border-top:3px solid rgba(22,19,14,.85)}
.v0 .row{padding:46px 0;border-top:2px solid rgba(22,19,14,.28)}
.v0 .row:last-child{border-bottom:2px solid rgba(22,19,14,.28)}
.v0 .date-row.hot .when{background:__HL__;padding:4px 16px;border-radius:10px;color:__INK__}
.v0.cta .kw{background:__INK__;color:__CREAM__}.v0.cta .kw .serif{color:__HL__}
/* ---- variant 1: solid accent ---- */
.v1{background:__ACCENT__;color:#fff}
.v1 .category{color:#fff}.v1 .eyebrow{color:__HL__}
.v1 .serif{color:__HL__}.v1 .mark{background:linear-gradient(transparent 56%,rgba(0,0,0,.38) 56%,rgba(0,0,0,.38) 94%,transparent 94%)}
.v1 .badge{left:64px;bottom:170px;background:__HL__;color:__INK__}
.v1 .foot{border-top:3px solid rgba(255,255,255,.75);text-shadow:0 2px 14px rgba(0,0,0,.45)}
.v1 .foot .arrow{color:__HL__}
.v1 .rows{gap:26px}
.v1 .row{background:rgba(255,255,255,.13);border:2px solid rgba(255,255,255,.28);border-radius:34px;padding:42px 44px}
.v1 .row .n{color:__HL__}
.v1 .date-row .when{color:__HL__}.v1 .date-row.hot{background:#fff;color:__INK__}
.v1 .date-row.hot .when{color:__ACCENT__}
.v1.cta .kw{background:#fff;color:__INK__}.v1.cta .kw .serif{color:__ACCENT__}
.cta .photo{right:-8px;bottom:110px;width:420px;height:760px}
/* ---- variant 2: white grid, blended photo ---- */
.v2{background:#fdfcf8;color:__INK__}
.v2 .grain{position:absolute;inset:0;background-image:linear-gradient(rgba(22,19,14,.06) 2px,transparent 2px),linear-gradient(90deg,rgba(22,19,14,.06) 2px,transparent 2px);background-size:72px 72px}
.v2 .eyebrow,.v2 .serif,.v2 .row .n,.v2 .date-row .when,.v2 .foot .arrow{color:__ACCENT__}
.v2 h1{font-size:116px}

.v2 .badge{left:64px;bottom:170px;background:__HL__;color:__INK__;width:198px;height:198px}
.v2 .sub{max-width:900px}
.v2 .foot{border-top:3px solid __ACCENT__}
.v2 .rows{gap:26px}
.v2 .row{background:#fff;border:2px solid rgba(22,19,14,.14);border-left:16px solid __ACCENT__;
 border-radius:28px;padding:42px 44px;box-shadow:0 16px 34px rgba(22,19,14,.08)}
.v2 .row:nth-child(2){border-left-color:__HL__}
.v2 .date-row.hot{background:__HL__}
.v2.cta .kw{background:__ACCENT__;color:#fff}.v2.cta .kw .serif{color:__HL__}
"""


def head(i, n, variant, category=""):
    logo_name = "insurab-logo-white.png" if variant == 1 else "insurab-logo.png"
    logo = file_url(os.path.join(ASSETS, logo_name))
    return (f'<div class="head"><div class="brand"><img src="{logo}">'
            f'<span>@insurab.global</span></div>'
            f'<div class="category">{esc(category)}</div></div>')


def foot(left, i=0, n=0):
    count = f"{i:02d} / {n:02d}" if i else ""
    return (f'<div class="foot"><span>{esc(left)}</span>'
            f'<span class="count">{count}'
            f'<span class="arrow">&#10230;</span></span></div>')


def hook_html(content, country):
    """v7 hook engine text from create_post ([[accent]] = one serif word).
    Falls back to the v5 formula if no engine hook is present."""
    hook = content["slides"][0]
    eng = hook.get("hook") or {}
    if eng.get("text"):
        text = esc(eng["text"].lower())
        text = re.sub(r"\[\[(.+?)\]\]",
                      r'<span class="serif mark">\1</span>', text)
        return text, (eng.get("badge_top", ""), eng.get("badge_bottom", ""))
    pill = hook.get("pill", "").lower()
    level = "master's" if "master" in pill else \
        "phd" if "phd" in pill else \
        "bachelor's" if "bachelor" in pill else "studies"
    place = (country or "").lower()
    money = clean(hook.get("line2", "")).rstrip(".")
    if place and money and re.search(r"[€$£¥\d]", money):
        return (f'{esc(place)} will <span class="serif mark">pay</span> '
                f'for your {esc(level)}.'), (money.split(" a ")[0], "a month")
    if place:
        return (f'study in {esc(place)}, '
                f'<span class="serif mark">funded</span>.'), ("funded", "support")
    line1 = clean(hook.get("line1", "study abroad")).rstrip(".").lower()
    return f'{esc(line1)}, <span class="serif mark">funded</span>.', ("funded", "support")


def cover_slide(f, content, i, n, photo, country, variant):
    hook = content["slides"][0]
    title, (badge_top, badge_bottom) = hook_html(content, country)
    eyebrow = clean(hook.get("pill", ""))
    sub = short_words(hook.get("sub", ""), 13)
    badge = ""
    if badge_top:
        badge = (f'<div class="badge"><b>{esc(short_words(badge_top, 3))}</b>'
                 f'<small>{esc(badge_bottom)}</small></div>')
    img = f'<img class="photo" src="{file_url(photo)}">' if photo else ""
    deadline = clean(hook.get("date", ""))
    if deadline.lower().startswith("expected"):
        foot_left = deadline.lower()
    elif deadline and deadline.upper() != "OPEN NOW":
        foot_left = f"deadline {deadline.lower()}"
    else:
        foot_left = "insurab.com"
    plain_len = len(clean(re.sub(r"<[^>]+>", "", title)))
    h1_class = "hook-xlong" if plain_len > 42 else \
        "hook-long" if plain_len > 32 else ""
    return f"""<section class="slide v{variant}"><div class="grain"></div>{img}
{head(i, n, variant, eyebrow)}
<h1 class="{h1_class}">{title}</h1>{badge}
<div class="sub">{esc(sub)}</div>
{foot(foot_left, i, n)}</section>"""


def rows_slide(s, i, n, deadline, variant):
    plain = clean(s.get("plain", "")).lower()
    accent = clean(s.get("accent", "")).lower()
    rows = s.get("rows", [])
    main, extra = rows[:3], rows[3:]
    body = ""
    for r in main:
        body += (f'<div class="row"><div class="n">{esc(clean(r.get("n", "")))}</div>'
                 f'<div><h3>{esc(clean(r.get("b", "")).lower())}</h3>'
                 f'<p>{esc(short_words(r.get("s", ""), 10))}</p></div></div>')
    note = ""
    for r in extra:  # honest not-covered line, never dropped
        note += (f'<div class="note"><span class="serif">{esc(clean(r.get("b", "")).lower())}:</span> '
                 f'{esc(short_words(r.get("s", ""), 11))}</div>')
    eyebrow = clean(s.get("pill", "")) or "the details"
    return f"""<section class="slide v{variant}"><div class="grain"></div>
{head(i, n, variant, eyebrow)}
<h2>{esc(plain)} <span class="serif mark">{esc(accent)}</span></h2>
<div class="rows">{body}</div>{note}
{foot("deadline " + deadline.lower() if deadline else "insurab.com", i, n)}</section>"""


def dates_slide(s, i, n, deadline, variant):
    body = ""
    for r in s.get("rows", [])[:3]:
        hot = "hot" if r.get("tag", ["", ""])[1].lower() == "deadline" else ""
        body += (f'<div class="row date-row {hot}"><div class="when">{esc(clean(r.get("b", "")).lower())}</div>'
                 f'<div><h3>{esc(clean(r.get("s", "")).lower())}</h3></div></div>')
    return f"""<section class="slide v{variant}"><div class="grain"></div>
{head(i, n, variant, "save this post")}
<h2>key <span class="serif mark">dates</span></h2>
<div class="rows">{body}</div>
{foot("deadline " + deadline.lower() if deadline else "insurab.com", i, n)}</section>"""


def cta_slide(s, i, n, photo, variant):
    kw = clean(s.get("keyword", "GUIDE")).lower()
    img = f'<img class="photo" src="{file_url(photo)}">' if photo else ""
    return f"""<section class="slide cta v{variant}"><div class="grain"></div>{img}
{head(i, n, variant, "want the link?")}
<div class="big">comment<br><span class="serif mark">this word</span></div>
<div class="kw">&ldquo;<span class="serif">{esc(kw)}</span>&rdquo;</div>
<p>i&rsquo;ll dm you the full insurab guide.</p>
{foot("insurab.com", i, n)}</section>"""


def render_visual_carousel(f, content, outdir, country="", url=""):
    os.makedirs(outdir, exist_ok=True)
    accent = content.get("theme") or "#1c3f94"
    hl = highlight_for(accent)
    variant = variant_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    photo_src, credit = fetch_real_photo(f, country, outdir, url)
    f["_photo"] = credit
    f["_variant"] = variant
    if credit:
        with open(os.path.join(outdir, "photo-credit.txt"), "w") as fh:
            fh.write(json.dumps(credit, indent=1))
    cover_photo = cta_photo = None
    if photo_src:
        try:
            cover_photo, cta_photo = treat_photo(photo_src, outdir,
                                                 accent, variant)
        except Exception as exc:
            print(f"photo treatment failed: {exc}")
    print(f"carousel v7 variant={variant} accent={accent} highlight={hl} "
          f"photo={credit['source'] if credit else 'none'}")
    slides = content["slides"]
    n = len(slides)
    deadline = clean(slides[0].get("date", ""))
    sections = []
    for i, s in enumerate(slides, 1):
        if s["type"] == "hook":
            sections.append(cover_slide(f, content, i, n, cover_photo,
                                        country, variant))
        elif s["type"] == "dates":
            sections.append(dates_slide(s, i, n, deadline, variant))
        elif s["type"] == "cta":
            sections.append(cta_slide(s, i, n, cta_photo, variant))
        else:
            sections.append(rows_slide(s, i, n, deadline, variant))
    css = (CSS.replace("__FONTS__", file_url(os.path.join(ASSETS, "fonts")))
              .replace("__CREAM__", CREAM).replace("__INK__", INK)
              .replace("__HL__", hl).replace("__ACCENT__", accent))
    html = (f"<!doctype html><html><head><meta charset='utf-8'>"
            f"<style>{css}</style></head><body>{''.join(sections)}</body></html>")
    html_path = os.path.join(outdir, "carousel-v7.html")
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
        els = page.query_selector_all(".slide")
        for i, el in enumerate(els, 1):
            path = os.path.join(outdir, f"post-{i}.png")
            el.screenshot(path=path)
            files.append(path)
        browser.close()
    return files
