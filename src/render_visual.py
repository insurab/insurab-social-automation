#!/usr/bin/env python3
"""Insurab carousel v11 decoration system: rotating decor per post
(blob deadline / certificate mockup / skyline+sticker / arch photo,
plus sticker, scribble underline, skyline, ruled lines, progress
dots on inner slides). Cover heading in one corner, half the page
clear photo/decor, low text - not title+text everywhere. Keeps v10:
reference-style photo, side rotates, cover!=CTA photo, real photo,
rotating design, new colours per post.

Competitor pattern (inspired, not copied): huge lowercase benefit hook with
italic serif accent word, one badge, low text, one idea per slide.
Every post differs: 3 layout variants chosen by article-URL hash
(0 cream editorial / 1 solid accent / 2 white grid), palette from
country/funder accent + complementary highlight. All variants share the
reference photo treatment (@fully.scholarships pattern, inspired not
copied): cover real photo fills 45% full-height on the LEFT or RIGHT
(rotates per article hash, like the reference feed), slightly
desaturated, inner edge alpha-faded into the background (no card, no
arch, no border), subject clear; text owns the opposite 55%.
CTA uses a SECOND, different photo from the pool on the opposite
side - never the same image as the cover. Inner slides get only a
small faded strip of the cover photo on the cover-photo side.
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


def photo_side_for(url, title=""):
    """Cover photo side rotates per article: hash % 2 -> left/right,
    so consecutive posts do not all put the photo on the same side."""
    key = (url or title or "insurab").strip().lower()
    return "left" if int(hashlib.sha256(key.encode()).hexdigest(), 16) % 2 == 0 else "right"


def decor_for(url, title=""):
    """v11 decor rotation per post: 0 blob deadline, 1 certificate
    mockup, 2 skyline+sticker, 3 arch photo cover. Inner slides
    always get sticker/scribble/skyline/ruled/dots accents."""
    key = ((url or title or "insurab").strip().lower() + "decor-v11")
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % 4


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
    """Destination + people first: a student in the destination/campus
    or city life with people, then landmark. A generic graduate-gown
    portrait is rejected, never the default."""
    c = country.lower()
    if c == "japan":
        return ["Tokyo student campus", "Tokyo city people street",
                "University of Tokyo students campus",
                "Kyoto student street people", "Tokyo skyline people"]
    if c == "europe":
        return ["European university students campus",
                "students old town street europe",
                "Bruges canal people street",
                "Vilnius old town people",
                "European campus student walking"]
    if c == "qatar":
        return ["Doha city people street", "Education City students campus",
                "Qatar University students campus", "Doha skyline people"]
    if c in ("korea", "south korea"):
        return ["Seoul student campus", "Seoul city people street",
                "Seoul National University students campus",
                "Korea university students walking"]
    qs = []
    if country:
        qs += [f"{country} student campus", f"{country} city people street",
               f"{country} university students",
               f"{country} landmark people"]
    qs += ["university students campus walking", "students city street"]
    return qs


BAD_PHOTO = re.compile(
    r"logo|map|diagram|ranking|infographic|coat of arms|flag of|seal|chart|army|military|"
    r"concert|band|speech|prime minister|president|minister|ambassador|secretary|deputy|consul|envoy|protest|war|"
    r"funeral|signing|ceremony|official|summit|conference|addresses|"
    r"soldier|army|navy|air force|marines|troops|"
    r"audience|inauguration|politician|delegation|meeting|lecture hall|"
    r"group photo|group portrait|group|party|celebration party|crowd|students posing|faculty|professor|board|committee|"
    r"graduation gown|academic dress|graduate portrait|gown portrait|mortarboard|"
    r"aerial|panorama|eating|archive|roundabout|"
    r"historical|vintage|dpla|portrait of|svalbard|rifle|gun|snow|ski|polar|"
    r"wdl\d|library of congress|prophecy|painting|engraving|manuscript|etching|\.tiff?$|\b1[0-9]{3}\b|\b19\d\d\b", re.I)
GOOD_PHOTO = re.compile(
    r"graduation|graduate|students|student life|campus life|young|"
    r"smiling|celebrat|throwing caps|gown", re.I)


def _photo_score(title, w, h):
    score = 0
    t = title.lower()
    if re.search(r"student|campus life|library", t):
        score += 5
    if re.search(r"people|street|walking|city life|young", t):
        score += 4
    if re.search(r"student", t) and re.search(r"campus|city|street|university", t):
        score += 4  # student in the destination: the reference look
    if re.search(r"skyline|landmark|temple|canal|old town|architecture|"
                 r"campus|university building|city", t):
        score += 6
    if re.search(r"portrait|graduate|gown|smiling at camera|pose", t):
        score -= 10  # generic person-in-gown look: avoid
    if re.search(r"group|party|crowd|celebrat", t):
        score -= 8
    if h >= w * 0.85:
        score += 2
    return score


def _pixabay_photos(queries, country="", seed=""):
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
        return []
    searches = list(queries)
    if country:
        searches += [f"{country} student campus", f"{country} city people"]
    searches += ["university students campus walking",
                 "students city street people", "young student campus"]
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
        return []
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
    # second, different photo for the CTA: another pool slot (pool is
    # one-per-photographer, so a different person/destination angle)
    picks = [pick]
    if len(pool) > 1:
        offset = 1 + int(hashlib.sha256((seed_text + "|cta").encode())
                         .hexdigest(), 16) % (len(pool) - 1)
        picks.append((pick + offset) % len(pool))
    out = []
    for pk in picks:
        cand = dict(pool[pk]); cand.pop("_score", None); out.append(cand)
        print(f"pixabay pool={len(pool)} pick={pk} id={cand['id']} "
              f"tags={cand['title']}")
    return out


def _pixabay_photo(queries, country="", seed=""):
    photos = _pixabay_photos(queries, country, seed)
    return photos[0] if photos else None


def _openverse_photos(queries):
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
    out = []
    for r in results:
        if (r.get("width") or 0) >= 900 and (r.get("height") or 0) >= 600:
            lic = (r.get("license") or "").upper()
            ver = r.get("license_version") or ""
            out.append({"id": r.get("foreign_landing_url") or r["url"],
                        "url": r["url"], "source": "Openverse",
                        "license": f"CC {lic} {ver}".strip() if lic != "CC0" else "CC0",
                        "creator": r.get("creator") or "",
                        "landing": r.get("foreign_landing_url") or "",
                        "title": r.get("title") or ""})
            if len(out) >= 2:
                break
    return out


def _openverse_photo(queries):
    photos = _openverse_photos(queries)
    return photos[0] if photos else None


SYNONYMS = {"japan": ["japan", "tokyo", "kyoto"],
            "korea": ["korea", "korean", "seoul"], "south korea": ["korea", "korean", "seoul"],
            "qatar": ["qatar", "doha", "education city"],
            "europe": ["bruges", "erasmus", "vilnius", "tartu", "college of europe", "european parliament"],
            "usa": ["usa", "america", "united states"], "uk": ["london", "britain", "england"],
            "uae": ["dubai", "abu dhabi", "emirates"]}

def _commons_photos(queries, country=""):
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
        return []
    # relevant country photo beats a generic student photo; a weak
    # generic photo is worse than the article featured image fallback
    all_cands.sort(key=lambda c: (not c["_cm"], -c["_score"]))
    best = all_cands[0]
    if (words and not best["_cm"]) or best["_score"] < 0:
        print(f"commons photo rejected (score={best['_score']} cm={best['_cm']}): {best['title']}")
        return []
    out = []
    for cand in all_cands:
        if words and not cand["_cm"]:
            continue
        cand = dict(cand)
        print(f"commons photo score={cand['_score']} cm={cand['_cm']} "
              f"title={cand['title']}")
        cand["id"] = cand["landing"] or cand["title"]
        cand.pop("_score", None); cand.pop("_cm", None)
        out.append(cand)
        if len(out) >= 2:
            break
    return out


def _commons_photo(queries, country=""):
    photos = _commons_photos(queries, country)
    return photos[0] if photos else None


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


def fetch_real_photos(f, country, outdir, url=""):
    """Returns [(path, credit), ...] - cover photo first, then a SECOND
    different photo for the CTA (different id/person/angle). Falls back
    through Pixabay -> Openverse -> Commons; a finder with only one
    usable photo still returns it and the next finder is tried for #2."""
    queries = _photo_queries(f, country)
    seed = (url or f.get("ArticleUrl", "")) + "|" + f.get("Title", "")
    found = []
    for finder in (_pixabay_photos, _openverse_photos, _commons_photos):
        if len(found) >= 2:
            break
        try:
            if finder is _pixabay_photos:
                credits = finder(queries, country, seed)
            elif finder is _openverse_photos:
                credits = finder(queries)
            else:
                credits = finder(queries, country)
        except Exception as exc:
            print(f"photo search {finder.__name__} failed: {exc}")
            credits = []
        for credit in credits or []:
            if len(found) >= 2:
                break
            cid = credit.get("id") or credit.get("landing") or credit["url"]
            if any(cid == (c.get("id") or c.get("landing") or c["url"])
                   for _p, c in found):
                continue
            name = "photo.jpg" if not found else "photo-2.jpg"
            path = download_image(credit["url"], os.path.join(outdir, name))
            if path:
                print(f"photo{len(found)+1}: {credit['source']} "
                      f"{credit['license']} {credit['title']} by "
                      f"{credit['creator']} {credit['landing']}")
                found.append((path, credit))
    return found


def fetch_real_photo(f, country, outdir, url=""):
    photos = fetch_real_photos(f, country, outdir, url)
    return photos[0] if photos else (None, None)


# ---------- photo treatment v10 (reference style, side rotates) ----------
# Cover/CTA: photo 45% of 1080 = 486px, full-height 1350, on the left
# OR right (rotates per article); inner edge alpha-faded into the
# background, no card/arch/border. CTA photo is a different image on
# the opposite side from the cover.
PHOTO_W, PHOTO_H = 486, 1350

def _crop_cover(im, w, h, focus_y=0.38, focus_x=0.5):
    scale = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * scale) + 1, int(im.height * scale) + 1))
    x = int((im.width - w) * focus_x)
    y = int((im.height - h) * focus_y)
    return im.crop((x, y, x + w, y + h))


def _edge_fade_alpha(w, h, side="right", fade_frac=0.38, peak=255,
                     bottom_fade=0.0):
    """Photo on `side`: transparent at its inner edge, fully clear
    after fade_frac, so it melts into the background but the subject
    stays clear. Optional bottom fade for inner strips."""
    from PIL import Image, ImageFilter
    sw, sh = 200, 200
    alpha = Image.new("L", (sw, sh), 0)
    px = alpha.load()
    for y in range(sh):
        fy = 1.0
        if bottom_fade:
            fy = min(1.0, max(0.0, (1.0 - y / sh) / bottom_fade))
        for x in range(sw):
            # distance from the inner (text-side) edge, 0..1
            d = x / sw if side == "right" else 1.0 - x / sw
            fx = min(1.0, d / fade_frac) ** 1.5
            px[x, y] = int(peak * fx * fy)
    return alpha.resize((w, h)).filter(ImageFilter.GaussianBlur(5))


def _left_fade_alpha(w, h, fade_frac=0.38, peak=255, bottom_fade=0.0):
    return _edge_fade_alpha(w, h, "right", fade_frac, peak, bottom_fade)


def treat_hero(src, outdir, name, side):
    from PIL import Image, ImageEnhance
    im = Image.open(src).convert("RGB")
    base = _crop_cover(im, PHOTO_W, PHOTO_H, focus_y=0.35,
                       focus_x=0.62 if side == "right" else 0.38)
    base = ImageEnhance.Color(base).enhance(0.72)
    base = ImageEnhance.Contrast(base).enhance(1.03)
    base = ImageEnhance.Brightness(base).enhance(1.02)
    base.putalpha(_edge_fade_alpha(PHOTO_W, PHOTO_H, side, fade_frac=0.38))
    out = os.path.join(outdir, name)
    base.save(out)
    return out


def treat_inner(src, outdir, side):
    from PIL import Image, ImageEnhance
    im = Image.open(src).convert("RGB")
    base = _crop_cover(im, 430, 320, focus_y=0.35,
                       focus_x=0.62 if side == "right" else 0.38)
    base = ImageEnhance.Color(base).enhance(0.6)
    base.putalpha(_edge_fade_alpha(430, 320, side, fade_frac=0.45,
                                   peak=190, bottom_fade=0.45))
    out = os.path.join(outdir, "photo-inner.png")
    base.save(out)
    return out


def treat_arch(src, outdir, name="photo-arch.png"):
    """Clear arch-cropped photo (reference Stanford treatment)."""
    from PIL import Image, ImageEnhance
    im = Image.open(src).convert("RGB")
    base = _crop_cover(im, 520, 760, focus_y=0.35, focus_x=0.5)
    base = ImageEnhance.Color(base).enhance(0.85)
    out = os.path.join(outdir, name)
    base.save(out)
    return out


def treat_photo(src, outdir, accent, variant, side="right"):
    """Back-compat: (cover, cta, inner) from one source. Production
    uses treat_hero per photo so cover and CTA differ."""
    return (treat_hero(src, outdir, "photo-cover.png", side),
            treat_hero(src, outdir, "photo-cta.png",
                       "left" if side == "right" else "right"),
            treat_inner(src, outdir, side))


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
.eyebrow{margin-top:56px;z-index:8;font-size:19px;font-weight:800;letter-spacing:3px;text-transform:uppercase;opacity:.75;max-width:560px;line-height:1.5}
h1{margin-top:26px;font-size:104px;line-height:.97;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8;max-width:570px}
.serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;letter-spacing:-1px}
/* yellow appears ONLY here: the single highlighted hook word/number */
.mark{background:linear-gradient(transparent 54%,__HL__ 54%,__HL__ 96%,transparent 96%);padding:0 10px}
h1.hook-long{font-size:94px}h1.hook-xlong{font-size:84px;letter-spacing:-3px}
.sub{margin-top:34px;font-size:37px;font-weight:650;line-height:1.35;max-width:520px;z-index:8}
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
.rows{margin-top:36px;z-index:8;display:flex;flex-direction:column;flex:1;min-height:0;justify-content:space-evenly}
.row{display:flex;gap:34px;align-items:flex-start}
.row .n{font-family:SerifIt,serif;font-style:italic;font-size:56px;line-height:1;min-width:82px;color:__ACCENT__}
.row h3{font-size:50px;font-weight:850;line-height:1.12;text-transform:lowercase;letter-spacing:-.5px}
.row p{margin-top:10px;font-size:37px;font-weight:550;line-height:1.38;opacity:.88;max-width:780px}
.docs{flex-shrink:0;margin-top:14px;z-index:8}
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
.date-row .when{font-family:SerifIt,serif;font-style:italic;font-size:47px;line-height:1.08;min-width:0}
.date-row .dlabel{font-size:24px;font-weight:800;letter-spacing:2.5px;text-transform:uppercase;opacity:.72;margin-bottom:8px}
.date-row.hot .when{color:__ACCENT__}
.cta .big{max-width:560px;margin-top:56px;font-size:116px;line-height:.97;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8}
.cta .kw{display:inline-block;align-self:flex-start;max-width:100%;margin-top:48px;font-size:104px;font-weight:850;padding:30px 68px;border-radius:999px;transform:rotate(-2deg);z-index:8;background:#f7f1e3;color:__ACCENT__;box-shadow:0 18px 40px rgba(22,19,14,.18)}
.cta p{position:relative;z-index:8;margin-top:52px;font-size:38px;font-weight:650;line-height:1.4;max-width:540px}
.cta .path{max-width:560px;margin-top:26px;z-index:8;font-size:29px;font-weight:800;letter-spacing:.5px}
.photo{position:absolute;z-index:1;right:0;top:0;width:486px;height:1350px}
.photo-left{left:0;right:auto}
.inner-photo{position:absolute;z-index:1;right:0;top:96px;width:430px;height:320px}
.inner-photo-left{left:0;right:auto}
/* photo left -> text column right (mirror of photo-right layout) */
.hero.side-left{padding-left:446px}
.hero.side-left .foot .count{margin-left:auto}
.hero .foot .count{background:rgba(247,241,227,.9);color:#16130e;padding:10px 22px;border-radius:999px}
/* ---- v0: cream editorial, ruled rows ---- */
.v0{background:__CREAM__;color:__INK__}
.v0 .grain{position:absolute;inset:0;opacity:.5;background-image:radial-gradient(rgba(22,19,14,.07) 1.2px,transparent 1.3px);background-size:26px 26px}
.v0 .serif,.v0 .foot .arrow{color:__ACCENT__}
.v0 .bignum b{color:__ACCENT__}
.v0 .foot{border-top:3px solid rgba(22,19,14,.85)}
.v0 .row{padding:38px 0;border-top:2px solid rgba(22,19,14,.28)}
.v0 .row:last-child{border-bottom:2px solid rgba(22,19,14,.28)}
/* ---- v1: warm solid cover/CTA, white cards ---- */
.v1{background:__ACCENT__;color:#fff}
.v1 .category{color:#fff}
.v1 h2 .serif,.v1 .row .n{color:#fff}
.v1 .mark{background:linear-gradient(transparent 54%,rgba(0,0,0,.42) 54%,rgba(0,0,0,.42) 96%,transparent 96%)}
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
/* ---- v2: light sage, grid cards (photo right like all variants) ---- */
.v2{background:#f4f7f0;color:__INK__}
.v2 .grain{position:absolute;inset:0;background-image:linear-gradient(rgba(22,19,14,.05) 2px,transparent 2px),linear-gradient(90deg,rgba(22,19,14,.05) 2px,transparent 2px);background-size:72px 72px}
.v2 .serif,.v2 .foot .arrow{color:__ACCENT__}
.v2 .bignum b{color:__ACCENT__}
.v2 .foot{border-top:3px solid __ACCENT__}
.v2 .rows{display:grid;grid-template-columns:1fr 1fr;gap:24px;align-content:space-evenly}
.v2 .row-wide{grid-column:1/-1}
.v2 .row{background:#fff;border:2px solid rgba(22,19,14,.12);border-top:14px solid __ACCENT__;border-radius:28px;padding:22px 32px;flex-direction:column;gap:16px;box-shadow:0 16px 34px rgba(22,19,14,.08)}
.v2 .row h3{font-size:44px}.v2 .row p{font-size:34px}
.v2 .rows.date-rows{display:flex;flex-direction:column}
.v2 .date-row{background:#fff;border-top:14px solid __ACCENT__;width:100%}
/* ---- v11 decoration system ---- */
.dots{display:flex;gap:12px;align-items:center;margin:0 auto}
.dots i{width:14px;height:14px;border-radius:50%;background:currentColor;opacity:.28}
.dots i.on{opacity:1;width:34px;border-radius:999px}
.hero .dots{color:__ACCENT__}
.blob{margin-top:auto;z-index:8;width:560px;min-height:500px;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;justify-content:center;padding:64px 72px;border-radius:58% 42% 55% 45%/48% 56% 44% 52%;transform:rotate(-2deg)}
.blob .b-small{font-size:24px;font-weight:800;letter-spacing:4px;text-transform:uppercase;opacity:.85}
.blob .b-date{font-size:132px;font-weight:900;letter-spacing:-6px;line-height:.95;text-transform:lowercase;margin-top:18px}
.blob .b-sub{font-family:SerifIt,serif;font-style:italic;font-size:44px;margin-top:20px;line-height:1.15}
.cert{margin-top:auto;z-index:8;width:560px;background:#fffdf4;color:#16130e;border:3px solid #c9a86a;outline:2px solid #e7d9b8;outline-offset:-16px;padding:52px 56px 44px;transform:rotate(-4deg);box-shadow:0 30px 60px rgba(22,19,14,.22);position:relative}
.cert .c-small{font-size:21px;font-weight:800;letter-spacing:4px;text-transform:uppercase;color:#8a6d3b;text-align:center}
.cert .c-name{font-family:SerifIt,serif;font-style:italic;font-size:76px;text-align:center;margin-top:26px;line-height:1.05}
.cert .c-line{height:3px;background:#c9a86a;margin:30px 30px 24px}
.cert .c-prog{padding:0 96px;font-size:29px;font-weight:750;text-align:center;line-height:1.3;text-transform:lowercase}
.cert .c-note{font-size:24px;text-align:center;opacity:.65;margin-top:16px}
.cert .seal{position:absolute;right:34px;bottom:30px;width:84px;height:84px;border-radius:50%;background:radial-gradient(circle,#e8c877,#b98a2e);color:#fff;display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:900;letter-spacing:.5px;transform:rotate(10deg);box-shadow:0 10px 24px rgba(22,19,14,.25)}
.sticker{position:absolute;z-index:9;top:150px;right:40px;width:210px;height:210px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;transform:rotate(9deg);box-shadow:0 20px 40px rgba(22,19,14,.22);padding:24px}
.sticker b{font-size:52px;font-weight:900;letter-spacing:-2px;line-height:.95}
.sticker span{font-size:22px;font-weight:800;letter-spacing:2px;text-transform:uppercase;margin-top:8px;line-height:1.25}
.skyline{position:absolute;left:0;right:0;bottom:0;height:260px;z-index:0;opacity:.22;pointer-events:none}
.skyline svg{width:100%;height:100%;display:block}
.scribble{display:block;flex-shrink:0;margin-top:8px;z-index:8;position:relative}
.arch-photo{position:absolute;z-index:2;top:260px;width:370px;height:600px;object-fit:cover;border-radius:999px 999px 28px 28px;box-shadow:0 30px 60px rgba(22,19,14,.20)}
.arch-right{right:48px}.arch-left{left:40px}
.cover-arch{top:430px;height:720px;width:470px;right:40px}.cover-arch.arch-left{left:40px;right:auto}
.rows.ruled .row{border-bottom:2px solid rgba(22,19,14,.22);padding-bottom:26px}
.v1 .rows.ruled .row,.v2 .rows.ruled .row{border-bottom:none;box-shadow:inset 0 -3px 0 rgba(22,19,14,.14),0 14px 30px rgba(22,19,14,.08)}
.hero .eyebrow{margin-top:40px}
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
    dots = "".join(f'<i class="{"on" if k == i else ""}"></i>'
                   for k in range(1, n + 1)) if n else ""
    return (f'<div class="foot"><span>{esc(left)}</span>'
            f'<span class="dots">{dots}</span>'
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
    return inner  # v9: text left 55% every variant, photo right 45%


def skyline_svg():
    """City skyline silhouette decor (faded, bottom of slide)."""
    buildings = [(0,120,70),(70,190,55),(125,90,80),(205,230,60),
                 (265,140,75),(340,200,50),(390,105,85),(475,250,65),
                 (540,150,70),(610,210,55),(665,95,80),(745,180,60),
                 (805,240,70),(875,130,75),(950,195,60),(1010,110,70)]
    rects = "".join(f'<rect x="{x}" y="{260-h}" width="{w}" height="{h}"/>'
                    for x, h, w in buildings)
    return (f'<div class="skyline"><svg viewBox="0 0 1080 260" '
            f'preserveAspectRatio="none" fill="__ACCENT__">{rects}'
            f'<polygon points="507,10 522,60 492,60"/></svg></div>')


def scribble_svg():
    return ('<svg class="scribble" width="360" height="26" viewBox="0 0 360 26">'
            '<path d="M4 16 C 70 4, 130 24, 195 12 S 320 6, 356 14" '
            'fill="none" stroke="__ACCENT__" stroke-width="7" '
            'stroke-linecap="round"/></svg>')


def blob_html(hook):
    date = clean(hook.get("date", ""))
    m = re.match(r"(\d{1,2} \w{3})\s*(\d{4})?", date)
    big = m.group(1).lower() if m else (date.lower() or "open now")
    year = m.group(2) if m and m.group(2) else ""
    typ = clean(hook.get("pill", "")).split("·")[-1].strip().lower()
    return (f'<div class="blob"><div class="b-small">applications close</div>'
            f'<div class="b-date">{esc(big)}.</div>'
            f'<div class="b-sub">{esc((typ + " " + year).strip())}</div></div>')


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
    # cover sticker sits on the photo-side corner, clear of headline
    pos = (f' style="{side}:48px;{"right:auto;" if side == "left" else ""}'
           f'top:170px"') if side else ""
    return (f'<div class="sticker"{pos}><b>{esc(big.get("value",""))}</b>'
            f'<span>{esc(big.get("label",""))}</span></div>')


def cover_slide(f, content, i, n, photo, country, variant, side="right", decor=0, arch_photo=None):
    hook = content["slides"][0]
    title = hook_html(content, country)
    sub = clean(hook.get("sub", ""))
    big = hook.get("big") or {}
    big_cls = "bignum big-long" if len(clean(big.get("value", ""))) > 3 else "bignum"
    bignum = (f'<div class="{big_cls}"><b>{esc(big.get("value",""))}</b>'
              f'<span>{esc(big.get("label",""))}</span></div>') if big else ""
    img = (f'<img class="photo{" photo-left" if side == "left" else ""}" '
           f'src="{file_url(photo)}">') if photo else ""
    # v11: heading top corner, half page clear photo/decor, low text.
    # Decor replaces the big-number block so cover is not text everywhere.
    decor_html, sky = "", ""
    if decor == 0:
        decor_html, bignum = blob_html(hook), ""
    elif decor == 1:
        decor_html, bignum = cert_html(hook), ""
    elif decor == 2:
        sky = skyline_svg()
        decor_html = sticker_html(big, side)
    elif decor == 3 and arch_photo:
        img = (f'<img class="arch-photo cover-arch arch-{side}" '
               f'src="{file_url(arch_photo)}">')
        decor_html = sticker_html(big, side)
    deadline = clean(hook.get("date", ""))
    foot_left = (f"deadline {deadline.lower()}" if deadline
                 and deadline.upper() != "OPEN NOW" else "insurab.com")
    warning = (f'<div class="warning">{esc(clean(hook.get("warning","")))}</div>'
               if hook.get("warning") else "")
    plain_len = len(clean(re.sub(r"<[^>]+>", "", title)))
    h1_class = "hook-xlong" if plain_len > 46 else \
        "hook-long" if plain_len > 34 else ""
    inner = f"""{head(i, n, variant, "")}
<div class="eyebrow">{esc(clean(hook.get("pill", "")))}</div>
<h1 class="{h1_class}">{title}</h1>
<div class="sub">{esc(sub)}</div>{warning}{decor_html}{bignum}
{foot(foot_left, i, n)}"""
    return (f'<section class="slide hero side-{side} v{variant}">'
            f'<div class="grain"></div>{sky}{img}{_wrap(variant, inner)}</section>')


def rows_slide(s, i, n, deadline, variant, photo=None, side="right"):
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
<h2>{esc(plain)} <span class="serif">{esc(accent)}</span></h2>{scribble_svg()}
<div class="rows ruled">{body}</div>{docs}{strip}
{foot("deadline " + deadline.lower() if deadline else "insurab.com", i, n)}"""
    cls = f"slide v{variant}" + (" inner-cream" if variant == 1 else "")
    img = (f'<img class="inner-photo'
           f'{" inner-photo-left" if side == "left" else ""}" '
           f'src="{file_url(photo)}">') if photo else ""
    sticker = sticker_html(s.get("big")) if s.get("kind") == "funding" else ""
    return (f'<section class="{cls}"><div class="grain"></div>{img}{sticker}'
            f'{inner}</section>')


def dates_slide(s, i, n, deadline, variant, photo=None, side="right"):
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
<h2>key <span class="serif">dates</span></h2>{scribble_svg()}
<div class="rows date-rows ruled">{body}</div>{save}
{foot("deadline " + deadline.lower() if deadline else "insurab.com", i, n)}"""
    cls = f"slide v{variant}" + (" inner-cream" if variant == 1 else "")
    img = (f'<img class="inner-photo'
           f'{" inner-photo-left" if side == "left" else ""}" '
           f'src="{file_url(photo)}">') if photo else ""
    return (f'<section class="{cls}"><div class="grain"></div>{skyline_svg()}{img}'
            f'{inner}</section>')


def cta_slide(s, i, n, photo, variant, side="right", arch_photo=None):
    kw = clean(s.get("keyword", "INSURAB")).lower()
    path = clean(s.get("path", ""))
    if arch_photo:
        img = (f'<img class="arch-photo arch-{side}" '
               f'src="{file_url(arch_photo)}">')
    else:
        img = (f'<img class="photo cta-photo'
               f'{" photo-left" if side == "left" else ""}" '
               f'src="{file_url(photo)}">') if photo else ""
    kw_size = 64 if len(kw) > 9 else 78 if len(kw) > 7 else 92
    inner = f"""{head(i, n, variant, "")}
<div class="eyebrow">want the link?</div>
<div class="big">comment<br>this word</div>
<div class="kw" style="font-size:{kw_size}px">&ldquo;{esc(kw)}&rdquo;</div>
<p>i&rsquo;ll dm you the link to the article.</p>
<div class="path">insurab.com{esc(path)}</div>
{foot("insurab.com", i, n)}"""
    return (f'<section class="slide hero cta side-{side} v{variant}">'
            f'<div class="grain"></div>{skyline_svg()}{img}{_wrap(variant, inner)}</section>')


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
    side = photo_side_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    decor = decor_for(url or f.get("ArticleUrl", ""), f.get("Title", ""))
    f["_decor"] = decor
    cta_side = "left" if side == "right" else "right"
    photos = fetch_real_photos(f, country, outdir, url)
    credit = photos[0][1] if photos else None
    cta_credit = photos[1][1] if len(photos) > 1 else None
    f["_photo"] = credit
    f["_photo_cta"] = cta_credit
    f["_photo_side"] = side
    f["_photo_ids"] = [(c.get("id") or c.get("landing") or c["url"])
                       for _p, c in photos]
    f["_variant"] = variant
    if photos:
        with open(os.path.join(outdir, "photo-credit.txt"), "w") as fh:
            fh.write(json.dumps([c for _p, c in photos], indent=1))
    cover_photo = cta_photo = inner_photo = cover_arch = cta_arch = None
    try:
        if photos:
            cover_photo = treat_hero(photos[0][0], outdir,
                                     "photo-cover.png", side)
            # inner strip only on the right: on the left it would sit
            # behind the slide heading and fight the text
            inner_photo = treat_inner(photos[0][0], outdir, side) \
                if side == "right" else None
        if len(photos) > 1:
            cta_photo = treat_hero(photos[1][0], outdir,
                                   "photo-cta.png", cta_side)
            cta_arch = treat_arch(photos[1][0], outdir, "photo-cta-arch.png")
        if photos:
            cover_arch = treat_arch(photos[0][0], outdir, "photo-cover-arch.png")
    except Exception as exc:
        print(f"photo treatment failed: {exc}")
    print(f"carousel v11 decor={decor} variant={variant} accent={accent} highlight={hl} "
          f"photo_side={side} cta_side={cta_side} "
          f"photos={[c['source'] for _p, c in photos]} "
          f"cover_id={f['_photo_ids'][0] if f['_photo_ids'] else None} "
          f"cta_id={f['_photo_ids'][1] if len(f['_photo_ids']) > 1 else None}")
    slides = content["slides"]
    n = len(slides)
    deadline = clean(slides[0].get("date", ""))
    sections = []
    for i, s in enumerate(slides, 1):
        if s["type"] == "hook":
            sections.append(cover_slide(f, content, i, n, cover_photo,
                                        country, variant, side, decor,
                                        cover_arch))
        elif s["type"] == "dates":
            sections.append(dates_slide(s, i, n, deadline, variant, inner_photo, side))
        elif s["type"] == "cta":
            sections.append(cta_slide(s, i, n, cta_photo, variant, cta_side,
                                      cta_arch if decor in (0, 1) else None))
        else:
            sections.append(rows_slide(s, i, n, deadline, variant, inner_photo, side))
    css = (CSS.replace("__FONTS__", file_url(os.path.join(ASSETS, "fonts")))
              .replace("__CREAM__", CREAM).replace("__INK__", INK)
              .replace("__HL__", hl).replace("__ACCENT__", accent))
    body_html = "".join(sections).replace("__ACCENT__", accent)
    html = (f"<!doctype html><html><head><meta charset='utf-8'>"
            f"<style>{css}</style></head><body>{body_html}</body></html>")
    html_path = os.path.join(outdir, "carousel-v11.html")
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
