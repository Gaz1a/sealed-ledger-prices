#!/usr/bin/env python3
"""Drop score: which English drops are worth lining up for at MSRP, in dollars (built Dec 2 2026 for Gaz).

For every English set releasing in the next 9 months, and those out in the last 8 weeks, each standard sealed
product (Elite Trainer Box, Pokemon Center ETB, booster box, Booster Bundle, Build & Battle Box, 3-pack blister)
is priced from tcgcsv.com (TCGplayer's own market prices). No store page is read.

  presale   the price now as a multiple of MSRP: what people pay to skip the queue
  track     what the SAME product from earlier sets of the same type sells for now, as a multiple of MSRP
            (sets out 8 to 60 weeks): where the price settles once the launch rush is over
  expected  the LOWER of the two, because presale prices fall after release
  verdict   LINE UP (expected 1.5x MSRP or more and $15+ a unit), ONLY IF EASY (1.2x: the ledger's usual
            15% under market), SKIP

It also reads restock_news.json (public RSS headlines) for a named product at a retail price well under the
TCGplayer market, or a lottery / invite / queue for one: the moments MSRP stock can really be had.

Self-checking: every call is logged in data/drop_calls.json and scored 8 weeks after release against the real
price; once 4 calls have resolved, later estimates are scaled by how far the earlier ones were off.

Writes drop_scores.json (the daily email reads its 'email' lines), drop_scores.md and data/drop_calls.json.
MSRPs live in data/msrp_kinds.json. Japanese sets are left out: there is no US MSRP to buy them at."""
import datetime, glob, json, os, re, statistics, sys, time, unicodedata, urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from scan_market import is_sealed  # noqa: E402  (the weekly radar's sealed-product filter)

BASE = "https://tcgcsv.com/tcgplayer"
CAT = 3                                    # Pokemon (English)
AHEAD_DAYS = 270                           # look this far ahead
RECENT_DAYS = 55                           # "just out": prices still falling from launch
TRACK_MIN_DAYS, TRACK_MAX_DAYS = 56, 420   # settled sets that make the track record (8 to 60 weeks)
ID_SPAN = 2500                             # tcgcsv gives some old groups a fresh date; only group ids near the newest are read
LINE_UP_X, LINE_UP_GAIN, EASY_X = 1.5, 15.0, 1.2
LEAD_UNDER, LEAD_MAX_AGE = 0.15, 3         # a retail price counts when 15%+ under market; a headline older than 3 days is not news
COUNTDOWN = (14, 7, 3, 1)                  # days before release on which the email repeats the call
SETTLE_DAYS, MIN_RESOLVED = 56, 4          # a call is scored 8 weeks after release; scaling starts at 4 scored calls
STD_MAIN = ("pc_etb", "etb", "box", "bundle", "bnb", "blister3")
STD_SPECIAL = ("pc_etb", "etb", "bundle")
ERA_NAMES = {"mega evolution", "scarlet & violet", "scarlet and violet", "sword & shield", "sword and shield"}

NOT_ONE_UNIT = re.compile(r"\bcase\b|\bdisplay\b|set of \w+|\blot\b|\bhalf\b|\benhanced\b|\b18[- ]pack|\b(2|two)[- ]pack\b|"
                          r"stadium|code card|\bart bundle\b|\bempty\b|\bsleeves?\b|\bbox only\b", re.I)


def norm(s):
    """Lower case, accents and fancy dashes removed, spaces collapsed."""
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", re.sub(r"[-_/]+", " ", s.lower())).strip()


def kind_of(name):
    """Which product a TCGplayer name is: a standard kind, a one-off with its own MSRP on file ('x:...'), or None.
    Cases, displays and multi-unit sets are not one unit."""
    if not name or NOT_ONE_UNIT.search(name):
        return None
    n = norm(name)
    for k, c in CUSTOM.items():
        if n.startswith(c["match"]):
            return k
    if "elite trainer box" in n:
        return "pc_etb" if "pokemon center" in n else "etb"
    if "booster bundle" in n:
        return "bundle"
    if re.search(r"\bbooster box\b", n):
        return "box"
    if re.search(r"\b3 pack blister", n):
        return "blister3"
    if re.search(r"build (&|and) battle box", n):
        return "bnb"
    return None


def load(name, default):
    try:
        return json.load(open(os.path.join(ROOT, name), encoding="utf-8"))
    except Exception:
        return default


MSRP = load("data/msrp_kinds.json", {}).get("kinds", {})


def custom_kinds(products):
    """One-off products with their own MSRP: [{match, label, msrp, source}] -> {'x:<match>': {...}} (name must start with match)."""
    return {"x:" + norm(c["match"]): dict(c, match=norm(c["match"])) for c in products or [] if c.get("match") and c.get("msrp")}


CUSTOM = custom_kinds(load("data/msrp_kinds.json", {}).get("products"))


def msrp_of(kind):
    return (MSRP.get(kind) or CUSTOM.get(kind) or {}).get("msrp")


def label_of(kind):
    return (MSRP.get(kind) or CUSTOM.get(kind) or {}).get("label", kind)


def email_day(now=None):
    """The Pacific date of the next daily email (10:22am PT). The report is written as of that day, so a new call or a
    retail lead appears in exactly one email, whenever GitHub happens to run this job."""
    from zoneinfo import ZoneInfo
    now = now or datetime.datetime.now(ZoneInfo("America/Los_Angeles"))
    return now.date() if (now.hour, now.minute) < (10, 22) else now.date() + datetime.timedelta(days=1)


def parse_day(s):
    try:
        return datetime.date.fromisoformat((s or "")[:10])
    except ValueError:
        return None


def core_name(set_name):
    """'ME07: Flowing Fists' -> 'Flowing Fists'."""
    return re.sub(r"^[A-Za-z0-9]+:\s*", "", set_name or "").strip()


def money(v):
    return "n/a" if v is None else f"${v:,.2f}"


def usd(v):
    return "n/a" if v is None else f"${v:,.0f}"


# ---------------------------------------------------------------- fetch (GitHub Actions only: tcgcsv.com)
def get(url, tries=4):
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "sealed-ledger-drop-score/1.0"})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.load(r)
        except Exception as e:
            if i == tries - 1:
                print("FAIL", url, e, file=sys.stderr)
                return None
            time.sleep(1.5 * (i + 1))


def product_rows(prods, prices):
    """tcgcsv products + prices of one group -> sealed rows {pid, name, kind, market, low, rel, presale}."""
    price = {}
    for r in prices:
        cur = price.get(r["productId"])
        if cur is None or (r.get("marketPrice") and not cur.get("marketPrice")):
            price[r["productId"]] = r
    rows = []
    for p in prods:
        if not is_sealed(p):
            continue
        r = price.get(p["productId"]) or {}
        pi = p.get("presaleInfo") or {}
        rows.append({"pid": p["productId"], "name": p["name"], "kind": kind_of(p["name"]),
                     "market": r.get("marketPrice"), "low": r.get("lowPrice"),
                     "rel": (pi.get("releasedOn") or "")[:10] or None, "presale": bool(pi.get("isPresale"))})
    return rows


def fetch_group(g):
    gid = g["groupId"]
    prods, prices = get(f"{BASE}/{CAT}/{gid}/products"), get(f"{BASE}/{CAT}/{gid}/prices")
    if not prods or not prices:
        return g, None
    return g, product_rows(prods.get("results", []), prices.get("results", []))


def pick_groups(groups, today):
    """Groups whose date falls in the window. Old groups that carry a fresh date are dropped by their low id."""
    if not groups:
        return []
    floor = max(g["groupId"] for g in groups) - ID_SPAN
    lo, hi = today - datetime.timedelta(days=TRACK_MAX_DAYS), today + datetime.timedelta(days=AHEAD_DAYS)
    out = []
    for g in sorted(groups, key=lambda g: g["groupId"], reverse=True):
        pub = parse_day(g.get("publishedOn"))
        if pub and lo <= pub <= hi and g["groupId"] >= floor:
            out.append(g)
    return out


# ---------------------------------------------------------------- scoring (pure: no network, no clock)
def snapshots():
    out = []
    for f in sorted(glob.glob(os.path.join(ROOT, "snapshots/*.json"))):
        try:
            out.append((datetime.date.fromisoformat(os.path.basename(f)[:-5]), json.load(open(f))))
        except Exception:
            pass
    return out


def presale_peak(snaps, pid, release):
    """Highest market price in our weekly snapshots before release day, or None."""
    vals = [s[str(pid)][0] for d, s in snaps if d < release and str(pid) in s and s[str(pid)][0]]
    return max(vals) if vals else None


def summarize(rows):
    if not rows:
        return None
    xs = sorted(r["x"] for r in rows)
    return {"sets": len(xs), "medianX": round(statistics.median(xs), 2), "lowX": xs[0], "highX": xs[-1],
            "detail": [{"set": r["set"], "weeksOut": r["weeks"], "now": r["now"], "x": r["x"]} for r in sorted(rows, key=lambda r: r["weeks"])]}


def track_for(track, kind, typ):
    """(multiple of MSRP earlier sets settled at, how many sets, wording). Thin samples take the lowest set, not the median."""
    t = track.get(kind) or {}
    same, allt = t.get(typ), t.get("all")
    if same and same["sets"] >= 3:
        return same["medianX"], same["sets"], f"the last {same['sets']} {typ} sets sell at {same['medianX']}x MSRP now"
    if same:
        return same["lowX"], same["sets"], f"the weaker of the last {same['sets']} {typ} set(s) sells at {same['lowX']}x MSRP now"
    if allt and allt["sets"] >= 3:
        return allt["medianX"], allt["sets"], f"the last {allt['sets']} sets of any type sell at {allt['medianX']}x MSRP now"
    return None, 0, "no track record yet"


def expected_multiple(presale_x, track_x, slide):
    """What a unit bought at MSRP should be worth once things settle, as a multiple of MSRP, and how we got it."""
    if track_x is not None and presale_x is not None:
        return min(presale_x, track_x), "lower of presale and track record"
    if track_x is not None:
        return track_x * 0.9, "track record less 10% (no presale price yet)"
    if presale_x is not None:
        if slide is not None:
            return min(presale_x, presale_x * (1 + slide)), "presale less the usual fall after release"
        return 1 + (presale_x - 1) * 0.5, "half the presale premium (no track record)"
    return None, "no data"


def verdict_for(exp_x, msrp, prev=None):
    """LINE UP / ONLY IF EASY / SKIP. A call that was already made needs a clear move to change (no daily flip-flop)."""
    if exp_x is None:
        return "NO PRICE YET"
    up_x, up_gain = (LINE_UP_X - 0.1, LINE_UP_GAIN - 3) if prev == "LINE UP" else (LINE_UP_X, LINE_UP_GAIN)
    if exp_x >= up_x and msrp * (exp_x - 1) >= up_gain:
        return "LINE UP"
    easy = EASY_X - 0.05 if prev in ("LINE UP", "ONLY IF EASY") else EASY_X
    return "ONLY IF EASY" if exp_x >= easy else "SKIP"


def calibration(calls):
    """How far settled prices came in against our raw estimates: (factor applied to new estimates, calls scored)."""
    r = [c["outcome"]["x"] / c["rawX"] for c in calls.values() if c.get("outcome") and c.get("rawX")]
    if len(r) < MIN_RESOLVED:
        return 1.0, len(r)
    return round(max(0.6, min(1.2, statistics.median(r))), 3), len(r)


def reprint_headline(core, news, today):
    c = norm(core)
    if len(c) < 5:
        return None
    cut = (today - datetime.timedelta(days=21)).isoformat()
    for n in news:
        t = norm(n.get("title"))
        if c in t and re.search(r"reprint|print run|overprint", t) and (n.get("published") or n.get("firstSeen") or "")[:10] >= cut:
            return n.get("title")
    return None


def build(groups, fetched, snaps, news, calls, today, shown=None):
    """groups (tcgcsv), fetched {groupId: sealed rows}, snapshots, headlines, earlier calls, leads already emailed
    -> (report, updated calls, updated shown). 'today' is the day of the email the report is for."""
    calls = json.loads(json.dumps(calls or {}))
    shown = json.loads(json.dumps(shown or {}))
    shown.setdefault("leads", {})
    factor, resolved = calibration(calls)
    def phase(p):
        age = (today - p["date"]).days
        if age < 0 or (p.get("presale") and not p.get("rel")):
            return "upcoming"                     # presale with no date of its own: a later wave of a set that is out
        if age <= RECENT_DAYS:
            return "recent"
        return "track" if TRACK_MIN_DAYS <= age <= TRACK_MAX_DAYS else None

    sets = []
    for g in groups:
        pub, rows = parse_day(g.get("publishedOn")), fetched.get(g["groupId"])
        if not pub or not rows:
            continue
        best = {}                                 # (kind, phase) -> cheapest priced product
        for p in rows:
            k = p["kind"]
            if not k or not msrp_of(k):
                continue
            price = p["market"] or p["low"]
            c = dict(p, price=price, basis=("market" if p["market"] else "lowest listing") if price else None,
                     date=parse_day(p.get("rel")) or pub)
            key = (k, phase(c))
            cur = best.get(key)
            if cur is None or (price is not None and (cur["price"] is None or price < cur["price"])):
                best[key] = c
        if not best:
            continue
        kinds = {k for k, _ in best}
        if "box" in kinds:
            typ = "main"
        elif pub <= today or len(kinds & set(STD_MAIN)) >= 3:
            typ = "special"
        else:
            typ = "unknown"                       # too early to tell: judged against sets of any type
        sets.append({"gid": g["groupId"], "name": g["name"], "core": core_name(g["name"]), "pub": pub, "type": typ,
                     "best": best, "kinds": kinds, "rows": rows})

    # track record: settled sets, by product kind and set type; and how far presale prices fell
    by, slides = {}, {}
    for s in sets:
        for (k, ph), p in s["best"].items():
            x = p["market"] / msrp_of(k) if p["market"] else None
            age = (today - p["date"]).days
            if k not in STD_MAIN:
                continue                          # one-off products have no earlier set to compare with
            if ph == "track" and x and 0.3 <= x <= 30:
                row = {"set": s["core"], "weeks": round(age / 7), "now": p["market"], "x": round(x, 2)}
                by.setdefault(k, {}).setdefault(s["type"], []).append(row)
                by[k].setdefault("all", []).append(row)
            if ph in ("recent", "track") and age >= 14 and p["market"]:
                peak = presale_peak(snaps, p["pid"], p["date"])
                if peak:
                    slides.setdefault(k, []).append(round(p["market"] / peak - 1, 3))
    track = {k: dict({"label": label_of(k), "msrp": msrp_of(k)}, **{t: summarize(r) for t, r in v.items()},
                     presaleFall=round(statistics.median(slides[k]), 3) if slides.get(k) else None, presaleFallSets=len(slides.get(k, [])))
             for k, v in by.items()}

    def judge(s, k, p, ph):
        msrp = msrp_of(k)
        typ = s["type"] if s["type"] != "unknown" else "all"
        tx, tn, thow = track_for(track, k, typ)
        px = round(p["price"] / msrp, 2) if p["price"] else None
        days_out = (p["date"] - today).days if p["date"] > today else None
        if ph == "upcoming":
            raw, how = expected_multiple(px, tx, (track.get(k) or {}).get("presaleFall"))
            exp = raw * factor if raw is not None else None
        else:
            raw = exp = min(px, tx) if (px and tx) else px
            how = "lower of today's price and track record" if (px and tx) else "today's price"
        peak = presale_peak(snaps, p["pid"], p["date"]) if p.get("pid") else None
        return {"key": f"{s['gid']}:{k}", "pid": p.get("pid"), "name": p["name"], "kind": k, "label": label_of(k), "msrp": msrp,
                "price": p["price"], "priceBasis": p.get("basis"), "priceX": px, "trackX": tx, "trackSets": tn, "trackHow": thow,
                "rawX": round(raw, 3) if raw is not None else None, "expectedX": round(exp, 2) if exp is not None else None,
                "expectedHow": how, "worth": round(msrp * exp, 2) if exp is not None else None,
                "gainAtMsrp": round(msrp * (exp - 1), 2) if exp is not None else None,
                "verdict": verdict_for(exp, msrp, (calls.get(f"{s['gid']}:{k}") or {}).get("verdict")), "date": p["date"].isoformat(),
                "daysOut": days_out, "presalePeak": peak,
                "sincePeak": round(p["price"] / peak - 1, 3) if (peak and p["price"]) else None,
                "url": f"https://www.tcgplayer.com/product/{p['pid']}" if p.get("pid") else None}

    upcoming, recent = [], []
    for s in sets:
        rows = {"upcoming": [], "recent": []}
        for (k, ph), p in s["best"].items():
            if ph in rows:
                rows[ph].append(judge(s, k, p, ph))
        if s["pub"] > today and s["type"] in ("main", "special"):
            for k in (STD_MAIN if s["type"] == "main" else STD_SPECIAL):      # not listed on TCGplayer yet: judged on the track record
                if k not in s["kinds"] and msrp_of(k):
                    ghost = {"pid": None, "name": f"{s['core']} {label_of(k)} (not on TCGplayer yet)", "price": None, "basis": None,
                             "date": s["pub"], "presale": True}
                    rows["upcoming"].append(judge(s, k, ghost, "upcoming"))
        for ph, bucket in (("upcoming", upcoming), ("recent", recent)):
            r = sorted(rows[ph], key=lambda x: (-(x["gainAtMsrp"] or -1e9), x["label"]))
            if not r:
                continue
            date = min(x["date"] for x in r)
            bucket.append({"set": s["core"], "group": s["name"], "groupId": s["gid"], "type": s["type"], "date": date,
                           "daysOut": (parse_day(date) - today).days, "reprintNews": reprint_headline(s["core"], news, today),
                           "products": r})
    upcoming.sort(key=lambda r: r["date"])
    recent.sort(key=lambda r: r["date"], reverse=True)
    no_msrp = []                                  # presale products we cannot score: no standard MSRP on file
    for s in sets:
        for p in s["rows"]:
            d = parse_day(p.get("rel")) or s["pub"]
            if (p.get("presale") or d > today) and not (p["kind"] and msrp_of(p["kind"])) and not NOT_ONE_UNIT.search(p["name"]) \
                    and (p["market"] or p["low"] or 0) >= 20:
                no_msrp.append({"set": s["core"], "name": p["name"], "price": p["market"] or p["low"], "date": d.isoformat(),
                                "url": f"https://www.tcgplayer.com/product/{p['pid']}"})

    # the call log: first call per set and product, verdict changes, and the real price 8 weeks after release
    t_iso = today.isoformat()
    for s in upcoming:
        for p in s["products"]:
            if p["verdict"] == "NO PRICE YET":
                continue
            c = calls.get(p["key"])
            if c is None:
                calls[p["key"]] = {"set": s["set"], "kind": p["kind"], "pid": p["pid"], "msrp": p["msrp"], "release": p["date"],
                                   "called": t_iso, "daysOut": p["daysOut"], "firstVerdict": p["verdict"], "verdict": p["verdict"],
                                   "verdictDate": t_iso, "rawX": p["rawX"], "expectedX": p["expectedX"], "presaleX": p["priceX"]}
            else:
                if c.get("verdict") != p["verdict"]:
                    c.update(prevVerdict=c.get("verdict"), verdict=p["verdict"], verdictDate=t_iso)
                c.update(pid=p["pid"] or c.get("pid"), release=p["date"], rawX=p["rawX"], expectedX=p["expectedX"], presaleX=p["priceX"])
    now_x = {}
    for s in sets:
        for (k, ph), p in s["best"].items():
            if p["market"] and ph != "upcoming":
                now_x[f"{s['gid']}:{k}"] = round(p["market"] / msrp_of(k), 2)
    for key, c in calls.items():
        rel = parse_day(c.get("release"))
        if not c.get("outcome") and rel and (today - rel).days >= SETTLE_DAYS and key in now_x:
            c["outcome"] = {"date": t_iso, "weeks": round((today - rel).days / 7), "x": now_x[key]}
    done = [c for c in calls.values() if c.get("outcome")]
    lined = [c for c in done if c.get("firstVerdict") == "LINE UP"]
    leads = news_leads(news, sets, today, shown["leads"])
    old = (today - datetime.timedelta(days=45)).isoformat()
    shown["leads"] = {k: v for k, v in shown["leads"].items() if v >= old}
    rep = {"generated": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"), "date": t_iso,
           "source": "tcgcsv.com (TCGplayer market prices); MSRPs from data/msrp_kinds.json; headlines from restock_news.json",
           "method": "Worth at MSRP = the lower of the presale price and what the same product from earlier sets of the same type sells "
                     "for now. LINE UP = 1.5x MSRP or more and $15+ a unit. ONLY IF EASY = 1.2x. English sets only.",
           "msrpChecked": load("data/msrp_kinds.json", {}).get("checked"),
           "calibration": {"factor": factor, "callsScored": resolved, "lineUpCallsScored": len(lined),
                           "lineUpCallsThatHeld": sum(1 for c in lined if c["outcome"]["x"] >= EASY_X),
                           "note": "Each call is scored against the real price 8 weeks after release; from 4 scored calls on, new estimates are scaled by the factor."},
           "upcoming": upcoming, "recent": recent, "leads": leads, "track": track,
           "presaleNoMsrp": sorted(no_msrp, key=lambda x: (x["date"], -x["price"]))[:40]}
    rep["email"] = email_items(rep, calls, today)
    return rep, calls, shown


# ---------------------------------------------------------------- retail leads from headlines
QUEUE = re.compile(r"\binvit(e|ation)|\blotter(y|ies)|\braffle|\bdrawing\b|\bwait ?list|\bqueue\b|\bearly access|\breserv(e|ation)", re.I)
RETAILERS = re.compile(r"\b(best buy|target|walmart|amazon|costco|sam'?s club|gamestop|pokemon center)\b")
MSRP_WORDS = re.compile(r"\bmsrps?\b|\bretail price\b")
NOT_A_PRICE_BEFORE = re.compile(r"sav(e|es|ing)|\boff\b|discount|cheaper|\bby\s*$|\bover\s*$|\bdown\s*$", re.I)


def headline_kind(t):
    if re.search(r"pokemon center.{0,40}(elite trainer box|\betbs?\b)", t):
        return "pc_etb"
    if re.search(r"elite trainer box|\betbs?\b", t):
        return "etb"
    if "booster bundle" in t:
        return "bundle"
    if re.search(r"booster (display )?box|booster display|\b36 packs", t):
        return "box"
    if re.search(r"\b3 pack blister", t):
        return "blister3"
    if re.search(r"build (&|and) battle", t):
        return "bnb"
    return None


def headline_price(title):
    """The retail price a headline quotes, ignoring 'save $8' and '$10 off'."""
    for m in re.finditer(r"\$\s?(\d{1,4}(?:,\d{3})*(?:\.\d{1,2})?)", title):
        before, after = title[max(0, m.start() - 16):m.start()], title[m.end():m.end() + 9].strip().lower()
        if NOT_A_PRICE_BEFORE.search(before) or after.startswith(("off", "cheaper", "less", "more", "discount", "saving", "below", "under", "lower", "drop")):
            continue
        return float(m.group(1).replace(",", ""))
    return None


def product_tail(name, core):
    """'30th Celebration Ultra-Premium Collection [Night]' -> 'ultra premium collection'."""
    t = norm(re.sub(r"\[[^\]]*\]?|\([^)]*\)?", " ", name))
    c = norm(core)
    t = t.replace("mega evolution: ", "").replace(c + " ", "", 1) if c in t else t
    return re.sub(r"[^a-z0-9& ]", "", t).strip()


def news_leads(news, sets, today, shown=None, days=7):
    """Headlines that name a product at a retail price well under market, a queue or invite, or a retailer at MSRP.
    'shown' remembers the email day each lead first went out, so a lead is fresh for one email only."""
    shown = {} if shown is None else shown
    cut = (today - datetime.timedelta(days=days)).isoformat()
    recent_cut, t_iso = (today - datetime.timedelta(days=LEAD_MAX_AGE)).isoformat(), today.isoformat()

    def is_fresh(key, seen_day):
        if seen_day < recent_cut:
            return False
        return shown.setdefault(key, t_iso) == t_iso

    names = [(norm(s["core"]), s) for s in sets if len(norm(s["core"])) >= 5]
    out, seen = [], set()
    for n in sorted(news, key=lambda n: n.get("published") or n.get("firstSeen") or "", reverse=True):
        pub = (n.get("published") or n.get("firstSeen") or "")[:10]
        seen_day = max(pub, (n.get("firstSeen") or "")[:10])       # a story our feeds only just picked up still counts as news
        if seen_day < cut:
            continue
        title = n.get("title") or ""
        head, _, src = title.rpartition(" - ")
        head = head or title
        t = norm(head)
        hits = [s for c, s in names if re.search(r"\b" + re.escape(c) + r"\b", t)]
        if len(hits) > 1:
            hits = [s for s in hits if norm(s["core"]) not in ERA_NAMES]
        if len(hits) != 1:
            # no single set named: still worth a line when a retailer is selling at MSRP or running a queue
            if not hits and "pokemon" in t and RETAILERS.search(t) and (MSRP_WORDS.search(t) or QUEUE.search(head)) and ("retail", t[:60]) not in seen:
                seen.add(("retail", t[:60]))
                out.append({"type": "retail", "set": None, "product": None, "kind": None, "price": None, "market": None, "msrp": None,
                            "underMarket": None, "published": pub, "fresh": is_fresh("retail|" + t[:60], seen_day), "source": src.strip() or None,
                            "headline": head.strip(), "link": n.get("link"), "tcgUrl": None})
            continue
        s = hits[0]
        k = headline_kind(t)
        p = next((s["best"][(k, ph)] for ph in ("recent", "track", None, "upcoming") if (k, ph) in s["best"]), None) if k else None
        if p:
            label, msrp, market = label_of(k), msrp_of(k), p["price"]
        else:
            tails = {}
            for r in s["rows"]:
                if r["kind"] in STD_MAIN or NOT_ONE_UNIT.search(r["name"]):
                    continue
                tail = product_tail(r["name"], s["core"])
                if len(tail) >= 6 and re.search(r"\b" + re.escape(tail) + r"s?\b", t) and (r["market"] or r["low"]):
                    tails.setdefault(tail, []).append(r)
            if not tails:
                continue
            tail = max(tails, key=len)
            p = min(tails[tail], key=lambda r: r["market"] or r["low"])
            k = p["kind"]
            label, msrp, market = (label_of(k) if k else tail.title()), (msrp_of(k) if k else None), p["market"] or p["low"]
        if not market:
            continue
        price = headline_price(head)
        if price is not None and not (0.25 * market <= price <= market):
            price = None                                     # not a price for this product
        under = round(1 - price / market, 3) if price else None
        queue = bool(QUEUE.search(head))
        if queue and (msrp is None or market >= EASY_X * msrp):
            typ = "queue"
        elif under is not None and under >= LEAD_UNDER:
            typ = "price"
        else:
            continue
        key = (s["gid"], label, typ, price)
        if key in seen:
            continue
        seen.add(key)
        out.append({"type": typ, "set": s["core"], "product": f"{s['core']} {label}", "kind": k, "price": price, "market": market,
                    "msrp": msrp, "underMarket": under, "published": pub, "fresh": is_fresh(f"{typ}|{s['gid']}|{label}|{price}", seen_day),
                    "source": src.strip() or None,
                    "headline": head.strip(), "link": n.get("link"),
                    "tcgUrl": f"https://www.tcgplayer.com/product/{p['pid']}" if p.get("pid") else None})
    return out


# ---------------------------------------------------------------- what the daily email prints
def day_text(d):
    d = parse_day(d)
    return f"{d.strftime('%a %b')} {d.day}"


def set_line(s, calls, tag=""):
    good = [p for p in s["products"] if p["verdict"] == "LINE UP"]
    easy = [p["label"] for p in s["products"] if p["verdict"] == "ONLY IF EASY"]
    skip = [p["label"] for p in s["products"] if p["verdict"] == "SKIP"]
    when = f"out {day_text(s['date'])} ({s['daysOut']} day{'' if s['daysOut'] == 1 else 's'})" if s["daysOut"] > 0 else "later wave on presale now"
    out = f"{tag}{s['set']}, {when}. "
    if good:
        out += "Line up at MSRP: " + "; ".join(
            f"{p['label']} {money(p['msrp'])} ({'should settle near' if p['trackX'] else 'no earlier set to compare, rough guess'} {usd(p['worth'])}, +{usd(p['gainAtMsrp'])} each)"
            for p in good) + ". "
    else:
        out += "Nothing is worth lining up for. "
    if easy:
        out += "Only if easy: " + ", ".join(easy) + ". "
    if skip:
        out += "No edge at MSRP: " + ", ".join(skip) + ". "
    hot = [p for p in s["products"] if p["priceX"] and p["trackX"] and p["priceX"] >= 1.3 * p["trackX"]]
    if hot:
        p = max(hot, key=lambda p: p["priceX"] / p["trackX"])
        out += f"Do not pay presale prices: the {p['label']} is {usd(p['price'])} now; {p['trackHow']} (about {usd(p['msrp'] * p['trackX'])})."
    if s.get("reprintNews"):
        out += f" Caution, reprint talk: {s['reprintNews'][:100]}."
    return out.strip()


def email_items(rep, calls, today):
    """[{line, label?, url?}] for the daily email: new or changed calls, countdown days, fresh retail leads, Monday roundup."""
    fresh = {today.isoformat()}
    monday, out = today.weekday() == 0, []
    for s in rep["upcoming"]:
        if not any(p["verdict"] != "NO PRICE YET" for p in s["products"]):
            continue
        good = [p for p in s["products"] if p["verdict"] == "LINE UP"]
        changed = [p for p in s["products"] if (calls.get(p["key"]) or {}).get("verdictDate") in fresh
                   and (p["verdict"] == "LINE UP" or (calls.get(p["key"]) or {}).get("prevVerdict") == "LINE UP")]
        if not (changed or monday or (good and s["daysOut"] in COUNTDOWN)):
            continue
        tag = ("UPDATED CALL: " if any((calls.get(p["key"]) or {}).get("prevVerdict") for p in changed) else "NEW CALL: ") if changed else ""
        item = {"line": set_line(s, calls, tag)}
        link = next((p for p in good if p.get("url")), None)
        if link:
            item.update(label="TCGplayer (today's price, not where to buy):", url=link["url"])
        out.append(item)
    for s in rep["recent"]:
        good = [p for p in s["products"] if p["verdict"] == "LINE UP"]
        out_today = [p for p in good if p["date"] == today.isoformat()]      # per product: a later wave has its own release day
        if out_today:
            rows, lead = out_today, f"OUT TODAY: {s['set']}. Buy at MSRP only: "
        elif good and monday:
            rows, lead = good, f"{s['set']} (out {day_text(min(p['date'] for p in good))}): still worth MSRP on a restock: "
        else:
            continue
        out.append({"line": lead + "; ".join(f"{p['label']} {money(p['msrp'])} (sells at {usd(p['price'])})" for p in rows)
                            + ". Never pay the secondary price in the first 6 weeks."})
    for L in rep["leads"]:
        if not L["fresh"]:
            continue
        src = f"{L['source']}, " if L.get("source") else ""
        if L["type"] == "retail":
            line = f"AT RETAIL in the news ({src}{day_text(L['published'])}): {L['headline']}."
        elif L["type"] == "queue":
            price = f" at {money(L['price'])}" if L["price"] else (f", MSRP {money(L['msrp'])}" if L.get("msrp") else "")
            line = f"QUEUE OR INVITE in the news ({src}{day_text(L['published'])}): {L['product']}{price}, TCGplayer market {usd(L['market'])}. Enter if it is still open."
        else:
            line = (f"RETAIL PRICE in the news ({src}{day_text(L['published'])}): {L['product']} at {money(L['price'])}, "
                    f"{round(L['underMarket'] * 100)}% under the TCGplayer market of {money(L['market'])}. Stock goes fast: check it is still there.")
        out.append({"line": line, "label": "Article:", "url": L.get("link")})
    return out


def markdown(rep, today):
    L = [f"# Drop scores {today}", "", rep["method"], ""]
    for title, key in (("Upcoming", "upcoming"), ("Out in the last 8 weeks", "recent")):
        L += [f"## {title}", "", "| Set | Date | Product | MSRP | Price now | x MSRP | Track | Worth at MSRP | Gain | Verdict |", "|---|---|---|---|---|---|---|---|---|---|"]
        for s in rep[key]:
            for p in s["products"]:
                name = f"[{p['label']}]({p['url']})" if p["url"] else f"{p['label']} (not listed yet)"
                trk = f"{p['trackX']}x ({p['trackSets']} sets)" if p["trackX"] else "no earlier set"
                L.append(f"| {s['set']} | {p['date']} | {name} | {money(p['msrp'])} | {money(p['price'])} | {p['priceX'] or '-'} | "
                         f"{trk} | {money(p['worth'])} | {money(p['gainAtMsrp'])} | {p['verdict']} |")
        L.append("")
    L += ["## Track record by product (sets out 8 to 60 weeks)", "", "| Product | MSRP | Main sets: median x MSRP (range) | Special sets | Fall from presale high |", "|---|---|---|---|---|"]
    for k, t in rep["track"].items():
        def cell(x):
            return f"{x['medianX']}x ({x['lowX']} to {x['highX']}, {x['sets']} sets)" if x else "-"
        fall = f"{t['presaleFall'] * 100:.0f}% ({t['presaleFallSets']} sets)" if t.get("presaleFall") is not None else "not enough history yet"
        L.append(f"| {t['label']} | {money(t['msrp'])} | {cell(t.get('main'))} | {cell(t.get('special'))} | {fall} |")
    c = rep["calibration"]
    L += ["", "## How the calls have done", "",
          f"{c['callsScored']} calls scored so far; {c['lineUpCallsThatHeld']} of {c['lineUpCallsScored']} LINE UP calls still sold at 1.2x MSRP or more 8 weeks after release. Scaling factor on new estimates: {c['factor']}.", ""]
    if rep["leads"]:
        L += ["## Retail leads from headlines (last 7 days)", ""]
        for x in rep["leads"]:
            what = f"{x['product']} {money(x['price']) if x['price'] else ''} vs market {money(x['market'])}: " if x["product"] else ""
            L.append(f"- {x['published']} {x['type']}: {what}[{x['headline'][:110]}]({x['link']})")
        L.append("")
    if rep.get("presaleNoMsrp"):
        L += ["## On presale with no MSRP on file (not scored)", ""]
        L += [f"- {x['date']} {x['set']}: [{x['name']}]({x['url']}) {money(x['price'])}" for x in rep["presaleNoMsrp"]]
        L.append("")
    return "\n".join(L) + "\n"


def main():
    today = email_day()
    d = get(f"{BASE}/{CAT}/groups")
    groups = pick_groups((d or {}).get("results", []), today)
    if not groups:
        print("::warning::drop score: no groups from tcgcsv; keeping the previous files")
        return
    print(f"{len(groups)} English groups in the window", file=sys.stderr)
    fetched = {}
    with ThreadPoolExecutor(max_workers=4) as ex:
        for g, rows in ex.map(fetch_group, groups):
            if rows:
                fetched[g["groupId"]] = rows
    if not fetched:
        print("::warning::drop score: no products fetched; keeping the previous files")
        return
    rep, calls, shown = build(groups, fetched, snapshots(), load("restock_news.json", {}).get("items", []), load("data/drop_calls.json", {}),
                              today, load("data/drop_shown.json", {}))
    json.dump(rep, open(os.path.join(ROOT, "drop_scores.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    json.dump(calls, open(os.path.join(ROOT, "data/drop_calls.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False, sort_keys=True)
    json.dump(shown, open(os.path.join(ROOT, "data/drop_shown.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False, sort_keys=True)
    open(os.path.join(ROOT, "drop_scores.md"), "w", encoding="utf-8").write(markdown(rep, today))
    for g in groups:
        rows = fetched.get(g["groupId"]) or []
        print(f"  {g['groupId']} {g['name']} {(g.get('publishedOn') or '')[:10]}: {len(rows)} sealed, "
              f"{sorted({r['kind'] for r in rows if r['kind']})} presale {sum(1 for r in rows if r['presale'])}", file=sys.stderr)
    print(f"{len(rep['upcoming'])} upcoming sets, {len(rep['recent'])} just out, {len(rep['leads'])} retail leads, {len(calls)} calls logged")
    for s in rep["upcoming"]:
        print(" ", set_line(s, calls))
    for s in rep["recent"]:
        print(f"  just out: {s['set']} ({s['date']}): " + ", ".join(f"{p['label']} {p['verdict']} ({money(p['price'])}, {p['priceX']}x)" for p in s["products"]))
    for x in rep["presaleNoMsrp"]:
        print(f"  no MSRP on file: {x['date']} {x['name']} {money(x['price'])}")
    print("email today:", len(rep["email"]), "line(s)")
    for e in rep["email"]:
        print("  -", e["line"])


if __name__ == "__main__":
    main()
