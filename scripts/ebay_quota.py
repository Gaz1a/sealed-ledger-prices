#!/usr/bin/env python3
"""eBay request allowance: what eBay itself reports (limit, remaining, reset time) for this app.

Calls the Developer Analytics API (does not count against the Browse allowance) and appends one
point to ebay_quota.json, so the drop in "remaining" over a day shows which scans use the allowance.
Usage: python scripts/ebay_quota.py [label]     (label = which workflow asked, optional)
"""
import datetime, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_ebay_wants import get, token  # noqa: E402

OUT = "ebay_quota.json"


def read():
    H = {"Authorization": "Bearer " + token()}
    d = get("https://api.ebay.com/developer/analytics/v1_beta/rate_limit/", H) or {}     # every API this app can call
    rows = []
    for api in d.get("rateLimits") or []:
        if api.get("apiContext") not in ("buy", "developer"):
            continue
        for res in api.get("resources") or []:
            for r in res.get("rates") or []:
                rows.append({"api": api.get("apiName"), "resource": res.get("name"), "limit": r.get("limit"),
                             "remaining": r.get("remaining"), "reset": r.get("reset"), "window": r.get("timeWindow")})
    return rows


def main():
    label = sys.argv[1] if len(sys.argv) > 1 else ""
    rows = read()
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    try:
        doc = json.load(open(OUT))
    except Exception:
        doc = {"points": []}
    br = next((r for r in rows if r["resource"] == "buy.browse"), None)
    doc["generated"] = now
    doc["resources"] = [r for r in rows if r["limit"]]
    if br:
        doc["browse"] = br
        doc["points"] = (doc.get("points") or [])[-400:] + [{"t": now, "remaining": br["remaining"], "label": label}]
    json.dump(doc, open(OUT, "w"), indent=1)
    for r in doc["resources"]:
        print(f"{r['api']:<14} {r['resource']:<34} limit {r['limit']:>7}  remaining {r['remaining']:>7}  reset {r['reset']}  window {r['window']}s")
    if not rows:
        print("no rate-limit data returned"); sys.exit(1)


if __name__ == "__main__":
    main()
