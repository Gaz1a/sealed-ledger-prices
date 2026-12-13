#!/usr/bin/env python3
"""Morning timer for the Mac mini: starts the price and eBay workflows on time,
because GitHub's own schedules run hours late. Uses the existing `gh` login.
--check only proves gh can be reached (starts nothing)."""
import json, subprocess, sys, time, datetime as dt

GH = "/opt/homebrew/bin/gh"
REPO = "Gaz1a/sealed-ledger-prices"
GAP = 180  # seconds between jobs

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

def start(wf):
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
            return run
    log(f"{wf}: asked, but the run did not show up")
    return None

def finish(wf, run, limit=45 * 60):
    end = time.time() + limit
    while time.time() < end:
        out = gh("run", "view", str(run), "--json", "status,conclusion")
        if out:
            r = json.loads(out)
            if r["status"] == "completed":
                log(f"{wf}: {'OK' if r['conclusion'] == 'success' else 'FAILED (' + r['conclusion'] + ')'}")
                return
        time.sleep(30)
    log(f"{wf}: still running after {limit // 60} min")

def main():
    if "--check" in sys.argv:
        ok = gh("workflow", "list", "--limit", "200", tries=1)
        log("check OK: gh login works from this timer" if ok else "check FAILED")
        return
    log("morning run begins")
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
    log("morning run ends")

if __name__ == "__main__":
    main()
