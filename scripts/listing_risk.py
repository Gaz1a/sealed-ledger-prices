#!/usr/bin/env python3
"""Add a fake / scam risk score to every eBay listing in the scan outputs.

    python scripts/listing_risk.py ebay_sealed.json ebay_wants.json ...

Walks each JSON file, finds every listing (a dict with a title, a price and an
eBay url) and writes `risk: {score, band, flags}` onto it. Offline: no network
calls, so it costs nothing to run after each scan. The scoring is card-skill's
fake checker (scripts/vendor/fakecheck.py, MIT, Jake Schincariol), fed with the
fields our scans already collect: title, price, market, seller feedback count
and %, item location, and whether the listing is sealed product.

Bands: 0-19 low, 20-49 medium, 50+ high. A flag, never a filter: recs keep
showing, with the risk beside them. Only a price at half of market or less is
flagged here, since the scans hunt for discounts on purpose.
Idempotent: re-running replaces the old score.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
from fakecheck import score_listing  # noqa: E402

SEALED_FILES = {"ebay_sealed.json"}
SEALED_WORDS = ("booster box", "elite trainer", "etb", "sealed", "collection", "tin", "booster bundle",
                "blister", "premium", "half deck", "theme deck")


def _num(x):
    try:
        return float(str(x).replace("$", "").replace(",", "").replace("%", ""))
    except (TypeError, ValueError):
        return None


def is_listing(d):
    return isinstance(d, dict) and (d.get("title") or d.get("listing")) and _num(d.get("price")) is not None \
        and "ebay." in str(d.get("url") or "")


def to_listing(d, sealed_file):
    title = str(d.get("title") or d.get("listing") or "")
    title = re.sub(r"(?i)\bfull[\s-]?art cards?\b", "full art", title)  # not an "art card"
    low = title.lower()
    graded = any(w in low for w in ("psa ", "cgc ", "bgs ", "graded", "slab"))
    sealed = sealed_file or (not graded and any(w in low for w in SEALED_WORDS)
                             and "card" not in str(d.get("condition") or "").lower())
    market = _num(d.get("market")) or _num(d.get("marketPrice"))
    return {
        "title": title,
        "price": _num(d.get("price")),
        "market": market,
        "seller_feedback": _num(d.get("feedbackScore")),
        "seller_positive_pct": _num(d.get("feedbackPct")),
        "ships_from": d.get("itemLocation") or None,
        "sealed": sealed,
        "text": " ".join(str(d.get(k) or "") for k in ("subtitle", "shortDescription", "description")),
    }


def annotate(obj, sealed_file, counts):
    if isinstance(obj, dict):
        if is_listing(obj):
            r = score_listing(to_listing(obj, sealed_file))
            # Our scans hunt for under-market prices, so only a price at half of
            # market or less counts here; milder discounts are the point of a bargain.
            flags = [f for f in r["flags"] if not (f["code"] == "price" and f["weight"] < 35)]
            score = min(100, sum(f["weight"] for f in flags))
            band = "high" if score >= 50 else ("medium" if score >= 20 else "low")
            obj["risk"] = {"score": score, "band": band,
                           "flags": [f["code"] + " +" + str(f["weight"]) + ": " + f["reason"] for f in flags]}
            counts[band] = counts.get(band, 0) + 1
        for v in obj.values():
            if isinstance(v, (dict, list)):
                annotate(v, sealed_file, counts)
    elif isinstance(obj, list):
        for v in obj:
            annotate(v, sealed_file, counts)


def main(paths):
    for path in paths:
        if not os.path.exists(path):
            print("skip (missing):", path)
            continue
        with open(path, encoding="utf-8") as fh:
            raw = fh.read()
        doc = json.loads(raw)
        m = re.match(r"[\[{]\n( +)", raw)
        indent = len(m.group(1)) if m else None
        counts = {}
        annotate(doc, os.path.basename(path) in SEALED_FILES, counts)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=indent, ensure_ascii=True)
        print("%s: %s" % (path, ", ".join("%s %d" % kv for kv in sorted(counts.items())) or "no listings"))


if __name__ == "__main__":
    main(sys.argv[1:] or ["ebay_sealed.json", "ebay_wants.json", "ebay_kanto.json",
                          "ebay_jumbo.json", "flash.json"])
