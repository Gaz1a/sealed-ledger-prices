#!/usr/bin/env python3
"""Daily eBay Browse API scan driven by the want list: wants_auto.json (exported daily from the
ledger: every unowned single, Kanto gap and collector print) or, if that is missing/stale, wants.json.
Raw singles only: eBay condition Ungraded, and each kept listing is checked for the
"Near mint or better" condition descriptor (nmVerified).
Finds (1) single listings at/near each wanted card's max price and (2) lots that name wanted cards.
Mechanical matching only; Claude judges photos, condition and value. Writes ebay_wants.json."""
import json, os, re, sys, time, base64, datetime, html, urllib.request, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lang_check  # noqa: E402  (one language rule for every scan)
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CID, CSEC = os.environ.get("EBAY_CLIENT_ID"), os.environ.get("EBAY_CLIENT_SECRET")
UA = "sealed-ledger-wants-scout/1.0"
TAX = 1.00          # Gaz pays no sales tax on most purchases (Oct 28); taxed buys are logged with taxRate
MIN_FB, MIN_PCT = 50, 97.0
MAX_LOT_DETAIL = 60
NOISE = re.compile(r"\bpsa\b|\bcgc\b|\bbgs\b|\bgraded\b|\bslab\b|\breprint\b|\bcustom\b|\bproxy\b|\bfake\b|\bplush\b|"
                   r"\bfigure\b|\bfunko\b|\bsticker\b|\bjumbo\b|\boversized?\b|\bjapanese\b|\bkorean\b|\bchinese\b|"
                   r"\bdigital\b|\bcode card\b|\bdamaged\b|\bheavily played\b|\bpoor\b|\bhp\b|\bmp\b|\bmetal card\b|\bfan ?art\b|\blp\b|\bplayed\b|\bmoderately\b|\bdmg\b|\bcreased?\b", re.I)
LOT = re.compile(r"\blots?\b|\bbundle\b|\bcollection\b|\bx\s?\d+\b|\b\d+\s?(cards?|pcs|pieces)\b|\bcomplete\b|\bholos?\b", re.I)
LOTQ = ["gyarados lot pokemon cards", "magikarp lot pokemon cards", "gyarados magikarp lot",
        "base set holo lot", "jungle holo lot", "fossil holo lot", "team rocket holo lot",
        "wotc holo rare lot pokemon", "vintage pokemon holo lot"]

NOISE_J = re.compile(NOISE.pattern.replace(r"\bjumbo\b|\boversized?\b|", ""), re.I)   # jumbo wants must NOT be filtered out for saying "jumbo"
def is_j(wid): return wid.startswith("jumbo-")
UNGRADED = "4000"   # eBay trading-card condition id for raw (ungraded) cards
PLAYED = re.compile(r"lightly played|moderately played|heavily played|damaged|excellent|very good|poor", re.I)

def nm_check(item_id, H):
    """True = seller states Near mint or better; False = states a played grade; None = not stated."""
    d = get("https://api.ebay.com/buy/browse/v1/item/" + urllib.parse.quote(item_id, safe=""), H) or {}
    vals = [v.get("content", "") for cd in (d.get("conditionDescriptors") or []) for v in (cd.get("values") or [])]
    txt = " ".join(vals)
    if re.search(r"near mint or better|near mint|\bmint\b", txt, re.I): return True
    if PLAYED.search(txt): return False
    return None

def load_wants():
    wa = load("wants_auto.json", {})
    try:
        if (datetime.date.today() - datetime.date.fromisoformat(str(wa.get("generated", ""))[:10])).days <= 45:
            return {k: v.get("title") for k, v in (wa.get("items") or {}).items() if v.get("cond") == "nm"}, "wants_auto.json"
    except Exception:
        pass
    return load("wants.json", {}), "wants.json"

def load(n, d):
    p = os.path.join(ROOT, n)
    return json.load(open(p)) if os.path.exists(p) else d

STATS = {"calls": 0, "refused": 0}     # eBay API calls made by this run / refused with HTTP 429 (daily allowance used up)

def get(url, h=None, tries=3):
    ebay = "api.ebay.com" in url
    for i in range(tries):
        try:
            if ebay: STATS["calls"] += 1
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, **(h or {})}), timeout=25) as r:
                return json.load(r)
        except Exception as e:
            if ebay and getattr(e, "code", None) == 429:
                # Dec 1: eBay's daily Browse allowance (5,000 calls, resets midnight PT) was running out every afternoon.
                # A refused call cannot succeed on a retry, so stop at once and count it.
                STATS["refused"] += 1
                if STATS["refused"] <= 5: print("FAIL", url[:100], e, file=sys.stderr)
                return None
            if i == tries - 1: print("FAIL", url[:100], e, file=sys.stderr); return None
            time.sleep(2 * (i + 1))

def allowance(H=None):
    """eBay's own report for the Browse API: {"limit", "remaining", "reset" (ISO, UTC), "hours" (to reset)} or None.
    Uses the Developer Analytics API, which does not count against the Browse allowance."""
    try:
        H = H or {"Authorization": "Bearer " + token()}
        d = get("https://api.ebay.com/developer/analytics/v1_beta/rate_limit/?api_context=buy&api_name=browse", H, tries=1) or {}
        STATS["calls"] -= 1
        for api in d.get("rateLimits") or []:
            for res in api.get("resources") or []:
                if res.get("name") == "buy.browse":
                    r = (res.get("rates") or [{}])[0]
                    reset = datetime.datetime.fromisoformat(r["reset"].replace("Z", "+00:00"))
                    hrs = max(0.0, (reset - datetime.datetime.now(datetime.timezone.utc)).total_seconds() / 3600)
                    return {"limit": r.get("limit"), "remaining": r.get("remaining"), "reset": r.get("reset"), "hours": round(hrs, 2)}
    except Exception:
        pass
    return None

def _summary():
    if STATS["calls"] or STATS["refused"]:
        a = allowance() if CID and CSEC else None
        print(f"eBay calls this run: {STATS['calls']} made, {STATS['refused']} refused (429)"
              + (f"; allowance now {a['remaining']} of {a['limit']}, resets in {a['hours']}h" if a else ""), file=sys.stderr)

import atexit; atexit.register(_summary)

def token():
    if not CID or not CSEC: sys.exit("EBAY_CLIENT_ID / EBAY_CLIENT_SECRET not set")
    a = base64.b64encode(f"{CID}:{CSEC}".encode()).decode()
    b = urllib.parse.urlencode({"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"}).encode()
    r = urllib.request.Request("https://api.ebay.com/identity/v1/oauth2/token", data=b,
        headers={"Authorization": f"Basic {a}", "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(r, timeout=25) as x: return json.load(x)["access_token"]

NUM = re.compile(r"(?<![\w/])([0-9A-Z]{1,4}/[0-9A-Z]{2,4})(?![\w/])")
def parse(title):
    t = re.sub(r"\(.*?\)", "", title)
    m = NUM.search(t)
    name = re.split(r"\s[-—–]\s|\s#|\s\d", t)[0].strip()
    return name, (m.group(1) if m else None), t.strip()

def target(m):
    return m * (1.0 if m < 10 else .9 if m < 100 else .85 if m < 300 else .8)

try:  # eBay Live show sellers: Gaz skips these (items are held for a live show, not buyable now)
    LIVE_SELLERS = {x.lower() for x in json.load(open(os.path.join(ROOT, "data", "live_sellers.json")))}
except Exception:
    LIVE_SELLERS = set()

def seller_ok(h):
    s = h.get("seller", {})
    if (s.get("username") or "").lower() in LIVE_SELLERS: return False
    return (s.get("feedbackScore") or 0) >= MIN_FB and float(s.get("feedbackPercentage") or 0) >= MIN_PCT

def price_of(h):
    v = ((h.get("price") or h.get("currentBidPrice") or {}).get("value"))
    return float(v) if v is not None else None

def ship_of(h):
    for s in h.get("shippingOptions") or []:
        c = s.get("shippingCost")
        if c: return float(c["value"])
    return None

def has_num(text, num):
    return bool(num) and re.search(r"(?<![\w/])" + re.escape(num) + r"(?![\w/])", text, re.I) is not None

LANG = re.compile(r"\bjapanese\b|\bjapan\b|\bjpn?\b|\bkorean\b|\bchinese\b|\bs-chinese\b|\bt-chinese\b|\bthai\b|\bindonesian\b", re.I)
REPRINT = re.compile(r"celebrations?|classic collection|25th|30th|anniversary|evolutions|reprint|base set 2|legendary collection", re.I)
SPECIAL = [r"cosmos", r"\bstamp(ed)?\b", r"pre-?release", r"\bstaff\b", r"misprint|error card"]


def variant_ok(want, listing):
    """Reject the wrong print: reverse vs non-reverse, edition, shadowless, reprints, language."""
    w, l = want.lower(), listing.lower()
    if ("reverse" in w) != ("reverse" in l):
        return False
    if "1st edition" in w and not re.search(r"1st|first", l):
        return False
    if "1st edition" not in w and re.search(r"\b1st ed|first edition|1st edition", l):
        return False
    if "shadowless" in w and "shadowless" not in l:
        return False
    if "shadowless" not in w and "shadowless" in l and "unlimited" not in w:
        return False
    if not REPRINT.search(w):
        if REPRINT.search(l):
            return False
    for m in SPECIAL:   # special prints: cosmos holo, stamped, prerelease, staff, error
        if bool(re.search(m, w)) != bool(re.search(m, l)):
            return False
    # Same language version as the want. Before Dec 1 a non-English want accepted ANY language word,
    # so a Chinese listing passed for a Japanese want, and "Pokemon Japan" rows were read as English.
    if not lang_check.listing_ok(want, listing, need_marker=True):
        return False
    return True


def search(q, H, filt, limit=50, offset=0, sort="newlyListed"):
    url = ("https://api.ebay.com/buy/browse/v1/item_summary/search?q=" + urllib.parse.quote(q) +
           "&filter=" + urllib.parse.quote(filt) + f"&limit={limit}&offset={offset}&sort={sort}")
    return (get(url, H) or {}).get("itemSummaries", [])

def main():
    (wants, wsrc), prices = load_wants(), load("prices.json", {}).get("prices", {})
    H = {"Authorization": "Bearer " + token(), "X-EBAY-C-MARKETPLACE-ID": "EBAY_US"}
    W = {}
    for wid, title in wants.items():
        if is_j(wid): continue   # jumbo wants are scanned by scripts/scan_ebay_jumbo.py (all jumbo ids, rotating)
        if wid.startswith("bk-"): continue   # Portuguese Devir booklets are scanned daily by scripts/bk_booklets.py (worldwide, all-in, BIN only)
        name, num, clean = parse(title)
        mk = (prices.get(wid) or {}).get("market")
        if is_j(wid):
            mk = ((load("jumbo_prices.json", {}).get("items", {}).get(wid[6:], {}) or {}).get("card") or {}).get("market")
        W[wid] = {"title": title, "name": name, "num": num, "clean": clean, "market": mk, "target": round(target(mk), 2) if mk else None}
    singles, seen = [], set()
    nq = 0
    for wid, w in W.items():
        if not w["market"] or (w["market"] < 8 and not is_j(wid)): continue   # cheap commons are only worth buying inside lots
        q = f"{w['name']} {w['num']}" if w["num"] else w["clean"]
        if is_j(wid): q = f"{w['name']} jumbo"
        filt = f"price:[{max(2, round(w['market'] * 0.50))}..{round(w['market'] * 1.6)}],priceCurrency:USD,buyingOptions:{{FIXED_PRICE|AUCTION}},conditionIds:{{{UNGRADED}}}"
        if is_j(wid): filt = f"price:[1..{max(15, round(w['market'] * 4))}],priceCurrency:USD,buyingOptions:{{FIXED_PRICE|AUCTION}}"
        kept = 0
        nq += 1
        for h in search(q, H, filt, 40, 0, "price"):
            t = h.get("title", "")
            noise = NOISE_J if is_j(wid) else NOISE
            if is_j(wid):
                if "[JP]" in w["title"]:   # Japanese prints are wanted: do not drop listings for saying "japanese"
                    noise = re.compile(noise.pattern.replace(r"\bjapanese\b|", ""), re.I)
            elif lang_check.langs(w["title"]):   # non-English want: variant_ok decides the language, not the noise list
                noise = re.compile(noise.pattern.replace(r"\bjapanese\b|\bkorean\b|\bchinese\b|", ""), re.I)
            if h["itemId"] in seen or noise.search(t) or not seller_ok(h): continue
            if is_j(wid) and not re.search(r"jumbo|oversize", t, re.I): continue
            if w["name"].lower() not in t.lower(): continue
            if w["num"] and not has_num(t, w["num"]): continue
            if not is_j(wid) and not variant_ok(w["title"], t): continue   # wrong print (reverse, cosmos, edition, reprint, language)
            if not w["num"] and not all(x.lower() in t.lower() for x in re.findall(r"[A-Za-z]{3,}", w["clean"])[:3]): continue
            sh = ship_of(h); price = price_of(h)
            if price is None: continue
            all_in = round((price + (sh or 0)) * TAX, 2)
            if all_in > w["target"] * 1.15: continue
            if kept >= 2: break
            nm = None if is_j(wid) else nm_check(h["itemId"], H)
            if nm is False: continue   # seller states a played grade: never a candidate
            kept += 1
            seen.add(h["itemId"])
            singles.append({"wantId": wid, "want": w["title"], "market": w["market"], "target": w["target"],
                "title": t, "url": h.get("itemWebUrl"), "price": price, "shipping": sh, "shipUnknown": sh is None, "allIn": all_in,
                "underTarget": all_in <= w["target"], "buyingOptions": h.get("buyingOptions"),
                "bids": h.get("bidCount"), "itemEndDate": h.get("itemEndDate"), "condition": h.get("condition"), "nmVerified": nm,
                "itemLocation": (h.get("itemLocation") or {}).get("country"),
                "seller": h.get("seller", {}).get("username"), "feedbackPct": h.get("seller", {}).get("feedbackPercentage"),
                "feedbackScore": h.get("seller", {}).get("feedbackScore"), "image": (h.get("image") or {}).get("imageUrl"),
                "photos": [x for x in [(h.get("image") or {}).get("imageUrl")] + [a.get("imageUrl") for a in (h.get("additionalImages") or [])] if x][:12]})
        time.sleep(0.25)
    names = {w["name"].lower() for w in W.values() if w["name"]}
    cands = {}
    for q in LOTQ:
        filt = "price:[5..250],priceCurrency:USD,buyingOptions:{FIXED_PRICE|AUCTION}"
        for off in (0, 100):
            nq += 1
            for h in search(q, H, filt, 100, off):
                t = h.get("title", "")
                if h["itemId"] in cands or NOISE.search(t) or not LOT.search(t) or not seller_ok(h): continue
                if not any(n in t.lower() for n in names) and not re.search(r"base set|jungle|fossil|team rocket|gym|neo", t, re.I): continue
                cands[h["itemId"]] = h
            time.sleep(0.25)
    lots = []
    for h in sorted(cands.values(), key=lambda x: price_of(x) or 1e9)[:MAX_LOT_DETAIL * 2]:
        if len(lots) >= MAX_LOT_DETAIL: break
        d = get("https://api.ebay.com/buy/browse/v1/item/" + urllib.parse.quote(h["itemId"], safe=""), H) or {}
        desc = html.unescape(re.sub(r"<[^>]+>", " ", d.get("description") or d.get("shortDescription") or ""))
        text = h["title"] + " " + desc
        matched = [wid for wid, w in W.items() if w["num"] and w["name"].lower() in text.lower() and has_num(text, w["num"])]
        namedhit = re.search(r"gyarados|magikarp", text, re.I) is not None
        if not matched and not namedhit: continue
        photos = [(h.get("image") or {}).get("imageUrl")] + [i.get("imageUrl") for i in (d.get("additionalImages") or h.get("additionalImages") or [])]
        lots.append({"itemId": h["itemId"], "title": h["title"], "url": h.get("itemWebUrl"), "price": price_of(h),
            "shipping": ship_of(h), "shipUnknown": ship_of(h) is None, "buyingOptions": h.get("buyingOptions"), "itemEndDate": h.get("itemEndDate"),
            "seller": h.get("seller", {}).get("username"), "feedbackScore": h.get("seller", {}).get("feedbackScore"),
            "feedbackPct": h.get("seller", {}).get("feedbackPercentage"), "returnsAccepted": (d.get("returnTerms") or {}).get("returnsAccepted"),
            "condition": h.get("condition"), "matchedIds": matched, "photos": [p for p in photos if p][:12], "desc": re.sub(r"\s+", " ", desc)[:700]})
        time.sleep(0.3)
    keep = load("ebay_wants.json", {}).get("booklets")   # written daily by scripts/bk_booklets.py; preserve it
    out = {"generated": datetime.date.today().isoformat(), "wantsSource": wsrc, "wants": len(W), "queries": nq, "singles": singles, "lots": lots}
    if keep: out["booklets"] = keep
    jk = load("ebay_wants.json", {}).get("jumbo")      # written by scripts/scan_ebay_jumbo.py; preserve it
    if jk: out["jumbo"] = jk
    json.dump(out, open(os.path.join(ROOT, "ebay_wants.json"), "w"), indent=1)
    print(len(singles), "singles,", len(lots), "lots,", nq, "queries")

if __name__ == "__main__":
    main()
