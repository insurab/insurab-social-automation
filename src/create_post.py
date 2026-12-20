#!/usr/bin/env python3
"""Fetch Insurab article facts, render chosen style, upload JPGs to
WordPress media, send preview back to the Cloudflare Worker.
Facts come only from the article page. Nothing is posted here."""
import base64, html, json, os, re, sys, urllib.request

URL = os.environ["ARTICLE_URL"]; STYLE = os.environ["STYLE"]; JOB = os.environ["JOB_ID"]

def fetch(u):
    req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")

def facts(page):
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", "\n", text))
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    out = {}
    for key in ["Host", "Level", "What it covers", "Who can apply", "How to apply", "Deadline", "Status"]:
        for i, l in enumerate(lines):
            if l.rstrip(":").lower() == key.lower() and i + 1 < len(lines):
                out[key] = lines[i + 1]; break
            if l.lower().startswith(key.lower() + ":"):
                out[key] = l.split(":", 1)[1].strip(); break
    m = re.search(r"<title>(.*?)</title>", page, re.S)
    out["Title"] = html.unescape(m.group(1)).split("|")[0].strip() if m else "Insurab opportunity"
    return out

def caption(f):
    return (f"🎓 {f['Title']}\n\n"
            f"🎓 Level: {f.get('Level','See guide')}\n"
            f"💰 Funding: {f.get('What it covers','See guide')}\n"
            f"🌍 Eligibility: {f.get('Who can apply','See guide')}\n"
            f"📅 Deadline: {f.get('Deadline','See guide')}\n\n"
            f"🔗 Details & Application: Link in Story & Bio or visit:\n{URL}\n\n"
            "Disclaimer: Insurab is not affiliated with the organiser. "
            "Eligibility, benefits and deadlines are subject to official terms.\n\n"
            "#scholarships #studyabroad #internationalstudents #opportunities")

def upload_wp(path):
    name = os.path.basename(path)
    req = urllib.request.Request(
        "https://insurab.com/wp-json/wp/v2/media",
        data=open(path, "rb").read(), method="POST",
        headers={"Content-Disposition": f'attachment; filename="{name}"',
                 "Content-Type": "image/jpeg",
                 "Authorization": "Basic " + base64.b64encode(
                     f"{os.environ['WP_USER']}:{os.environ['WP_APP_PASSWORD']}".encode()).decode()})
    return json.load(urllib.request.urlopen(req, timeout=60))["source_url"]

def short(s, n=70):
    s = (s or "").strip()
    return s if len(s) <= n else s[:n-1].rsplit(" ",1)[0] + "…"

def render_carousel(f):
    import subprocess
    title = f["Title"]
    content = {"name": "post", "slides": [
        {"type": "hook", "pill": short(f.get("Level","International students"), 40),
         "line1": short(title, 42), "line2": short(f.get("What it covers","See the guide"), 34),
         "date": short(f.get("Deadline","See guide"), 24), "date_label": "Deadline",
         "sub": short(f.get("Who can apply",""), 80)},
        {"type": "rows", "plain": "What you", "accent": "get", "rows": [
            {"n": "01", "b": short(f.get("What it covers",""), 60), "s": short(f.get("Host",""), 60)}]},
        {"type": "rows", "plain": "Who can", "accent": "apply", "rows": [
            {"n": "01", "b": short(f.get("Who can apply",""), 60), "s": short(f.get("Level",""), 60)}]},
        {"type": "rows", "plain": "How to", "accent": "apply", "rows": [
            {"n": "01", "b": short(f.get("How to apply",""), 60), "s": short(f.get("Status",""), 60)}]},
        {"type": "cta", "keyword": "GUIDE"}]}
    json.dump(content, open("out/content.json", "w"))
    subprocess.run([sys.executable,
        "styles/skills/insurab-carousel/scripts/render.py", "out/content.json", "out"],
        check=True)
    return sorted([os.path.join("out", x) for x in os.listdir("out") if x.endswith(".png")])

def main():
    f = facts(fetch(URL))
    if f.get("Status", "").lower().startswith("closed"):
        print("Article status closed, stopping"); sys.exit(1)
    os.makedirs("out", exist_ok=True)
    if STYLE in ("carousel", "carousel2"):
        files = render_carousel(f)  # carousel2 template wiring: phase 2
    else:
        raise SystemExit(f"Renderer for style '{STYLE}' is phase 2. Facts OK: {json.dumps(f)[:300]}")
    # PNG -> JPG for Instagram/WordPress
    from PIL import Image
    jpgs = []
    for x in files:
        y = x.rsplit(".", 1)[0] + ".jpg"
        Image.open(x).convert("RGB").save(y, quality=92); jpgs.append(y)
    urls = [upload_wp(y) for y in jpgs]
    req = urllib.request.Request(os.environ["WORKER_URL"].rstrip("/") + "/preview-ready",
        data=json.dumps({"job_id": JOB, "image_urls": urls, "caption": caption(f)}).encode(),
        headers={"content-type": "application/json",
                 "x-callback-secret": os.environ["CALLBACK_SECRET"]})
    print(urllib.request.urlopen(req, timeout=30).read().decode())

if __name__ == "__main__":
    main()
