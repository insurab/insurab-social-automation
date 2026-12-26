"""Runs only when the GitHub job failed or got stuck.
Tells Khalid in Telegram why the preview did not come. Sends no post,
queues nothing: the Worker just deletes the unfinished job."""
import json, os, re, urllib.request

log = ""
if os.path.exists("run.log"):
    log = open("run.log", encoding="utf-8", errors="replace").read()

fails = re.findall(r"\[FAIL\][^\n]*", log)
# Deliberate stops (closed post, deadline passed, guide, missing facts)
# are not crashes: say plainly why no poster was made.
stops = re.findall(r"^(?:Article status closed, stopping|Deadline passed \(.*|This post has no .*|"
                   r"This course list has no .*|Not an opportunity post .*|"
                   r"Every dated deadline in this list has passed.*)$", log, re.M)
if stops:
    reason = "Stopped on purpose, no poster made:\n" + stops[0][:400]
elif fails:
    reason = "Quality check stopped it:\n" + "\n".join(
        "- " + f.replace("[FAIL]", "").strip()[:300] for f in fails[:6])
elif log.strip():
    tail = [l for l in log.strip().splitlines() if l.strip()][-6:]
    reason = "The design step crashed:\n" + "\n".join(l[:300] for l in tail)
else:
    reason = ("GitHub's setup step (installing Chrome) failed or got stuck, "
              "so the design never started. Send the same command again.")

body = json.dumps({
    "job_id": os.environ.get("JOB_ID", ""),
    "url": os.environ.get("ARTICLE_URL", ""),
    "style": os.environ.get("STYLE", ""),
    "reason": reason[:2500],
    "run_url": os.environ.get("RUN_URL", ""),
}).encode()
req = urllib.request.Request(
    os.environ["WORKER_URL"].rstrip("/") + "/job-failed", data=body,
    headers={"content-type": "application/json",
             # Cloudflare blocks the default Python-urllib agent (403),
             # so the failure message never reached Telegram.
             "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
             "x-callback-secret": os.environ["CALLBACK_SECRET"]})
with urllib.request.urlopen(req, timeout=30) as r:
    print("Worker:", r.status, r.read().decode()[:200])
