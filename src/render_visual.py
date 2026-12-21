#!/usr/bin/env python3
"""Insurab carousel v13: clean graphic-design integration.
Handle LEFT corner, logo RIGHT corner (separate, bigger). No grid
background, no skyline bars, no arch/inner-strip photos. Strict
photo relevance (destination/host/topic, never backpack/street-back). Cover heading in one corner, half the page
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
Inter Black tight hook type, @insurab.global LEFT corner, Insurab
logo RIGHT corner, deadline bottom-left, slide count bottom-right.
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
    """v19 decor rotation: 0 blob, 1 certificate, 2 sticker, 3 flag.
    Certificate ONLY for courses/certificates - never fellowship/
    internship/scholarship. No skyline, no arch."""
    key = ((url or title or "insurab").strip().lower() + "decor-v12")
    decor = int(hashlib.sha256(key.encode()).hexdigest(), 16) % 4
    if decor == 1 and not re.search(
            r"certificate|course|certification|training", title or "", re.I):
        decor = 2
    return decor


def highlight_for(accent_hex):
    """Harmonious marker highlight: warm editorial gold for every accent.
    The serif accent word carries the accent colour; the marker stays a
    consistent warm gold so it never clashes (no coral/green complements)."""
    return "#ffd23f"


# ---------- real photo fetching (license-safe) ----------

def _get_json(url):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": API_UA,
                                                       "Accept": "application/json"})
            return json.loads(urllib.request.urlopen(req, timeout=25).read())
        except Exception as exc:
            last = exc
            import time; time.sleep(3 * (attempt + 1))
    raise last


TOPIC_PHOTOS = [
    (r"woods hole|whoi|oceanograph|marine|ocean|sea research|fisheries",
     ["Woods Hole Oceanographic Institution", "Cape Cod coastline village",
      "ocean research vessel at sea", "marine biology laboratory research",
      "Woods Hole harbor coast"],
     ["woods hole","cape cod","research vessel","marine laboratory","coastline","harbor"]),
    (r"space|nasa|astronom|aerospace|satellite",
     ["space research laboratory telescope", "observatory telescope night",
      "aerospace engineering laboratory"],
     ["space","telescope","observatory","aerospace","satellite"]),
    (r"medical|medicine|health|nursing|hospital|clinical|pharma",
     ["medical student laboratory research", "hospital clinical research student",
      "nurse student hospital smiling"],
     ["medical","hospital","clinical","laboratory","health"]),
    (r"law|legal|human rights|policy|governance",
     ["law student library studying", "courthouse columns landmark",
      "parliament landmark exterior"],
     ["law","courthouse","parliament","university"]),
    (r"engineer|robot|computer|artificial intelligence|\bai\b|technology|data science",
     ["engineering research laboratory", "robotics laboratory university",
      "computer science student laptop laboratory"],
     ["engineering","robot","laboratory","computer","technology"]),
    (r"agricultur|food security|climate|environment|sustainab|energy",
     ["climate research laboratory", "renewable energy research field",
      "agriculture research greenhouse"],
     ["climate","energy","agriculture","greenhouse","environment"]),
    (r"business|management|mba|finance|economics",
     ["business student laptop studying", "finance student library studying",
      "mba student presenting laptop"],
     ["business","finance","university","campus"]),
    (r"art|design|music|film|architecture school",
     ["art student studio painting", "museum landmark exterior",
      "design student studio workspace"],
     ["art","museum","design","studio","architecture"]),
]

def _topic(f):
    blob = " ".join(str(f.get(k,"")) for k in
                    ("Title","Host","Field","Level","Intro")).lower()
    for pat, queries, terms in TOPIC_PHOTOS:
        if re.search(pat, blob):
            return queries, terms
    return [], []

def _is_course_article(f):
    """Course/list articles (free AI courses): the subject is online
    learning, NOT a place. A generic glass campus/office building is
    never relevant here (Khalid production screenshot 2026-12-21)."""
    title = (f.get("Title", "") or "").lower()
    blob = " ".join(str(f.get(k, "")) for k in
                    ("Title", "Intro", "Level", "What it covers")).lower()
    return bool(re.search(r"\bcourses?\b|\bcertificates?\b|online learning|e-?learning", title)) and bool(
        f.get("CourseList") or f.get("What it covers") or f.get("Level")
        or re.search(r"online|self-paced|free certificate", blob))

COURSE_QUERIES = [
    "student laptop online learning smiling",
    "young woman laptop studying online course smiling",
    "student computer programming smiling",
    "person holding certificate laptop smiling",
    "online learning student headphones laptop",
    "student artificial intelligence laptop",
]

def _photo_queries(f, country):
    """Strict relevance: host/topic first, then destination campus/
    landmark. Never generic street/backpack/walking-away people.
    Course articles: student+laptop/computer/online/certificate/AI
    searches ONLY - no campus/building/place queries at all."""
    if _is_course_article(f):
        qs = list(COURSE_QUERIES)
        blob = (f.get("Title", "") + " " + f.get("Intro", "")).lower()
        if re.search(r"artificial intelligence|\bai\b", blob):
            qs.insert(0, "student artificial intelligence computer smiling")
            qs.insert(1, "ai robot student laptop")
        return list(dict.fromkeys(qs))
    topic_q, _terms = _topic(f)
    c = country.lower()
    dest = {
        "japan": ["Kyoto pagoda temple exterior", "University of Tokyo Yasuda Auditorium exterior",
                  "Tokyo Tower landmark exterior", "Mount Fuji Japan landmark",
                  "Osaka Castle Japan exterior", "Kyoto Fushimi Inari shrine"],
        "europe": ["Bruges canal landmark", "Vilnius old town landmark",
                   "student studying library europe"],
        "qatar": ["Education City landmark", "Qatar University student studying",
                  "Doha skyline landmark tower"],
        "korea": ["Seoul National University student", "Seoul student studying library",
                  "Gyeongbokgung palace Seoul landmark"],
        "south korea": ["Seoul National University student", "Gyeongbokgung palace Seoul landmark"],
        # usa/uk: no generic building queries - they returned the
        # brick building / NYC skyline in production (v15)
        "usa": [], "uk": [],
    }.get(c, [])
    # v19: student/person FIRST like Fully Scholarships; place/
    # landmark is only a fallback, not important on the cover.
    person_q = [f"student studying library laptop {country}",
                f"{country} student laptop studying smiling",
                "student studying library books smiling",
                "scientist research laboratory smiling",
                "student holding certificate laptop smiling"] if country else [
                "student studying library laptop smiling",
                "scientist research laboratory smiling"]
    qs = person_q + list(topic_q) + dest
    if country and not dest and not topic_q:
        qs += [f"{country} student studying library",
               f"{country} student laptop smiling"]
    if not qs:
        qs = ["student studying library smiling",
              "student laptop research smiling"]
    return list(dict.fromkeys(qs))

GENERIC_PHOTO_TERMS = {"university","campus","laboratory","lab","research",
                       "landmark","architecture","building","city","town",
                       "student","students","education","school","college"}
# Broad country words never prove relevance on their own: a generic
# brick building / NYC skyline tagged "america" is not Woods Hole.
BROAD_PLACE_TERMS = {"usa","america","united states","uk","britain",
                     "england","europe","european"}

def _host_terms(f):
    """v22 named-host evidence: full host phrase + distinctive proper
    tokens from Host (University of Tokyo -> university of tokyo,
    tokyo; Woods Hole Oceanographic Institution -> woods hole...).
    Generic words alone (university/institute) never count."""
    host = clean(f.get("Host", "") or "")
    if not host:
        return []
    out = [host.lower()]
    stop = GENERIC_PHOTO_TERMS | {"of", "the", "and", "for", "in",
                                  "institute", "institution", "centre",
                                  "center", "foundation", "programme",
                                  "program", "scholarship", "fellowship"}
    toks = [t.lower() for t in re.findall(r"[A-Za-z][A-Za-z\-']+", host)]
    # a city/country token alone (Tokyo in University of Tokyo) is
    # destination, not named-host evidence for a generic building
    _places = set(SYNONYMS) | {v for vs in SYNONYMS.values() for v in vs}
    out += [t for t in toks if len(t) >= 3 and t not in stop
            and t not in _places]
    # distinctive two-word proper phrases inside the host name
    words = re.findall(r"[A-Z][a-z]+", host)
    out += [f"{a.lower()} {b.lower()}" for a, b in zip(words, words[1:])
            if a.lower() not in stop and b.lower() not in stop]
    return list(dict.fromkeys(out))

def _relevance_terms(f, country):
    """v15/v22: ONLY subject/host/destination terms. Generic words
    (university/campus/building/architecture/...) are NOT relevance:
    they let any brick building pass for Woods Hole in production."""
    if _is_course_article(f):
        return ["laptop", "computer", "online learning", "e-learning",
                "certificate", "artificial intelligence", "programming",
                "coding", "online course", "headphones"]
    _q, terms = _topic(f)
    out = list(terms) + _host_terms(f)
    if country:
        out += SYNONYMS.get(country.lower(), [country.lower()])
    return list(dict.fromkeys(
        t for t in out if t.lower() not in GENERIC_PHOTO_TERMS))

BAD_PHOTO = re.compile(
    r"interior|indoors|inside|lobby|hallway|classroom|steamship|ferry|construction|crane|arra project|dockyard|productivity|data visualization|satellite image|earth observation|logo|map|diagram|site plan|floor plan|proposed|parking|blueprint|poster|LCCN|indoor stairs|stairs wall|ranking|infographic|coat of arms|flag of|seal|chart|army|military|"
    r"backpack|back view|from behind|walking away|street walking|pedestrian|"
    r"\bCNO\b|visits |visit to|naval|petty officer|\d{6}-[A-Z]-|"
    r"commuter|school bag|rucksack|schoolbag|students walking|walking to school|"
    r"concert|band|speech|prime minister|president|minister|ambassador|secretary|deputy|consul|envoy|protest|war|"
    r"funeral|signing|ceremony|official|summit|conference|addresses|"
    r"soldier|navy|air force|marines|troops|"
    r"audience|inauguration|politician|delegation|meeting|lecture hall|"
    r"group photo|group portrait|group|party|celebration party|crowd|students posing|faculty|professor|board|committee|"
    r"graduation gown|academic dress|graduate portrait|gown portrait|mortarboard|"
    r"aerial|panorama|eating|archive|roundabout|"
    r"historical|vintage|dpla|portrait of|svalbard|\brifle\b|\bgun\b|snow|ski|polar|"
    r"wdl\d|library of congress|prophecy|painting|engraving|manuscript|etching|\.tiff?$|\b1[0-9]{3}\b|\b19\d\d\b", re.I)
GOOD_PHOTO = re.compile(
    r"campus|university|research|laboratory|landmark|architecture|ocean|marine", re.I)

GENERIC_SUBJECT = re.compile(
    r"\b(building|architecture|skyline|skyscraper|downtown|urban|"
    r"office building|brick|facade|cityscape|city view|city)\b", re.I)
PERSON_SUBJECT = re.compile(
    r"\b(student|woman|man|girl|boy|person|researcher|scientist|"
    r"young woman|young man)\b", re.I)
PERSON_FACE = re.compile(
    r"smil|portrait|looking at camera|face|happy|confident", re.I)
PERSON_CONTEXT = re.compile(
    r"campus|university|laboratory|\blab\b|library|marine|ocean|"
    r"research|classroom|lecture|studying|books|laptop|computer|online", re.I)
# v16: empty scenery is never a cover. Sunset/beach/sea/sky with no
# clear subject was the production failure (Woods Hole sunset/coast).
EMPTY_LANDSCAPE = re.compile(
    r"sunset|sunrise|beach|seashore|shoreline|coastline|coastal|"
    r"\bsea\b|ocean view|seascape|sky|clouds?|horizon|landscape|"
    r"scenery|nature|waterfront|bay view|harbor view|waves", re.I)
OBJECT_SUBJECT = re.compile(
    r"certificate|diploma|passport|boarding pass|microscope|laptop|"
    r"computer|robot|laboratory equipment|telescope|satellite dish", re.I)
# v21 course gate: subject must BE the learning (student with
# laptop/computer, online learning, certificate, AI/robot/coding).
# Building/campus/architecture/office/glass exterior never counts.
COURSE_SUBJECT = re.compile(
    r"laptop|computer|online learning|e-?learning|online course|"
    r"certificate|diploma|artificial intelligence|\bai\b|robot|"
    r"programming|coding|data science|headphones|webinar|"
    r"studying online|distance learning", re.I)
COURSE_GENERIC_BUILDING = re.compile(
    r"\b(building|architecture|campus|office|glass|facade|exterior|"
    r"headquarters|skyscraper|skyline|brick|modern building|"
    r"university building|college building|school building)\b", re.I)
# v22 UNIVERSAL rule (all article types, all styles, every future
# post): cover/CTA photo must clearly relate to the opportunity
# subject, named host, named destination landmark, or a student
# activity. Generic building/campus/skyline/scenery is rejected
# unless the named host or a named landmark is in the tags/title.
GENERIC_SCENE = re.compile(
    r"\b(building|architecture|campus|skyline|skyscraper|downtown|"
    r"cityscape|city view|office|glass|facade|exterior|headquarters|"
    r"brick|modern building|university building|college building|"
    r"school building|urban|scenery|landscape)\b", re.I)
STUDENT_ACTIVITY = re.compile(
    r"studying|reading|writing|laptop|computer|library|laboratory|"
    r"\blab\b|research|experiment|microscope|presenting|working|"
    r"internship|training|online learning|certificate|books|"
    r"classroom learning|lecture notes", re.I)
LANDMARK_SUBJECT = re.compile(
    r"temple|tower|castle|palace|shrine|canal|old town|"
    r"city hall|auditorium|gate|bridge|monument|cathedral|mosque|"
    r"lighthouse", re.I)
# v17: dark/moody subjects never cover (sunset pagoda, vessel, buoy)
DARK_MOODY = re.compile(
    r"sunset|sunrise|dusk|twilight|night|evening|moody|dark|"
    r"silhouette|golden hour|vessel|buoy|pagoda|ship|boat|"
    r"harbor|pier|shadow", re.I)
BRIGHT_DAYLIGHT = re.compile(
    r"daylight|sunny|bright|blue sky|smiling|happy|cheerful", re.I)

def _subject_present(tags):
    """v16: a clear person, object or landmark subject is REQUIRED.
    Generic building/campus/scenery alone is not a subject."""
    return bool(_person_good(tags) or OBJECT_SUBJECT.search(tags)
                or LANDMARK_SUBJECT.search(tags))

def _matched_terms(tags, terms):
    # Pixabay tags are comma lists: "marine, laboratory" must match
    # the phrase term "marine laboratory"
    t = re.sub(r"[^a-z0-9]+", " ", tags.lower())
    return [term for term in terms
            if term and term.lower() not in GENERIC_PHOTO_TERMS
            and re.search(rf"\b{re.escape(term.lower())}\b", t)]

def _person_good(tags):
    """Fully Scholarships way: one clear person facing camera, smiling,
    in a campus/lab/destination setting - not a crowd or a back view."""
    return bool(PERSON_SUBJECT.search(tags) and PERSON_FACE.search(tags)
                and PERSON_CONTEXT.search(tags)
                and not re.search(r"group|crowd|party|backpack|back view",
                                  tags, re.I))

def _student_activity(tags):
    """Person actually doing the opportunity activity (studying, lab,
    laptop, library, research, internship work) - a smiling portrait
    on a generic campus is NOT by itself related to the opportunity."""
    return bool(PERSON_SUBJECT.search(tags)
                and STUDENT_ACTIVITY.search(tags)
                and not re.search(r"group|crowd|party|backpack|back view",
                                  tags, re.I))

def _named_host_or_landmark(tags, terms, host_terms=(), named_terms=()):
    """Exception to the generic-scene ban: the NAMED host, a NAMED
    landmark (landmark subject + specific destination/topic term),
    or a multiword proper place/host phrase from the searches
    (Tokyo Tower, Education City, Seoul National University).
    A country/city word alone never qualifies."""
    if _matched_terms(tags, host_terms):
        return True
    specific = [m for m in _matched_terms(tags, terms)
                if m.lower() not in BROAD_PLACE_TERMS]
    if LANDMARK_SUBJECT.search(tags) and specific:
        return True
    multi = [t for t in named_terms if " " in t.strip()]
    return bool(_matched_terms(tags, multi))

def _photo_reject_reason(tags, terms=(), course=False, host_terms=(),
                         named_terms=()):
    """v15 Pixabay gate. Returns a reason string, or None to accept.
    A hit must name the topic/host/destination in its tags/title.
    Generic building/skyline/city is rejected unless a specific
    destination city/landmark/topic term is named in the tags."""
    if BAD_PHOTO.search(tags):
        return "bad-photo tag"
    if DARK_MOODY.search(tags):
        return "dark/moody/vessel/buoy/pagoda subject"
    if EMPTY_LANDSCAPE.search(tags) and not _subject_present(tags):
        return "empty landscape/sunset/beach/sea/sky, no subject"
    if course:
        # v21: generic glass building/campus/office exterior is the
        # exact production failure - reject unless the learning
        # subject itself (student+laptop/computer/online/certificate/
        # AI) is named in the tags/title.
        if not COURSE_SUBJECT.search(tags):
            if COURSE_GENERIC_BUILDING.search(tags):
                return ("course article: generic building/campus/office "
                        "exterior, no student/laptop/AI subject")
            return ("course article: no student laptop/computer/online "
                    "learning/certificate/AI subject")
        if COURSE_GENERIC_BUILDING.search(tags) and not (
                PERSON_SUBJECT.search(tags)
                and re.search(r"laptop|computer|certificate", tags, re.I)):
            return ("course article: generic building/campus/office "
                    "exterior, no student/laptop/AI subject")
    if not _subject_present(tags) and not _student_activity(tags) \
            and not _named_host_or_landmark(tags, terms, host_terms,
                                            named_terms):
        return "no clear person/object/landmark subject"
    matched = _matched_terms(tags, terms)
    specific = [m for m in matched if m.lower() not in BROAD_PLACE_TERMS]
    activity = _student_activity(tags)
    # v22 universal: generic building/campus/skyline/scenery rejected
    # for EVERY article type unless named host/landmark is in tags,
    # or a student activity is the real subject (building = backdrop).
    if GENERIC_SCENE.search(tags) and not activity and not \
            _named_host_or_landmark(tags, terms, host_terms, named_terms):
        return ("generic building/campus/skyline/scenery, named "
                "host/landmark not in tags (all article types)")
    if not specific and not activity:
        return ("no subject/host/destination term or student "
                "activity in tags")
    return None

def photo_relevance_reason(f, country, title):
    """Public QA wrapper (v22): same gate the fetchers use, for the
    chosen cover/CTA photo title/tags of ANY style/article type."""
    if not title:
        return None  # no photo chosen: decor-only, nothing to reject
    queries = _photo_queries(f, country)
    terms = list(dict.fromkeys(_relevance_terms(f, country)
                               + _query_place_terms(queries)))
    return _photo_reject_reason(title, terms, _is_course_article(f),
                                _host_terms(f),
                                _query_place_terms(queries))

def _photo_score(title, w, h, terms=(), course=False, host_terms=(),
                 named_terms=()):
    score = 0
    t = title.lower()
    for term in _matched_terms(title, terms):
        if term.lower() in BROAD_PLACE_TERMS:
            score += 1  # broad country alone is almost no evidence
        else:
            score += 18 if " " in term else 10  # host/topic phrase wins
    if course:
        if COURSE_SUBJECT.search(title):
            score += 30  # v21 learning subject is the relevance
        if PERSON_SUBJECT.search(title) and re.search(
                r"laptop|computer|online|certificate", title, re.I):
            score += 20  # student actually learning beats object alone
        if COURSE_GENERIC_BUILDING.search(title):
            score -= 40  # generic building never wins a course cover
    if _person_good(title):
        score += 35  # v19 student/person beats place, reference style
    if BRIGHT_DAYLIGHT.search(title):
        score += 10  # v17 bright daylight subject wins
    if re.search(r"temple|pagoda|tower|castle|shrine|canal|old town|"
                 r"marine|ocean", t):
        score += 3  # place/landmark only fallback (v19)
    if GENERIC_SCENE.search(t):
        # v22: generic scene never wins any article type; only a
        # named host/landmark or student activity softens it
        score -= 5 if (_student_activity(title) or
                       _named_host_or_landmark(title, terms, host_terms,
                                               named_terms)) else 40
    if re.search(r"street|walking|backpack|pose", t):
        score -= 12
    if re.search(r"group|party|crowd|celebrat", t):
        score -= 8
    if h >= w * 0.85:
        score += 2
    return score

def _query_place_terms(queries):
    """Proper-noun place/landmark terms from the searches themselves
    (Kyoto, Tokyo Tower, Woods Hole, Cape Cod) count as specific
    destination evidence when they appear in a hit's tags."""
    out = []
    for q in queries:
        for m in re.finditer(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)+|[A-Z][a-z]{3,})\b", q):
            term = m.group(1).lower()
            if term not in GENERIC_PHOTO_TERMS \
                    and term not in ("university", "campus", "european"):
                out.append(term)
    return list(dict.fromkeys(out))

def _pixabay_photos(queries, country="", seed="", terms=(), course=False,
                    host_terms=()):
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
    # v15: topic/destination queries + clear-person variants. The
    # relevance gate below decides; a person search can never smuggle
    # in a generic photo, its tags must still name topic/destination.
    searches = list(queries)
    if course:
        searches += ["student laptop smiling online learning",
                     "young student computer certificate smiling"]
    elif queries:
        searches += [f"{queries[0]} scientist smiling",
                     f"{queries[0]} student smiling"]
    if country and not course:
        searches.append(f"student smiling university campus {country}")
    named_terms = _query_place_terms(queries)
    terms = list(dict.fromkeys(list(terms) + named_terms))
    seen, cands = set(), []
    rejected, reject_samples = {}, []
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
            if not url or hid in seen:
                continue
            seen.add(hid)
            w = hit.get("imageWidth") or hit.get("webformatWidth") or 0
            h = hit.get("imageHeight") or hit.get("webformatHeight") or 0
            reason = _photo_reject_reason(tags, terms, course, host_terms,
                                          named_terms)
            score = _photo_score(tags, w, h, terms, course, host_terms,
                                 named_terms)
            if not reason and (w < 900 or h < 600):
                reason = "too small"
            if not reason and score < 10:
                reason = f"low relevance score {score}"
            if reason:
                rejected[reason] = rejected.get(reason, 0) + 1
                if len(reject_samples) < 6 and "bad-photo" not in reason:
                    reject_samples.append(f"{reason}: {tags[:90]}")
                continue
            cands.append({"id": hid, "url": url, "source": "Pixabay",
                          "license": "Pixabay Content License",
                          "creator": hit.get("user") or "",
                          "landing": hit.get("pageURL") or "",
                          "title": tags, "_score": score})
    if rejected:
        print("pixabay rejected: " + ", ".join(
            f"{r}={n}" for r, n in sorted(rejected.items())))
        for sample in reject_samples:
            print(f"pixabay reject sample: {sample}")
    if not cands:
        print("pixabay: no relevant hit, falling through to "
              "Openverse/Commons host search (never generic)")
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


def _openverse_photos(queries, terms=(), course=False, host_terms=()):
    """One search attempt only: anonymous quota is tiny (10/day/IP)."""
    q = urllib.parse.quote(queries[0])
    url = (f"https://api.openverse.org/v1/images/?q={q}"
           "&license=cc0,by&filter_dead=false&page_size=10"
           "&fields=title,url,foreign_landing_url,license,license_version,"
           "creator,width,height")
    data = _get_json(url)
    named_terms = _query_place_terms(queries)
    terms = list(dict.fromkeys(list(terms) + named_terms))
    results = [r for r in data.get("results", [])
               if not _photo_reject_reason(r.get("title", ""), terms, course,
                                           host_terms, named_terms)
               and _photo_score(r.get("title", ""), r.get("width") or 0,
                                r.get("height") or 0, terms, course,
                                host_terms, named_terms) >= 10]
    results.sort(key=lambda r: -_photo_score(r.get("title", ""),
                                             r.get("width") or 0,
                                             r.get("height") or 0, terms, course,
                                             host_terms, named_terms))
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


SYNONYMS = {"japan": ["japan", "tokyo", "kyoto", "fuji", "osaka", "nara", "hiroshima"],
            "korea": ["korea", "korean", "seoul"], "south korea": ["korea", "korean", "seoul"],
            "qatar": ["qatar", "doha", "education city"],
            "europe": ["bruges", "erasmus", "vilnius", "tartu", "college of europe", "european parliament"],
            "usa": ["usa", "america", "united states"], "uk": ["london", "britain", "england"],
            "uae": ["dubai", "abu dhabi", "emirates"]}

def _commons_photos(queries, country="", terms=(), course=False,
                    host_terms=()):
    """Wikimedia Commons fallback, CC0 / CC BY only (no SA/NC/ND).

    Collects candidates across all queries and picks the most
    student-like (graduation/young/smiling), never officials/ceremonies.
    """
    _generic = {"university","campus","laboratory","research","landmark",
                "architecture","building"}
    _syn = SYNONYMS.get(country.lower(), [country.lower()]) if country else []
    _topic_terms = [t for t in terms if t not in _generic and t not in _syn]
    if course:
        _topic_terms = list(terms)
    # topic present (Woods Hole/ocean): country word alone ("USA" in a
    # Princeton title) is NOT destination relevance
    words = _topic_terms if _topic_terms else _syn
    named_terms = _query_place_terms(queries)
    terms = list(dict.fromkeys(list(terms) + named_terms))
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
            if title in seen or BAD_PHOTO.search(title) or DARK_MOODY.search(title) or BAD_PHOTO.search(desc0[:400]) or not _subject_present(title) or _photo_reject_reason(title, terms, course, host_terms, named_terms) or (EMPTY_LANDSCAPE.search(title) and not _subject_present(title)) or re.search(
                    r"army|soldier|military|minister|president|politician|"
                    r"signing ceremony|official visit",
                    desc0[:300] + " " + artist0, re.I):
                continue
            if (ii.get("width") or 0) < 800 or (ii.get("height") or 0) < 520:
                continue
            seen.add(title)
            artist = clean((em.get("Artist") or {}).get("value", ""))
            score = _photo_score(title, ii["width"], ii["height"], terms, course,
                                 host_terms, named_terms)
            desc = clean((em.get("ImageDescription") or {}).get("value", ""))
            # v13: match on TITLE, not description - a generic campus
            # photo whose description mentions a lab is not destination
            country_match = bool(words) and any(
                w in title.lower() for w in words)
            if country_match:
                score += 4
                if _named_host_or_landmark(title, terms, host_terms,
                                           named_terms):
                    score += 6  # named host/landmark only, never generic
            if country.lower() == "europe" and "dubai" in title.lower():
                continue
            all_cands.append({"url": ii.get("thumburl") or ii.get("url"),
                              "source": "Wikimedia Commons", "license": lic,
                              "creator": artist[:80],
                              "landing": ii.get("descriptionurl", ""),
                              "title": title.replace("File:", ""),
                              "_score": score, "_cm": country_match})
        # v13: collect every query so a clean landmark/exterior from a
        # later query can beat an interior/clutter hit from the first
    if not all_cands:
        return []
    # relevant country photo beats a generic student photo; a weak
    # generic photo is worse than the article featured image fallback
    all_cands.sort(key=lambda c: (not c["_cm"], -c["_score"]))
    best = all_cands[0]
    if (words and not best["_cm"]) or best["_score"] < 10:
        print(f"commons photo rejected (score={best['_score']} cm={best['_cm']}): {best['title']}")
        return []
    out, creators = [], set()
    for cand in all_cands:
        if words and not cand["_cm"]:
            continue
        creator = (cand.get("creator") or "").lower()
        if creator and creator in creators:
            continue
        creators.add(creator)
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
    terms = _relevance_terms(f, country)
    course = _is_course_article(f)
    host_terms = _host_terms(f)
    print("photo rule v22 (all types): subject/host/destination/"
          "student activity only; generic building/campus/skyline/"
          "scenery rejected unless named host/landmark")
    if course:
        print("course article: photo must be student/laptop/computer/"
              "online/certificate/AI, generic building rejected")
    seed = (url or f.get("ArticleUrl", "")) + "|" + f.get("Title", "")
    found = []
    for finder in (_pixabay_photos, _openverse_photos, _commons_photos):
        if len(found) >= 2:
            break
        try:
            if finder is _pixabay_photos:
                credits = finder(queries, country, seed, terms, course, host_terms)
            elif finder is _openverse_photos:
                credits = finder(queries, terms, course, host_terms)
            else:
                credits = finder(queries, country, terms, course, host_terms)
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
PHOTO_W, PHOTO_H = 500, 680  # v17 canvas; visible oval subject ~380x520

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


def _ellipse_fade_alpha(w, h, side="right"):
    """v17 professional blend: radial/elliptical mask, alpha 0 at
    EVERY edge (no rectangle edge anywhere), subject clear centre."""
    from PIL import Image, ImageFilter
    sw, sh = 250, 340
    alpha = Image.new("L", (sw, sh), 0)
    px = alpha.load()
    cx = 0.58 if side == "right" else 0.42
    cy, rx, ry = 0.52, 0.60, 0.60
    for y in range(sh):
        for x in range(sw):
            d = (((x / sw - cx) / rx) ** 2 +
                 ((y / sh - cy) / ry) ** 2) ** 0.5
            t = min(1.0, max(0.0, (1.0 - d) / 0.45))
            # hard guarantee: alpha 0 at every border, fade inward
            e = min(x / (0.16 * sw), (sw - 1 - x) / (0.16 * sw),
                    y / (0.14 * sh), (sh - 1 - y) / (0.14 * sh), 1.0)
            t = min(t, max(0.0, e))
            px[x, y] = int(255 * t * t * (3 - 2 * t))  # smoothstep
    return alpha.resize((w, h)).filter(ImageFilter.GaussianBlur(6))


def treat_hero(src, outdir, name, side):
    from PIL import Image, ImageEnhance, ImageStat
    im = Image.open(src).convert("RGB")
    base = _crop_cover(im, PHOTO_W, PHOTO_H, focus_y=0.35,
                       focus_x=0.62 if side == "right" else 0.38)
    # v17 bright/clear: lift dark photos toward daylight mean
    mean = ImageStat.Stat(base.convert("L")).mean[0]
    lift = min(1.35, max(1.0, 155.0 / max(mean, 1)))
    base = ImageEnhance.Brightness(base).enhance(lift)
    base = ImageEnhance.Color(base).enhance(1.06)
    base = ImageEnhance.Contrast(base).enhance(1.02)
    base.putalpha(_ellipse_fade_alpha(PHOTO_W, PHOTO_H, side))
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
.handle{font-weight:800;font-size:28px;letter-spacing:.2px;text-transform:lowercase;z-index:9;padding-top:20px;background:none;text-shadow:0 2px 14px rgba(247,241,227,.55)}
.v1 .handle{text-shadow:none}
.v1.inner-cream .handle{text-shadow:none}
.head-right{display:flex;flex-direction:column;align-items:flex-end;gap:10px;z-index:9}
/* v14: transparent logo directly, NO badge/background behind it */
.logo{height:68px;display:block;background:none;filter:drop-shadow(0 2px 10px rgba(247,241,227,.45))}
.logo-white{filter:drop-shadow(0 1px 3px rgba(0,0,0,.75)) drop-shadow(0 0 16px rgba(0,0,0,.45))}
.category{max-width:460px;text-align:center;font-size:20px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase;line-height:1.3;border:2px solid currentColor;border-radius:999px;padding:9px 20px;background:rgba(247,241,227,.92);color:#16130e}
.eyebrow{margin-top:44px;z-index:8;align-self:flex-start;font-size:20px;font-weight:850;letter-spacing:2.5px;text-transform:uppercase;max-width:820px;line-height:1.35;border:2px solid currentColor;border-radius:999px;padding:10px 22px;background:rgba(247,241,227,.94);color:#16130e}
h1{margin-top:26px;font-size:118px;line-height:.97;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8;max-width:952px}
.serif{font-family:SerifIt,serif;font-style:italic;font-weight:700;letter-spacing:-1px}
/* yellow appears ONLY here: the single highlighted hook word/number */
.mark{background:linear-gradient(transparent 54%,__HL__ 54%,__HL__ 96%,transparent 96%);padding:0 10px}
h1.hook-long{font-size:104px}h1.hook-xlong{font-size:92px;letter-spacing:-3px}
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
.rows{margin-top:30px;z-index:8;display:flex;flex-direction:column;flex:1;min-height:0;justify-content:space-evenly;padding-bottom:10px}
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
.cta .big{max-width:952px;margin-top:56px;font-size:128px;line-height:.97;font-weight:900;letter-spacing:-5px;text-transform:lowercase;z-index:8}
.cta .kw{display:inline-block;align-self:flex-start;max-width:100%;margin-top:48px;font-size:104px;font-weight:850;padding:30px 68px;border-radius:999px;transform:rotate(-2deg);z-index:8;background:#f7f1e3;color:__ACCENT__;box-shadow:0 18px 40px rgba(22,19,14,.18)}
.cta p{position:relative;z-index:8;margin-top:52px;font-size:40px;font-weight:650;line-height:1.4;max-width:620px}
.cta .path{max-width:620px;margin-top:26px;z-index:8;font-size:29px;font-weight:800;letter-spacing:.5px}
.photo{position:absolute;z-index:1;right:8px;bottom:148px;width:500px;height:680px}
.photo-left{left:8px;right:auto}

/* v17 professional inner cards: tint, stripe, icon circle, watermark */
.row{position:relative;overflow:hidden;background:#fff8ec;border-radius:34px;
 padding:28px 38px 28px 52px;box-shadow:0 16px 34px rgba(22,19,14,.09);
 border:2px solid rgba(22,19,14,.07)}
.row::before{content:"";position:absolute;left:0;top:0;bottom:0;width:14px;background:__ACCENT__}
.row.tint0{background:#fff6e6}.row.tint1{background:#eef5ee}
.row.tint2{background:#eef3fb}.row.tint3{background:#fbf0ee}
.row .watermark{position:absolute;right:10px;bottom:2px;font-size:118px;
 font-weight:900;letter-spacing:-8px;color:__ACCENT__;opacity:.08;line-height:.82;height:86px;overflow:hidden;z-index:0}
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
.cta.side-left .big,.cta.side-left .kw,.cta.side-left p,.cta.side-left .path{margin-left:430px}
.cta.side-right p,.cta.side-right .path{max-width:540px}
.hero .foot .count{background:rgba(247,241,227,.9);color:#16130e;padding:10px 22px;border-radius:999px}
/* ---- v0: cream editorial, ruled rows ---- */
.v0{background:__CREAM__;color:__INK__}
.v0 .serif,.v0 .foot .arrow{color:__ACCENT__}
.v0 .bignum b{color:__ACCENT__}
.v0 .foot{border-top:3px solid rgba(22,19,14,.85)}
.v0 .row{padding:38px 0;border-top:2px solid rgba(22,19,14,.28)}
.v0 .row:last-child{border-bottom:2px solid rgba(22,19,14,.28)}
/* ---- v1: warm solid cover/CTA, white cards ---- */
.v1{background:#f7f1e3;color:__INK__}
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
.blob{margin-top:auto;z-index:8;width:520px;min-height:380px;max-height:460px;overflow:hidden;flex-shrink:1;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;justify-content:center;align-items:center;text-align:center;padding:52px 64px;border-radius:58% 42% 55% 45%/48% 56% 44% 52%;transform:rotate(-2deg)}
.blob .b-small{font-size:24px;font-weight:800;letter-spacing:4px;text-transform:uppercase;opacity:.85;max-width:100%}
.blob .b-date{font-size:104px;font-weight:900;letter-spacing:-4px;line-height:.98;text-transform:lowercase;margin-top:16px;max-width:100%;overflow-wrap:break-word}
.blob .b-sub{font-family:SerifIt,serif;font-style:italic;font-size:38px;margin-top:16px;line-height:1.15;max-width:100%;overflow-wrap:break-word}
.cert{margin-top:auto;z-index:8;width:520px;background:#fffdf4;color:#16130e;border:3px solid #c9a86a;outline:2px solid #e7d9b8;outline-offset:-16px;padding:52px 56px 44px;transform:rotate(-4deg);box-shadow:0 30px 60px rgba(22,19,14,.22);position:relative}
.cert .c-small{font-size:21px;font-weight:800;letter-spacing:4px;text-transform:uppercase;color:#8a6d3b;text-align:center}
.cert .c-name{font-family:SerifIt,serif;font-style:italic;font-size:76px;text-align:center;margin-top:26px;line-height:1.05}
.cert .c-line{height:3px;background:#c9a86a;margin:30px 30px 24px}
.cert .c-prog{padding:0 96px;font-size:29px;font-weight:750;text-align:center;line-height:1.3;text-transform:lowercase}
.cert .c-note{font-size:24px;text-align:center;opacity:.65;margin-top:16px}
.cert .seal{position:absolute;right:34px;bottom:30px;width:84px;height:84px;border-radius:50%;background:radial-gradient(circle,#e8c877,#b98a2e);color:#fff;display:flex;align-items:center;justify-content:center;font-size:15px;font-weight:900;letter-spacing:.5px;transform:rotate(10deg);box-shadow:0 10px 24px rgba(22,19,14,.25)}
.sticker.sticker-cover{position:relative;top:auto;right:auto;margin-top:auto;align-self:flex-start}
.sticker{position:absolute;z-index:9;top:150px;right:40px;width:210px;height:210px;border-radius:50%;background:__ACCENT__;color:#fff;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;transform:rotate(9deg);box-shadow:0 20px 40px rgba(22,19,14,.22);padding:24px}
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
.slide .row.tint0{background:#fff6e6}.slide .row.tint1{background:#eef5ee}
.slide .row.tint2{background:#eef3fb}.slide .row.tint3{background:#fbf0ee}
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
    return (f'<div class="head"><span class="handle">@insurab.global</span>'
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
    if m:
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
    fs = 54 if len(big) >= 10 else 68 if len(big) >= 8 else \
        84 if len(big) >= 6 else 104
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
    svg = (f'<svg viewBox="0 0 120 80" preserveAspectRatio="xMidYMid slice" '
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
    for k in range(14):
        rng = (rng * 1103515245 + 12345) % (2 ** 31)
        x, y = rng % 92 + 2, (rng >> 7) % 88 + 4
        size = 14 + (rng >> 13) % 26
        kind = kinds[k % len(kinds)]
        color = "__ACCENT__" if k % 2 else "#ffd23f"
        style = f"left:{x}%;top:{y}%;width:{size}px;height:{size}px;opacity:.55;"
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


def cover_slide(f, content, i, n, photo, country, variant, side="right", decor=0):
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
    decor_html = ""
    if decor == 0:
        decor_html, bignum = blob_html(hook), ""
    elif decor == 1:
        decor_html, bignum = cert_html(hook), ""
    elif decor == 2:
        decor_html, bignum = sticker_html(big, side), ""
    elif decor == 3:  # v19 flag sometimes, big circle + country
        decor_html, bignum = flag_html(country, big=True) or sticker_html(big, side), ""
    deadline = clean(hook.get("date", ""))
    foot_left = foot_left_for(deadline, cover=True)
    warning = (f'<div class="warning">{esc(clean(hook.get("warning","")))}</div>'
               if hook.get("warning") else "")
    plain_len = len(clean(re.sub(r"<[^>]+>", "", title)))
    h1_class = "hook-xlong" if plain_len > 46 else \
        "hook-long" if plain_len > 34 else ""
    inner = f"""{head(i, n, variant, "")}
{eyebrow_html(hook, country)}
<h1 class="{h1_class}">{title}</h1>
<div class="sub">{esc(sub)}</div>{scribble_svg()}{warning}{decor_html}{bignum}
{foot(foot_left, i, n)}"""
    return (f'<section class="slide hero side-{side} v{variant}">'
            f'{confetti_html(f.get("Title",""))}{img}{_wrap(variant, inner)}</section>')


_ROW_ICONS = [
    (r"not covered|not eligible|excluded|no certificate", "M6 6l12 12M18 6L6 18"),  # x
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


def rows_slide(s, i, n, deadline, variant, photo=None, side="right"):
    plain = clean(s.get("plain", "")).lower()
    accent = clean(s.get("accent", "")).lower()
    body = ""
    rows_list = s.get("rows", [])[:4]
    for idx, r in enumerate(rows_list):  # every row, incl. not-covered
        desc = clean(r.get("s", ""))
        wide = " row-wide" if variant == 2 and len(rows_list) == 3 and idx == 2 else ""
        num = esc(clean(r.get("n", "")) or f"{idx+1:02d}")
        body += (f'<div class="row tint{idx % 4}{wide}">'
                 f'<span class="watermark">{num}</span>'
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
    strip = ""
    if s.get("kind") == "funding" and len(rows_list) <= 3 and s.get("big") and re.search(r"[€$£¥]", s["big"]["value"]):
        strip = (f'<div class="bigstrip"><b>{esc(s["big"]["value"])}</b>'
                 f'<span>{esc(s["big"]["label"])}</span></div>')
    inner = f"""{head(i, n, variant, s.get("tag", ""), inner=True)}
<h2>{esc(plain)} <span class="serif">{esc(accent)}</span></h2>{scribble_svg()}
<div class="rows ruled{" has-docs" if docs else ""}">{body}</div>{docs}{strip}
{foot(foot_left_for(deadline), i, n)}"""
    cls = f"slide v{variant}" + (" inner-cream" if variant == 1 else "")
    return f'<section class="{cls}">{inner}</section>' 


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
{foot(foot_left_for(deadline), i, n)}"""
    cls = f"slide v{variant}" + (" inner-cream" if variant == 1 else "")
    return f'<section class="{cls}">{inner}</section>' 


def cta_slide(s, i, n, photo, variant, side="right"):
    kw = clean(s.get("keyword", "INSURAB")).upper()
    path = clean(s.get("path", ""))
    img = (f'<img class="photo cta-photo'
           f'{" photo-left" if side == "left" else ""}" '
           f'src="{file_url(photo)}">') if photo else ""
    kw_size = 64 if len(kw) > 9 else 78 if len(kw) > 7 else 92
    inner = f"""{head(i, n, variant, "")}
<div class="eyebrow">{esc(clean(s.get("cta_eyebrow", "get the link")))}</div>
<div class="big">{esc(clean(s.get("cta_heading", "comment")))}</div>
<div class="kw" style="font-size:{kw_size}px">&ldquo;{esc(kw)}&rdquo;</div>
<p>We will send you the full guide link.</p>
<div class="path">insurab.com{esc(path)}</div>
{foot("insurab.com", i, n)}"""
    return (f'<section class="slide hero cta side-{side} v{variant}">'
            f'{confetti_html(kw)}{img}{_wrap(variant, inner)}</section>')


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
    cover_photo = cta_photo = None
    try:
        if photos:
            cover_photo = treat_hero(photos[0][0], outdir,
                                     "photo-cover.png", side)
        if len(photos) > 1:
            cta_photo = treat_hero(photos[1][0], outdir,
                                   "photo-cta.png", cta_side)
    except Exception as exc:
        print(f"photo treatment failed: {exc}")
    print(f"carousel v16 decor={decor} variant={variant} accent={accent} highlight={hl} "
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
                                        country, variant, side, decor))
        elif s["type"] == "dates":
            sections.append(dates_slide(s, i, n, deadline, variant))
        elif s["type"] == "cta":
            sections.append(cta_slide(s, i, n, cta_photo, variant, cta_side))
        else:
            sections.append(rows_slide(s, i, n, deadline, variant))
    css = (CSS.replace("__FONTS__", file_url(os.path.join(ASSETS, "fonts")))
              .replace("__CREAM__", CREAM).replace("__INK__", INK)
              .replace("__HL__", hl).replace("__ACCENT__", accent))
    body_html = "".join(sections).replace("__ACCENT__", accent)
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
            ['.sticker-cover','.sub'],['.sticker-cover','.foot']];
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
            const sr = sl.getBoundingClientRect();
            sl.querySelectorAll('.foot,.docs,.chips').forEach(el => {
              const r = el.getBoundingClientRect();
              if (r.bottom > sr.bottom - 20) bad.push(`slide${i+1}:bottom-clip`);
            });
          });
          return [...new Set(bad)];
        }"""
        bad = page.evaluate(overlap_js)
        if bad:
            print(f"visual overlap QA: {bad} - compacting slides")
            page.evaluate("""() => document.querySelectorAll('.slide')
                             .forEach(s => s.classList.add('compact'))""")
            page.wait_for_timeout(300)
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
