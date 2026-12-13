#!/usr/bin/env python3
"""Morning timer for the Mac mini: starts the price and eBay workflows on time,
because GitHub's own schedules run hours late. Uses the existing `gh` login.
After the run it pushes timer_status.json (date, each job's start time and result).
--check proves gh and git push can be reached (starts nothing, pushes nothing)."""
import json, os, subprocess, sys, time, datetime as dt

GH = "/opt/homebrew/bin/gh"
REPO = "Gaz1a/sealed-ledger-prices"
GAP = 180  # seconds between jobs

GIT = "/usr/bin/git"
REMOTE = f"https://github.com/{REPO}.git"
# the timer's own copy of the repo, so the working folder is never touched
CLONE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "status-repo")
JOBS = []  # one entry per job, in start order; this is what gets published (public repo)

# (workflow, wait for it to finish before the next one)
MORNING = [("prices", True), ("cardnexus_prices", False), ("ebay.sealed", True),
           ("gyarados_lots", True), ("ebay_jumbo", True)]

def log(msg):
    print(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}", flush=True)

def gh(*args, tries=5):
    for i in range(tries):
        r = subprocess.run([GH, *args, "-R", REPO], capture_output=True, text=True, timeout=120)
        if r.returncode == 0:
            return r.stdout
        log(f"gh {' '.join(args[:3])} failed: {r.stderr.strip()[:200]}")
        time.sleep(30 * (i + 1))
    return None

def latest(wf):
    out = gh("run", "list", "--workflow", f"{wf}.yml", "--event", "workflow_dispatch",
             "--limit", "1", "--json", "databaseId")
    return None if out is None else max([r["databaseId"] for r in json.loads(out)], default=0)

def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")

def note(wf, result):
    for job in JOBS:
        if job["job"] == wf:
            job["result"] = result

def start(wf):
    JOBS.append({"job": wf, "started": now(), "result": "could_not_start"})
    before = latest(wf)
    # one try only: a retried start could launch the job twice
    if before is None or gh("workflow", "run", f"{wf}.yml", "--ref", "main", tries=1) is None:
        log(f"{wf}: COULD NOT START")
        return None
    for _ in range(30):
        time.sleep(5)
        run = latest(wf)
        if run and run > before:
            log(f"{wf}: started (run {run})")
            note(wf, "started")
            return run
    log(f"{wf}: asked, but the run did not show up")
    note(wf, "not_seen")
    return None

def finish(wf, run, limit=45 * 60):
    end = time.time() + limit
    while time.time() < end:
        out = gh("run", "view", str(run), "--json", "status,conclusion")
        if out:
            r = json.loads(out)
            if r["status"] == "completed":
                note(wf, r["conclusion"])
                log(f"{wf}: {'OK' if r['conclusion'] == 'success' else 'FAILED (' + r['conclusion'] + ')'}")
                return
        time.sleep(30)
    log(f"{wf}: still running after {limit // 60} min")
    note(wf, "still_running")

def git(*args, cwd=None):
    login = ["-c", "credential.helper=", "-c", f"credential.helper=!{GH} auth git-credential"]
    r = subprocess.run([GIT, *login, *args], cwd=cwd or CLONE, capture_output=True, text=True,
                       timeout=300, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
    if r.returncode:
        log(f"git {args[0]} failed: {r.stderr.strip()[:200]}")
    return r.returncode == 0

def fresh_clone():
    if not os.path.isdir(os.path.join(CLONE, ".git")):
        return git("clone", "-q", "--depth", "1", "--branch", "main", REMOTE, CLONE,
                   cwd=os.path.dirname(CLONE))
    if any(os.path.isdir(os.path.join(CLONE, ".git", d)) for d in ("rebase-merge", "rebase-apply")):
        git("rebase", "--abort")  # left over from an interrupted run
    return git("fetch", "-q", "origin", "main") and git("reset", "-q", "--hard", "origin/main")

def publish(began):
    status = {"date": began[:10], "started": began, "finished": now(), "jobs": JOBS,
              "allOk": len(JOBS) == len(MORNING) + 1 and all(j["result"] == "success" for j in JOBS)}
    for attempt in range(3):
        if attempt:
            time.sleep(20)
        if not fresh_clone():
            continue
        with open(os.path.join(CLONE, "timer_status.json"), "w") as f:
            json.dump(status, f, indent=1)
            f.write("\n")
        if (git("add", "timer_status.json")
                and git("-c", "user.name=mac-timer", "-c", "user.email=noreply@anthropic.com",
                        "commit", "-q", "-m", f"timer status {status['date']}")
                and git("pull", "-q", "--rebase")
                and git("-c", "push.negotiate=true", "push", "-q", "origin", "main")):
            log("status published")
            return True
    log("status NOT published")
    return False

def main():
    if "--check" in sys.argv:
        ok = (gh("workflow", "list", "--limit", "200", tries=1) is not None
              and fresh_clone() and git("push", "--dry-run", "-q", "origin", "main"))
        log("check OK: gh and git push work from this timer" if ok else "check FAILED")
        return
    log("morning run begins")
    began = now()
    try:
        run_jobs()
    finally:
        publish(began)  # even if the run broke part way
    log("morning run ends")

def run_jobs():
    later = []
    for i, (wf, wait) in enumerate(MORNING):
        if i:
            time.sleep(GAP)
        run = start(wf)
        if run:
            finish(wf, run) if wait else later.append((wf, run))
    # Flash at 7:05am, and never before 15:05 UTC: Verify listings only follows after 15:00 UTC.
    seven = dt.datetime.now().replace(hour=7, minute=5, second=0).timestamp()
    utc = dt.datetime.now(dt.timezone.utc).replace(hour=15, minute=5, second=0).timestamp()
    while time.time() < max(seven, utc):
        time.sleep(30)
    run = start("flash")
    if run:
        finish("flash", run)
    for wf, run in later:
        finish(wf, run)

if __name__ == "__main__":
    main()
