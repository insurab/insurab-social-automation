#!/usr/bin/env python3
"""Insurab carousel v8 (stronger hooks + small blended single photo): real photo, rotating design, new colours per post.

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
    """Destination first: city/landmark/campus of the place itself.
    A generic graduate portrait is the last resort, not the default."""
    c = country.lower()
    if c == "japan":
        return ["Tokyo skyline", "Kyoto temple street", "University of Tokyo campus",
                "Tokyo university campus", "Japan city skyline"]
    if c == "europe":
        return ["Bruges canal old town", "European old town street",
                "European university campus building", "Vilnius old town",
                "Europe city skyline"]
    if c == "qatar":
        return ["Doha skyline", "Education City Doha architecture",
                "Qatar University campus"]
    if c in ("korea", "south korea"):
        return ["Seoul skyline", "Seoul National University campus",
                "Korea university campus building"]
    qs = []
    if country:
        qs += [f"{country} city skyline", f"{country} landmark",
               f"{country} university campus building",
               f"{country} old town street"]
    qs += ["university campus building architecture", "city skyline university"]
    return qs


BAD_PHOTO = re.compile(
    r"logo|map|diagram|ranking|infographic|coat of arms|flag of|seal|chart|army|military|"
    r"concert|band|speech|prime minister|president|minister|ambassador|secretary|deputy|consul|envoy|protest|war|"
    r"funeral|signing|ceremony|official|summit|conference|addresses|"
    r"soldier|army|navy|air force|marines|troops|"
    r"audience|inauguration|politician|delegation|meeting|lecture hall|"
    r"group photo|group portrait|group|party|celebration party|crowd|students posing|faculty|professor|board|committee|"
    r"aerial|panorama|eating|archive|roundabout|"
    r"historical|vintage|dpla|portrait of|svalbard|rifle|gun|snow|ski|polar|"
    r"wdl\d|library of congress|prophecy|painting|engraving|manuscript|etching|\.tiff?$|\b1[0-9]{3}\b|\b19\d\d\b", re.I)
GOOD_PHOTO = re.compile(
    r"graduation|graduate|students|student life|campus life|young|"
    r"smiling|celebrat|throwing caps|gown", re.I)


def _photo_score(title, w, h):
    score = 0
    if re.search(r"skyline|landmark|temple|canal|old town|architecture|"
                 r"campus|university building|city", title, re.I):
        score += 8
    if re.search(r"student|campus life|library", title, re.I):
        score += 3
    if re.search(r"portrait|graduate|gown|smiling at camera|pose", title, re.I):
        score -= 7  # generic person-in-gown look: avoid
    if re.search(r"group|party|crowd|celebrat", title, re.I):
        score -= 8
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
    searches = list(queries)
    if country:
        searches += [f"{country} city", f"{country} university campus"]
    searches += ["university campus architecture", "old town street europe",
                 "city skyline"]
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
            if score < 4:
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


SYNONYMS = {"japan": ["japan", "tokyo", "kyoto"],
            "korea": ["korea", "korean", "seoul"], "south korea": ["korea", "korean", "seoul"],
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
        if any(c["_cm"] and c["_score"] >= 12 for c in all_cands):
            break
    if not all_cands:
        return None
    # relevant country photo beats a generic student photo; a weak
    # generic photo is worse than the article featured image fallback
    all_cands.sort(key=lambda c: (not c["_cm"], -c["_score"]))
    best = all_cands[0]
    if (words and not best["_cm"]) or best["_score"] < 0:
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
    """Photo position differs per layout (not just a recolour):
    v0 faded blend right, v1 full-colour arch card top-right,
    v2 full-height photo band on the left. Returns (cover, cta)."""
    from PIL import Image, ImageOps, ImageEnhance, ImageDraw
    im = Image.open(src).convert("RGB")
    accent_rgb = tuple(int(accent[i:i + 2], 16) for i in (1, 3, 5))
    bg = {0: tuple(int(CREAM[i:i + 2], 16) for i in (1, 3, 5)),
          1: accent_rgb, 2: (244, 247, 240)}[variant]

    def blended(w, h, peak):
        base = _crop_cover(im, w, h, focus_y=0.32)
        gray = ImageEnhance.Contrast(ImageOps.grayscale(base)).enhance(1.05)
        duo = ImageOps.colorize(gray, black=accent_rgb, white=bg,
                                mid=tuple((a + b) // 2 for a, b in
                                          zip(accent_rgb, bg)))
        soft = Image.blend(duo, ImageEnhance.Color(base).enhance(0.35), 0.30)
        soft.putalpha(_blend_alpha(w, h, peak))
        return soft

    def arch(w, h):
        base = ImageEnhance.Color(_crop_cover(im, w, h, focus_y=0.35)).enhance(1.05)
        mask = Image.new("L", (w, h), 0)
        d = ImageDraw.Draw(mask)
        d.rounded_rectangle([0, 0, w, h], radius=w // 2, fill=255)
        d.rectangle([0, h // 2, w, h], fill=255)
        base.putalpha(mask)
        return base

    def band(w, h):
        # clear full photo, fade only at the right edge into background
        from PIL import Image as _Im, ImageFilter as _F
        base = ImageEnhance.Color(_crop_cover(im, w, h, focus_y=0.4)).enhance(1.05)
        alpha = _Im.new("L", (160, 8), 0)
        px = alpha.load()
        for x in range(160):
            v = 255 if x < 118 else int(255 * max(0.0, 1 - (x - 118) / 42.0))
            for y in range(8):
                px[x, y] = v
        base.putalpha(alpha.resize((w, h)).filter(_F.GaussianBlur(4)))
        return base

    cover = os.path.join(outdir, "photo-cover.png")
    cta = os.path.join(outdir, "photo-cta.png")
    if variant == 1:
        arch(350, 460).save(cover); arch(260, 340).save(cta)
    elif variant == 2:
        band(470, 1350).save(cover); band(470, 1350).save(cta)
    else:
        blended(520, 900, 215).save(cover); blended(460, 820, 190).save(cta)
    return cover, cta


CSS = """
@font-face{font-family:Inter;src:url(__FONTS__/Inter.ttf);font-weight:100 900}
@font-face{font-family:SerifIt;src:url(__FONTS__/NotoSerifDisplay-BoldItalic.ttf);font-style:italic}
*{margin:0;padding:0;box-sizing:border-box;font-family:Inter,sans-serif}
body{background:#ddd}
.slide{width:1080px;height:1350px;position:relative;overflow:hidden;display:flex;flex-direction:column;padding:52px 64px 64px}
.head{width:100%;display:flex;justify-content:space-between;align-items:flex-start;z-index:8}
.brand{display:flex;align-items:center;gap:7px}
.brand img{height:21px;opacity:.85}.brand span{font-weight:700;font-size:19px;letter-spacing:.4px;text-transform:lowercase;opacity:.82}
.category{max-width:540px;text-align:right;font-size:18px;font-weight:800;letter-spacing:3px;text-transform:uppercase;line-height:1.5;opacity:.75}
h1{margin-top:70px;font-size:118px;line-height:.97;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8;max-width:920px}
.serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;letter-spacing:-1px}
/* yellow appears ONLY here: the single highlighted hook word/number */
.mark{background:linear-gradient(transparent 54%,__HL__ 54%,__HL__ 96%,transparent 96%);padding:0 10px}
h1.hook-long{font-size:100px}h1.hook-xlong{font-size:88px;letter-spacing:-3px}
.sub{margin-top:34px;font-size:38px;font-weight:650;line-height:1.35;max-width:700px;z-index:8}
.bignum{margin-top:auto;z-index:8;display:flex;align-items:baseline;gap:26px}
.bignum b{font-size:190px;font-weight:900;letter-spacing:-8px;line-height:.9}
.bignum span{font-size:32px;font-weight:750;line-height:1.25;max-width:400px;text-transform:lowercase}
.foot{flex-shrink:0;margin-top:34px;display:flex;justify-content:space-between;align-items:center;z-index:8;padding-top:24px;font-size:25px;font-weight:700;letter-spacing:2px;text-transform:uppercase}
.foot .arrow{font-size:52px;line-height:1;letter-spacing:0}
.foot .close-mark{font-size:30px;line-height:1}
.foot .count{display:flex;align-items:center;gap:22px;white-space:nowrap;margin-left:auto;padding-left:40px}
h2{flex-shrink:0;margin-top:44px;font-size:94px;line-height:.98;font-weight:900;letter-spacing:-4px;text-transform:lowercase;z-index:8}
h2 .serif{color:__ACCENT__}
.rows{margin-top:36px;z-index:8;display:flex;flex-direction:column;flex:1;min-height:0;justify-content:space-evenly}
.row{display:flex;gap:34px;align-items:flex-start}
.row .n{font-family:SerifIt,serif;font-style:italic;font-size:56px;line-height:1;min-width:82px;color:__ACCENT__}
.row h3{font-size:50px;font-weight:850;line-height:1.12;text-transform:lowercase;letter-spacing:-.5px}
.row p{margin-top:10px;font-size:37px;font-weight:550;line-height:1.38;opacity:.88;max-width:780px}
.docs{flex-shrink:0;margin-top:20px;z-index:8}
.docs .docs-title{font-size:22px;font-weight:800;letter-spacing:3px;text-transform:uppercase;opacity:.7;margin-bottom:16px}
.chips{display:flex;flex-wrap:wrap;gap:14px}
.chip{font-size:29px;font-weight:700;padding:14px 26px;border-radius:999px;border:3px solid __ACCENT__}
.bigstrip{margin-top:30px;z-index:8;display:flex;align-items:baseline;gap:22px}
.bigstrip b{font-size:110px;font-weight:900;letter-spacing:-5px;line-height:.9;color:__ACCENT__}
.bigstrip span{font-size:31px;font-weight:750;text-transform:lowercase}
.saveprompt{margin-top:20px;z-index:8;font-size:34px;font-weight:800;line-height:1.35}
.warning{margin-top:22px;z-index:8;align-self:flex-start;font-size:32px;font-weight:800;line-height:1.3;padding:18px 28px;border-radius:22px;background:#f7f1e3;color:#7a2e3f;border:3px solid currentColor;max-width:760px}
.v0 .warning,.v2 .warning{background:#fff;color:__ACCENT__}
.date-row .dnote{margin-top:8px;font-size:26px;font-weight:650;opacity:.68}
.date-row{align-items:baseline}
.date-row .when{font-family:SerifIt,serif;font-style:italic;font-size:47px;line-height:1.08;min-width:0}
.date-row .dlabel{font-size:24px;font-weight:800;letter-spacing:2.5px;text-transform:uppercase;opacity:.72;margin-bottom:8px}
.date-row.hot .when{color:__ACCENT__}
.cta .big{max-width:620px;margin-top:80px;font-size:124px;line-height:.97;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8}
.cta .kw{display:inline-block;align-self:flex-start;max-width:100%;margin-top:48px;font-size:104px;font-weight:850;padding:30px 68px;border-radius:999px;transform:rotate(-2deg);z-index:8;background:#f7f1e3;color:__ACCENT__;box-shadow:0 18px 40px rgba(22,19,14,.18)}
.cta p{position:relative;z-index:8;margin-top:52px;font-size:38px;font-weight:650;line-height:1.4;max-width:800px}
.cta .path{max-width:640px;margin-top:26px;z-index:8;font-size:34px;font-weight:800;letter-spacing:.5px}
.photo{position:absolute;z-index:1}
/* ---- v0: cream editorial, blended destination photo right, ruled rows ---- */
.v0{background:__CREAM__;color:__INK__}
.v0 .grain{position:absolute;inset:0;opacity:.5;background-image:radial-gradient(rgba(22,19,14,.07) 1.2px,transparent 1.3px);background-size:26px 26px}
.v0 .serif,.v0 .foot .arrow{color:__ACCENT__}
.v0 .photo{right:-8px;bottom:100px;width:520px;height:900px}
.v0 .cta-photo{right:-8px;bottom:100px;width:460px;height:820px}
.v0 .bignum b{color:__ACCENT__}
.v0 .foot{border-top:3px solid rgba(22,19,14,.85)}
.v0 .row{padding:38px 0;border-top:2px solid rgba(22,19,14,.28)}
.v0 .row:last-child{border-bottom:2px solid rgba(22,19,14,.28)}
/* ---- v1: warm solid, arch photo card, offset white cards ---- */
.v1{background:__ACCENT__;color:#fff}
.v1 .category{color:#fff}
.v1 h2 .serif,.v1 .row .n{color:#fff}
.v1 .mark{background:linear-gradient(transparent 54%,rgba(0,0,0,.42) 54%,rgba(0,0,0,.42) 96%,transparent 96%)}
.v1 .photo{right:48px;top:210px;width:350px;height:460px;transform:rotate(3deg);filter:drop-shadow(0 30px 50px rgba(0,0,0,.35))}
.v1 .cta-photo{right:48px;bottom:170px;top:auto;width:260px;height:340px;transform:rotate(3deg);filter:drop-shadow(0 30px 50px rgba(0,0,0,.35))}
.v1 h1{max-width:600px;font-size:100px}
.v1 .sub{max-width:540px}
.v1 .bignum b{color:#fff}
.v1 .foot{border-top:3px solid rgba(255,255,255,.75)}
.v1 .rows{gap:20px;justify-content:center}
.v1 .row{background:rgba(255,255,255,.96);color:__INK__;border-radius:36px;padding:30px 40px}
.v1 .row .n{color:__ACCENT__}
.v1 .chip{border-color:#fff;color:#fff}
.v1 .bigstrip b{color:#fff}
.v1 .date-row.hot .when{color:__INK__}
.v1 .cta .kw{background:#f7f1e3;color:__ACCENT__}
.v1 .cta .big .serif{color:#fff}
/* v1 inner slides cream (solid only cover+CTA, maroon not heavy) */
.v1.inner-cream{background:#f7f1e3;color:__INK__}
.v1.inner-cream .category{color:__INK__}
.v1.inner-cream h2 .serif{color:__ACCENT__}
.v1.inner-cream .row{background:#fff;box-shadow:0 14px 30px rgba(22,19,14,.08)}
.v1.inner-cream .chip{border-color:__ACCENT__;color:__INK__}
.v1.inner-cream .bigstrip b{color:__ACCENT__}
.v1.inner-cream .foot{border-top:3px solid rgba(22,19,14,.85)}
.v1.inner-cream .warning{background:#fff;color:__ACCENT__}
/* ---- v2: light sage split, photo band left, grid cards ---- */
.v2{background:#f4f7f0;color:__INK__}
.v2 .grain{position:absolute;inset:0;background-image:linear-gradient(rgba(22,19,14,.05) 2px,transparent 2px),linear-gradient(90deg,rgba(22,19,14,.05) 2px,transparent 2px);background-size:72px 72px}
.v2 .serif,.v2 .foot .arrow{color:__ACCENT__}
.v2 .photo{left:0;top:0;width:470px;height:1350px}
.v2 .cta-photo{left:0;top:0;width:470px;height:1350px}
.v2 .content{margin-left:430px;display:flex;flex-direction:column;flex:1;z-index:8}
.v2 h1{font-size:96px;max-width:600px}
.v2 .sub{max-width:580px;font-size:35px}
.v2 .bignum{flex-direction:column;align-items:flex-start;gap:8px}.v2 .bignum b{font-size:140px;color:__ACCENT__}
.v2 .foot{border-top:3px solid __ACCENT__}
.v2 .rows{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-content:space-evenly}
.v2 .row-wide{grid-column:1/-1}
.v2 .row{background:#fff;border:2px solid rgba(22,19,14,.12);border-top:14px solid __ACCENT__;border-radius:28px;padding:28px 34px;flex-direction:column;gap:16px;box-shadow:0 16px 34px rgba(22,19,14,.08)}
.v2 .row h3{font-size:44px}.v2 .row p{font-size:34px}
.v2 .rows.date-rows{display:flex;flex-direction:column}
.v2 .date-row{background:#fff;border-top:14px solid __ACCENT__;width:100%}
"""


def head(i, n, variant, category="", inner=False):
    logo_name = "insurab-logo-white.png" if variant == 1 and not inner else "insurab-logo.png"
    logo = file_url(os.path.join(ASSETS, logo_name))
    return (f'<div class="head"><div class="brand"><img src="{logo}">'
            f'<span>@insurab.global</span></div>'
            f'<div class="category">{esc(category)}</div></div>')


def foot(left, i=0, n=0):
    count = f"{i:02d} / {n:02d}" if i else ""
    # last slide: closing mark, no forward arrow
    mark = ('<span class="close-mark">&#9632;</span>' if i == n
            else '<span class="arrow">&#10230;</span>')
    return (f'<div class="foot"><span>{esc(left)}</span>'
            f'<span class="count">{count}{mark}</span></div>')


def hook_html(content, country):
    hook = content["slides"][0]
    eng = hook.get("hook") or {}
    if eng.get("text"):
        text = esc(eng["text"].lower())
        text = re.sub(r"\[\[(.+?)\]\]",
                      r'<span class="mark">\1</span>', text)
        return text
    return esc(clean(hook.get("pill", "study abroad")).lower())


def _wrap(variant, inner):
    return f'<div class="content">{inner}</div>' if variant == 2 else inner


def cover_slide(f, content, i, n, photo, country, variant):
    hook = content["slides"][0]
    title = hook_html(content, country)
    sub = clean(hook.get("sub", ""))
    big = hook.get("big") or {}
    bignum = (f'<div class="bignum"><b>{esc(big.get("value",""))}</b>'
              f'<span>{esc(big.get("label",""))}</span></div>') if big else ""
    img = f'<img class="photo" src="{file_url(photo)}">' if photo else ""
    deadline = clean(hook.get("date", ""))
    foot_left = (f"deadline {deadline.lower()}" if deadline
                 and deadline.upper() != "OPEN NOW" else "insurab.com")
    warning = (f'<div class="warning">{esc(clean(hook.get("warning","")))}</div>'
               if hook.get("warning") else "")
    plain_len = len(clean(re.sub(r"<[^>]+>", "", title)))
    h1_class = "hook-xlong" if plain_len > 46 else \
        "hook-long" if plain_len > 34 else ""
    inner = f"""{head(i, n, variant, clean(hook.get("pill", "")))}
<h1 class="{h1_class}">{title}</h1>
<div class="sub">{esc(sub)}</div>{warning}{bignum}
{foot(foot_left, i, n)}"""
    return (f'<section class="slide v{variant}"><div class="grain"></div>{img}'
            f'{_wrap(variant, inner)}</section>')


def rows_slide(s, i, n, deadline, variant):
    plain = clean(s.get("plain", "")).lower()
    accent = clean(s.get("accent", "")).lower()
    body = ""
    rows_list = s.get("rows", [])[:4]
    for idx, r in enumerate(rows_list):  # every row, incl. not-covered
        desc = clean(r.get("s", ""))
        wide = " row-wide" if variant == 2 and len(rows_list) == 3 and idx == 2 else ""
        body += (f'<div class="row{wide}"><div class="n">{esc(clean(r.get("n", "")))}</div>'
                 f'<div><h3>{esc(clean(r.get("b", "")).lower())}</h3>'
                 + (f'<p>{esc(desc)}</p>' if desc else "") + '</div></div>')
    docs = ""
    if s.get("documents"):
        chips = "".join(f'<span class="chip">{esc(d.lower())}</span>'
                        for d in s["documents"])
        docs = (f'<div class="docs"><div class="docs-title">Documents</div>'
                f'<div class="chips">{chips}</div></div>')
    strip = ""
    if s.get("kind") == "funding" and len(rows_list) <= 3 and s.get("big") and re.search(r"[€$£¥]", s["big"]["value"]):
        strip = (f'<div class="bigstrip"><b>{esc(s["big"]["value"])}</b>'
                 f'<span>{esc(s["big"]["label"])}</span></div>')
    inner = f"""{head(i, n, variant, s.get("tag", ""), inner=True)}
<h2>{esc(plain)} <span class="serif">{esc(accent)}</span></h2>
<div class="rows">{body}</div>{docs}{strip}
{foot("deadline " + deadline.lower() if deadline else "insurab.com", i, n)}"""
    cls = f"slide v{variant}" + (" inner-cream" if variant == 1 else "")
    return (f'<section class="{cls}"><div class="grain"></div>'
            f'{inner}</section>')


def dates_slide(s, i, n, deadline, variant):
    body = ""
    for r in s.get("rows", [])[:4]:
        hot = "hot" if r.get("tag", ["", ""])[1].lower() == "deadline" else ""
        body += (f'<div class="row date-row {hot}"><div>'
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
<h2>key <span class="serif">dates</span></h2>
<div class="rows date-rows">{body}</div>{save}
{foot("deadline " + deadline.lower() if deadline else "insurab.com", i, n)}"""
    cls = f"slide v{variant}" + (" inner-cream" if variant == 1 else "")
    return (f'<section class="{cls}"><div class="grain"></div>'
            f'{inner}</section>')


def cta_slide(s, i, n, photo, variant):
    kw = clean(s.get("keyword", "INSURAB")).lower()
    path = clean(s.get("path", ""))
    img = (f'<img class="photo cta-photo" src="{file_url(photo)}">'
           if photo else "")
    kw_size = 76 if len(kw) > 9 else 92 if len(kw) > 7 else 104
    inner = f"""{head(i, n, variant, "want the link?")}
<div class="big">comment<br>this word</div>
<div class="kw" style="font-size:{kw_size}px">&ldquo;{esc(kw)}&rdquo;</div>
<p>i&rsquo;ll dm you the link to the article.</p>
<div class="path">insurab.com{esc(path)}</div>
{foot("insurab.com", i, n)}"""
    return (f'<section class="slide cta v{variant}"><div class="grain"></div>{img}'
            f'{_wrap(variant, inner)}</section>')


def render_visual_carousel(f, content, outdir, country="", url=""):
    os.makedirs(outdir, exist_ok=True)
    variant = variant_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    # palette rotates warm/light too, not every post navy:
    # v0 cream + country accent, v1 warm solid, v2 light sage
    warm = ["#b34724", "#8a5a18", "#96404f", "#5d6b2f"]
    seed = int(hashlib.sha256((url or f.get("Title", "")).encode())
               .hexdigest(), 16)
    accent = (content.get("theme") or "#1c3f94") if variant == 0 else \
        warm[seed % len(warm)] if variant == 1 else "#2f5d50"
    hl = highlight_for(accent)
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
    print(f"carousel v8.1 variant={variant} accent={accent} highlight={hl} "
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
    html_path = os.path.join(outdir, "carousel-v81.html")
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
