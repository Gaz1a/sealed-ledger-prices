#!/usr/bin/env python3
"""Flash bargains: every 3 hours, look for NEW buy-it-now listings of wanted products
priced at or under Gaz's target, so a momentary dip is not missed between daily runs.

Scope: want-list rows (wants_auto.json) with a target of $10+; sealed product must be
eBay condition New with no opened/resealed wording; raw cards must be Ungraded with the
seller stating Near Mint or better. US sellers only, shipping known, seller 97%+ / 50+.
All-in = price + shipping (no sales tax) must be at or under target.
Only SEALED hits raise a GitHub alert; card hits wait for the morning photo check.

Output: flash.json (hits from the last 7 days, newest first) and, for NEW hits, one GitHub
issue per run (GitHub emails/pushes it to the repo owner). The daily Buy Hunter task then
verifies each hit against sold comps and logs it to the ledger.
Uses ~1 search call per want per run (~700/day), inside the 5,000/day Browse API quota."""
import datetime, json, os, re, subprocess, sys, time, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_ebay_wants import (NOISE, variant_ok, UNGRADED, get, has_num, nm_check, parse, price_of,  # noqa: E402
                             search, seller_ok, ship_of, token)
from scan_ebay_sealed import BAD_WORDS, NEW_CONDITION  # noqa: E402
import lang_check  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TAX = 1.00          # Gaz pays no sales tax on most purchases (Oct 28); taxed buys are logged with taxRate
MIN_TARGET = 10
ALERT_MIN_PCT, ALERT_MIN_FB = 99.0, 500   # seller bar for the GitHub alert only; every hit is still recorded
KEEP_DAYS = 7
NOW = datetime.datetime.now(datetime.timezone.utc)


def load(n, d):
    try:
        return json.load(open(os.path.join(ROOT, n)))
    except Exception:
        return d


def tcg_url(pid, cond):
    if not pid:
        return None
    u = f"https://www.tcgplayer.com/product/{pid}"
    return u + ("?Condition=Near+Mint&Language=English" if cond == "nm" else "")


def words(s):
    return [w.lower() for w in re.findall(r"[A-Za-z0-9]{3,}", s)
            if w.lower() not in {"pokemon", "the", "and", "box", "with", "pack", "packs", "card", "cards", "tcg"}]


JUNK = re.compile(r"choose your|you pick|pick your|\bsleeves?\b|acrylic|protector|\bcase\b|magnetic|display stand|\bempty\b|"
                  r"\bproxy\b|\bcoin\b|\bdice\b|\bmetal\b|\bgold\b|playmat|binder|\blot\b", re.I)
TYPES = [("booster box", r"booster box|booster display|display box|\b36 packs?\b"),
         ("booster bundle", r"booster bundle|\bbundle\b"),
         ("elite trainer box", r"elite trainer box|\betb\b"),
         ("tin", r"\btins?\b"), ("blister", r"blister"), ("collection", r"collection|premium|box set"),
         ("build & battle", r"build ?(&|and) ?battle"), ("booster pack", r"booster pack|\bsleeved\b")]


def ptype(text):
    t = text.lower()
    for name, rx in TYPES:
        if re.search(rx, t):
            return name
    return None


def pick_best(mine, n=2):
    """At most n hits per want per run. Dec 1: one run flagged 19 near-identical listings of one box.
    Among listings within 3% of the cheapest, the seller with the most feedback goes first."""
    if len(mine) <= n:
        return mine, []
    lo = min(x["allIn"] for x in mine)
    mine = sorted(mine, key=lambda x: (x["allIn"] > lo * 1.03, -(x.get("feedbackScore") or 0), x["allIn"]))
    mine[0]["alsoListed"] = len(mine) - n     # how many similar listings were left out
    return mine[:n], mine[n:]


def main():
    wa = load("wants_auto.json", {}).get("items", {})
    prices = load("prices.json", {}).get("prices", {})
    old = load("flash.json", {})
    hits = [h for h in old.get("hits", []) if (NOW - datetime.datetime.fromisoformat(h["found"])).days < KEEP_DAYS]
    # listings left out as extra copies of a hit (see pick_best): remembered so they are not "new" again next run
    skipped = {k: v for k, v in (old.get("skipped") or {}).items()
               if (NOW - datetime.datetime.fromisoformat(v)).days < KEEP_DAYS}
    seen = {h["itemId"] for h in hits} | set(skipped)
    H = {"Authorization": "Bearer " + token(), "X-EBAY-C-MARKETPLACE-ID": "EBAY_US"}

    rows = [(k, v) for k, v in wa.items()
            if (v.get("target") or 0) >= MIN_TARGET and v.get("cond") in ("sealed", "nm")
            and not k.startswith(("bk-", "jumbo-"))]
    rows.sort(key=lambda kv: -kv[1]["target"])
    new, nq = [], 0
    for wid, w in rows:
        tgt, cond, title = float(w["target"]), w["cond"], w.get("title") or ""
        wtext = f"{title} {w.get('set') or ''}"
        market = (prices.get(wid) or {}).get("market") or w.get("market")
        if not market:
            continue
        cap = min(tgt, float(market))            # never above target, never above market
        floor = 0.55 * float(market)             # far under market is almost always the wrong item or a fake
        pid = (prices.get(wid) or {}).get("productId") or w.get("tcgProductId")
        hi = max(2, round(cap / TAX, 2))
        lo = max(1, round(floor / TAX * 0.8))
        if cond == "sealed":
            setn = w.get("set") or ""
            q = f"{setn} {title}".strip() if setn and setn.lower() not in title.lower() else title
            filt = f"price:[{lo}..{hi}],priceCurrency:USD,buyingOptions:{{FIXED_PRICE}},conditionIds:{{{NEW_CONDITION}}},itemLocationCountry:US"
            need = words(q)[:4]
        else:
            name, num, clean = parse(title)
            q = f"{name} {num}" if num else clean
            filt = f"price:[{lo}..{hi}],priceCurrency:USD,buyingOptions:{{FIXED_PRICE}},conditionIds:{{{UNGRADED}}},itemLocationCountry:US"
            need = None
        nq += 1
        mine = []
        for h in search(q, H, filt, 25, 0, "newlyListed"):
            iid, t = h.get("itemId"), h.get("title", "")
            if not iid or iid in seen or not seller_ok(h):
                continue
            if JUNK.search(t) or not variant_ok(wtext, t):
                continue
            if cond == "sealed":
                if BAD_WORDS.search(t) or not all(x in t.lower() for x in need):
                    continue
                if ptype(title) and ptype(t) != ptype(title):
                    continue
            else:
                if NOISE.search(t) and not lang_check.langs(wtext):
                    continue
                if name.lower() not in t.lower() or (num and not has_num(t, num)):
                    continue
            price, sh = price_of(h), ship_of(h)
            if price is None or sh is None:
                continue
            all_in = round((price + sh) * TAX, 2)
            if all_in > cap or all_in < floor:
                continue
            if cond == "nm" and nm_check(iid, H) is not True:
                continue
            if cond == "sealed":   # sealed hits notify Gaz at once, so read the item's own Language field first
                asp = lang_check.aspect_language(get("https://api.ebay.com/buy/browse/v1/item/" + urllib.parse.quote(iid, safe=""), H) or {})
                if asp and not lang_check.listing_ok(wtext, asp):
                    continue
            seen.add(iid)
            mine.append({"itemId": iid, "found": NOW.isoformat(timespec="minutes"), "wantId": wid, "want": title,
                        "cond": cond, "listing": t, "url": h.get("itemWebUrl"), "price": price, "shipping": sh,
                        "allIn": all_in, "target": tgt, "market": market,
                        "pctUnderTarget": round(100 * (1 - all_in / tgt), 1),
                        "tcgUrl": tcg_url(pid, cond), "seller": (h.get("seller") or {}).get("username"),
                        "feedbackPct": (h.get("seller") or {}).get("feedbackPercentage"),
                        "feedbackScore": (h.get("seller") or {}).get("feedbackScore"),
                        "listed": h.get("itemCreationDate"), "image": (h.get("image") or {}).get("imageUrl"),
                        "photos": [x for x in [(h.get("image") or {}).get("imageUrl")] + [a.get("imageUrl") for a in (h.get("additionalImages") or [])] if x][:12]})
        keep, extra = pick_best(mine)
        for x in extra:
            skipped[x["itemId"]] = x["found"]
        new += keep
        time.sleep(0.2)

    new.sort(key=lambda x: -x["pctUnderTarget"])
    hits = new + hits
    from scan_ebay_wants import STATS
    refused = STATS["refused"]
    full = NOW.isoformat(timespec="minutes") if not refused else old.get("lastFullScan")
    json.dump({"generated": NOW.isoformat(timespec="minutes"), "queries": nq, "wants": len(rows),
               "refused": refused, "lastFullScan": full,
               **({"error": f"eBay refused {refused} of this run's searches (daily request allowance used up; resets midnight PT)"} if refused else {}),
               "hits": hits, "skipped": skipped},
              open(os.path.join(ROOT, "flash.json"), "w"), indent=1, ensure_ascii=False)
    print(f"{nq} queries, {refused} refused by eBay, {len(new)} new hits, {len(hits)} in the last {KEEP_DAYS} days")

    # Raw cards are condition-sensitive and seller-stated "NM" is often wrong, so card hits are NOT
    # pushed as alerts: the morning Buy Hunter checks every photo (front and back) first.
    # Sealed product is pushed straight away.
    # Alert only for sellers Gaz would buy from on sight (99%+ and 500+ feedback). Hits from smaller sellers stay in
    # flash.json for the Buy Hunter to judge (Dec 1: one alert carried 19 copies of a box from sellers under 100 feedback).
    new = [x for x in new if x["cond"] == "sealed"
           and float(x.get("feedbackPct") or 0) >= ALERT_MIN_PCT and int(x.get("feedbackScore") or 0) >= ALERT_MIN_FB]
    if new and os.environ.get("GH_TOKEN"):
        top = new[0]
        head = f"Bargain: {top['want'][:60]} ${top['allIn']:.2f} all-in (target ${top['target']:.2f})"
        if len(new) > 1:
            head += f" +{len(new) - 1} more"
        lines = ["Buy-it-now listings at or under your target, found by the 3-hourly scan. "
                 "Not yet checked against sold comps: the morning Buy Hunter verifies and logs them. @Gaz1a", ""]
        for x in new[:10]:
            mk = f", market ${x['market']:.2f}" if x.get("market") else ""
            lines += [f"**{x['want']}** ({'sealed' if x['cond'] == 'sealed' else 'NM, seller-stated'})",
                      f"Buy it now ${x['allIn']:.2f} all-in (${x['price']:.2f} + ${x['shipping']:.2f} ship, with tax) "
                      f"vs target ${x['target']:.2f}{mk}; {x['pctUnderTarget']}% under target",
                      f"Seller {x['seller']} ({x['feedbackPct']}%, {x['feedbackScore']})",
                      f"eBay: {x['url']}"]
            if x.get("tcgUrl"):
                lines.append(f"TCGplayer: {x['tcgUrl']}")
            lines.append("")
        subprocess.run(["gh", "issue", "create", "--title", head, "--label", "bargain", "--body", "\n".join(lines)],
                       check=False)


if __name__ == "__main__":
    main()
