#!/usr/bin/env python3
"""Self-test for drop_score.py (no network). Run: python scripts/test_drop_score.py

Uses tests/fixtures/drop_catalog.json: the real TCGplayer product names and market prices of the English sets from
Mega Evolution to Flowing Fists as saved on 2026-11-30, and real headlines from the restock news feed."""
import datetime, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drop_score as D  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAT = json.load(open(os.path.join(ROOT, "tests/fixtures/drop_catalog.json"), encoding="utf-8"))
TODAY = datetime.date(2026, 12, 2)
FAILS = []
# the MSRPs the expected numbers below were worked out with, so a later MSRP update does not break these tests
D.MSRP = {"pc_etb": {"label": "Pokemon Center ETB", "msrp": 59.99}, "etb": {"label": "Elite Trainer Box", "msrp": 49.99},
          "box": {"label": "Booster Box", "msrp": 161.64}, "bundle": {"label": "Booster Bundle", "msrp": 26.94},
          "bnb": {"label": "Build & Battle Box", "msrp": 21.99}, "blister3": {"label": "3-pack blister", "msrp": 13.99}}
D.CUSTOM = D.custom_kinds([{"match": "30th Celebration Ultra-Premium Collection", "label": "Ultra-Premium Collection", "msrp": 179.99},
                           {"match": "30th Celebration ex Tin", "label": "ex Tin", "msrp": 22.0}])


def check(name, got, want):
    ok = got == want
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  got {got!r}, want {want!r}"))
    if not ok:
        FAILS.append(name)


def world(extra_rows=None):
    groups = [{"groupId": s["groupId"], "name": s["name"], "publishedOn": s["released"] + "T00:00:00"} for s in CAT["sets"]]
    fetched = {s["groupId"]: [{"pid": p[0], "name": p[1], "kind": D.kind_of(p[1]), "market": p[2], "low": None, "rel": None, "presale": False}
                              for p in s["products"]] for s in CAT["sets"]}
    for gid, row in (extra_rows or []):
        fetched[gid].append(row)
    return groups, fetched


def build2(*a, **k):
    """The report and the call log (the third value, which leads were already emailed, is tested on its own)."""
    r = D.build(*a, **k)
    return r[0], r[1]


def item(title, published, link="https://example.com/a"):
    return {"id": title[:12], "feed": "test", "title": title, "link": link, "published": published, "firstSeen": published}


# 1. product names -> kinds (real TCGplayer names)
for name, want in [
    ("Flowing Fists Elite Trainer Box", "etb"),
    ("Delta Reign Pokemon Center Elite Trainer Box (Exclusive)", "pc_etb"),
    ("Perfect Order Pokemon Center Elite Trainer Box", "pc_etb"),
    ("Mega Evolution Elite Trainer Box [Mega Lucario]", "etb"),
    ("Mega Evolution Booster Box", "box"),
    ("Mega Evolution Enhanced Booster Box", None),
    ("Mega Evolution Booster Box Case", None),
    ("Chaos Rising 3-Pack Blister [Charmeleon]", "blister3"),
    ("Delta Reign 3 Pack Blister [Seel]", "blister3"),
    ("Pitch Black 3-Pack Blister Case", None),
    ("Pitch Black Build & Battle Box", "bnb"),
    ("Chaos Rising Build & Battle Display", None),
    ("Phantasmal Flames Build & Battle Box Display", None),
    ("Ascended Heroes Booster Bundle", "bundle"),
    ("Ascended Heroes Booster Bundle Display", None),
    ("Costco Pokemon 30th Celebration 2-Pack Trainer Box and Booster Bundle", None),
    ("Delta Reign Booster Pack Art Bundle [Set of 4]", None),
    ("Delta Reign Booster Pack", None),
    ("30th Celebration Ultra-Premium Collection [Night]", "x:30th celebration ultra premium collection"),
    ("30th Celebration Ultra-Premium Collection Case", None),
    ("30th Celebration ex Tin [Sylveon ex] (International Version)", "x:30th celebration ex tin"),
    ("30th Celebration ex Tin [Set of 2] (Retail Version)", None),
    ("30th Celebration Mini Tin [Umbreon]", None),
    ("Flowing Fists Single Pack Blister [Tynamo]", None),
]:
    check(f"kind: {name}", D.kind_of(name), want)

# 1b. a tcgcsv-shaped payload: singles are dropped, prices joined, presale dates read
PRODS = [
    {"productId": 1, "name": "Flowing Fists Elite Trainer Box", "presaleInfo": {"isPresale": True, "releasedOn": "2027-02-06T00:00:00", "note": None}, "extendedData": []},
    {"productId": 2, "name": "Mega Lucario Z ex - 101/110", "presaleInfo": {"isPresale": True, "releasedOn": "2027-02-06T00:00:00", "note": None},
     "extendedData": [{"name": "Number", "displayName": "Number", "value": "101/110"}, {"name": "Rarity", "displayName": "Rarity", "value": "Double Rare"}]},
    {"productId": 3, "name": "Flowing Fists Booster Box Case", "presaleInfo": {"isPresale": False, "releasedOn": None, "note": None}, "extendedData": []},
    {"productId": 4, "name": "Flowing Fists Booster Bundle", "extendedData": []},
]
PRICES = [{"productId": 1, "lowPrice": 120.0, "marketPrice": 132.7, "subTypeName": "Normal"}, {"productId": 2, "lowPrice": 30.0, "marketPrice": 41.0, "subTypeName": "Holofoil"},
          {"productId": 3, "lowPrice": 1500.0, "marketPrice": None, "subTypeName": "Normal"}, {"productId": 4, "lowPrice": 60.0, "marketPrice": None, "subTypeName": "Normal"}]
rows = {r["pid"]: r for r in D.product_rows(PRODS, PRICES)}
check("payload: the single card and the case are dropped", sorted(rows), [1, 4])
check("payload: ETB row", (rows[1]["kind"], rows[1]["market"], rows[1]["rel"], rows[1]["presale"]), ("etb", 132.7, "2027-02-06", True))
check("payload: no presale block, no market price", (rows[4]["kind"], rows[4]["market"], rows[4]["low"], rows[4]["rel"], rows[4]["presale"]), ("bundle", None, 60.0, None, False))

# 2. the report on the saved catalogue
groups, fetched = world()
rep, calls = build2(groups, fetched, [], [], {}, TODAY)
up = {s["set"]: s for s in rep["upcoming"]}
rec = {s["set"]: s for s in rep["recent"]}
check("upcoming sets", sorted(up), ["Flowing Fists"])
check("just-out sets", sorted(rec), ["Delta Reign"])
ff = {p["kind"]: p for p in up["Flowing Fists"]["products"]}
check("Flowing Fists is a main set", up["Flowing Fists"]["type"], "main")
check("ETB track = median of the 4 settled main sets", (ff["etb"]["trackX"], ff["etb"]["trackSets"]), (1.43, 4))
check("ETB worth = lower of presale 2.65x and track 1.43x", ff["etb"]["expectedX"], 1.43)
check("ETB verdict", ff["etb"]["verdict"], "ONLY IF EASY")
check("booster box verdict", ff["box"]["verdict"], "SKIP")
check("Pokemon Center ETB is judged before TCGplayer lists it", (ff["pc_etb"]["pid"], ff["pc_etb"]["verdict"]), (None, "LINE UP"))
check("Pokemon Center ETB worth = track 1.88x less 10%", ff["pc_etb"]["expectedX"], 1.69)
check("Mega Evolution (62 weeks out) is outside the track window", "Mega Evolution" in [r["set"] for r in rep["track"]["etb"]["main"]["detail"]], False)
check("special sets are tracked apart", [r["set"] for r in rep["track"]["etb"]["special"]["detail"]], ["30th Celebration", "Ascended Heroes"])
dr = {p["kind"]: p for p in rec["Delta Reign"]["products"]}
check("Delta Reign PC ETB: buy at MSRP on a restock", dr["pc_etb"]["verdict"], "LINE UP")
check("first run logs one call per upcoming product", len(calls), 6)
check("new call is in today's email", [e["line"][:24] for e in rep["email"]], ["NEW CALL: Flowing Fists,"])
check("email line has no URL in it", "http" in rep["email"][0]["line"], False)

# 3. the next day: no repeat; a Monday: the roundup; a countdown day; release day
rep2, calls2 = build2(groups, fetched, [], [], calls, TODAY + datetime.timedelta(days=1))
check("a new call is emailed once: no repeat the next day", rep2["email"], [])
PT = __import__("zoneinfo").ZoneInfo("America/Los_Angeles")
check("report day = the next 10:22am PT email", [D.email_day(datetime.datetime(2026, 12, 3, h, m, tzinfo=PT)).isoformat() for h, m in ((8, 25), (10, 21), (10, 22), (17, 0))],
      ["2026-12-03", "2026-12-03", "2026-12-04", "2026-12-04"])
rep3, _ = build2(groups, fetched, [], [], calls, datetime.date(2026, 12, 7))
check("Monday roundup lists the upcoming set and the just-out set", [e["line"].split(",")[0].split(" (")[0] for e in rep3["email"]], ["Flowing Fists", "Delta Reign"])
rep4, _ = build2(groups, fetched, [], [], calls, datetime.date(2027, 1, 30))
check("countdown line 7 days before release", len(rep4["email"]), 1)
g5, f5 = world([(24955, {"pid": 999002, "name": "Flowing Fists Pokemon Center Elite Trainer Box (Exclusive)", "kind": "pc_etb", "market": 250.0, "low": None, "rel": None, "presale": False})])
rep5, _ = build2(g5, f5, [], [], calls, datetime.date(2027, 2, 6))
check("release-day line", rep5["email"][0]["line"][:25] if rep5["email"] else None, "OUT TODAY: Flowing Fists.")

# 4. verdicts do not flip-flop on a small move
check("new call needs 1.5x", D.verdict_for(1.45, 59.99), "ONLY IF EASY")
check("a standing LINE UP holds at 1.45x", D.verdict_for(1.45, 59.99, "LINE UP"), "LINE UP")
check("a standing LINE UP drops at 1.35x", D.verdict_for(1.35, 59.99, "LINE UP"), "ONLY IF EASY")
check("small-dollar product never lines up", D.verdict_for(2.5, 5.49), "ONLY IF EASY")

# 5. scoring our own calls 8 weeks after release, then scaling new estimates
old = {f"{g}:etb": {"set": n, "kind": "etb", "msrp": 49.99, "release": r, "called": "2026-01-01", "firstVerdict": "LINE UP", "verdict": "LINE UP",
                    "verdictDate": "2026-01-01", "rawX": 2.0, "expectedX": 2.0}
       for g, n, r in [(24587, "Perfect Order", "2026-03-27"), (24655, "Chaos Rising", "2026-05-22"), (24688, "Pitch Black", "2026-07-17"), (24448, "Phantasmal Flames", "2025-11-14")]}
rep6, calls6 = build2(groups, fetched, [], [], old, TODAY)
check("old calls get the real price", calls6["24587:etb"]["outcome"]["x"], 1.24)
check("LINE UP calls that held at 1.2x", (rep6["calibration"]["lineUpCallsScored"], rep6["calibration"]["lineUpCallsThatHeld"]), (4, 4))
rep7, _ = build2(groups, fetched, [], [], calls6, TODAY)
check("estimates scale down once 4 calls came in low", rep7["calibration"]["factor"], 0.715)
check("scaled estimate", {p["kind"]: p for p in rep7["upcoming"][0]["products"]}["etb"]["expectedX"], 1.02)

# 6. a later wave still on presale, and old groups that carry today's date
g2, f2 = world([(24722, {"pid": 999001, "name": "30th Celebration Elite Trainer Box", "kind": "etb", "market": 90.0, "low": None, "rel": "2026-12-04", "presale": True})])
rep8, _ = build2(g2, f2, [], [], {}, TODAY)
check("presale product of a released set counts as upcoming", [s["set"] for s in rep8["upcoming"]], ["30th Celebration", "Flowing Fists"])
allg = [{"groupId": 2776, "name": "First Partner Pack", "publishedOn": "2026-12-01"}, {"groupId": 604, "name": "Base Set", "publishedOn": TODAY.isoformat()}] + \
       [{"groupId": 24000 + i, "name": f"New {i}", "publishedOn": "2026-06-01"} for i in range(90)] + [{"groupId": 23000, "name": "Too old", "publishedOn": "2024-06-01"}]
picked = D.pick_groups(allg, TODAY)
check("old groups carrying a fresh date are dropped by their id", (len(picked), min(g["groupId"] for g in picked)), (90, 24000))

# 6b. one-off products with their own MSRP; a set with a released version and a presale wave of the same product
g3, f3 = world([(24722, {"pid": 999003, "name": "30th Celebration ex Tin [Sylveon ex] (International Version)", "kind": D.kind_of("30th Celebration ex Tin [Sylveon ex] (International Version)"),
                         "market": 75.29, "low": None, "rel": "2026-12-04", "presale": True}),
                (24722, {"pid": 999004, "name": "30th Celebration Ultra-Premium Collection [Day]", "kind": D.kind_of("30th Celebration Ultra-Premium Collection [Day]"),
                         "market": 296.38, "low": None, "rel": "2026-11-06", "presale": False})])
for r in f3[24722]:
    r["kind"] = D.kind_of(r["name"])            # the saved catalogue rows, re-read with the one-off MSRPs on file
rep10, calls10 = build2(g3, f3, [], [], {}, TODAY)
c30 = {s["set"]: s for s in rep10["upcoming"]}["30th Celebration"]
tin = c30["products"][0]
check("presale wave is scored apart from the released retail version", (tin["name"][-23:], tin["price"], c30["daysOut"]), ("(International Version)", 75.29, 2))
check("one-off worth = MSRP plus half the presale premium", (tin["expectedX"], tin["verdict"], tin["trackX"]), (2.21, "LINE UP", None))
upc = [p for s in rep10["recent"] if s["set"] == "30th Celebration" for p in s["products"] if p["label"] == "Ultra-Premium Collection"][0]
check("just-out one-off is judged on today's price", (upc["price"], upc["expectedX"], upc["verdict"]), (296.38, 1.65, "LINE UP"))
on_day = datetime.date(2026, 12, 4)             # release day, with TCGplayer's presale flag still set
rep11, _ = build2(g3, f3, [], [], calls10, on_day)
check("a later wave gets its own release-day line", [e["line"] for e in rep11["email"]],
      ["OUT TODAY: 30th Celebration. Buy at MSRP only: ex Tin $22.00 (sells at $75). Never pay the secondary price in the first 6 weeks."])
g4, f4 = world([(24722, {"pid": 999005, "name": "30th Celebration ex Tin [Greninja ex] (International Version)", "kind": D.kind_of("30th Celebration ex Tin [Greninja ex]"),
                         "market": 58.0, "low": None, "rel": None, "presale": True})])
check("presale with no date of its own stays upcoming", [x["set"] for x in build2(g4, f4, [], [], {}, TODAY)[0]["upcoming"]], ["30th Celebration", "Flowing Fists"])
check("one-off line says it is a rough guess", "ex Tin $22.00 (no earlier set to compare, rough guess $49, +$27 each)" in rep10["email"][0]["line"], True)

# 7. headlines -> retail leads (real headlines; market prices from the saved catalogue)
NEWS = [
    item("Pokémon TCG: Delta Reign Booster Bundles Are Checking Out for Just $32 at Amazon - IGN", "2026-12-01"),
    item("Best Pokémon TCG deal: Delta Reign Booster Display Box now under $240 on Amazon - Mashable", "2026-12-01"),
    item("Best Pokémon TCG deal: Delta Reign Booster Bundle preorders drop to almost $20 below market price - Mashable", "2026-12-01"),
    item("The Pokémon TCG's Delta Reign Booster Bundle is down to a new record low on Amazon — save almost $10 - Mashable", "2026-12-01"),
    item("The Pokémon TCG Delta Reign Booster Display Box is way under market price at Walmart — save $30 vs. Amazon - Mashable", "2026-12-01"),
    item("Now Live! Walmart's Limited-Time Lottery Has Pokémon Ascended Heroes ETBs for Less Than $100 - SheKnows", "2026-12-02"),
    item("Pokémon TCG: 30th Celebration Elite Trainer Box Down to $59.99 at Amazon — if You Can Secure an Invite to Buy - IGN", "2026-11-28"),
    item("Best Pokémon TCG Black Friday Deal: Grab a 30th Celebration Ultra-Premium Collection for under $310 at Walmart - IGN", "2026-12-01"),
    item("Pokémon TCG 30th Celebration Mini Tins are now under $35 at Amazon — a new record low - Mashable", "2026-12-01"),
    item("Grab the Pokémon TCG Prismatic Evolutions ETB for under $140 in Amazon's Black Friday deal - Mashable", "2026-12-01"),
    item("Pokémon TCG Mega Evolution Flowing Fists: Release date, Z Mega Evolution cards, early access - Mashable", "2026-12-01"),
    item("Pokémon TCG Mega Evolution preorder guide - Mashable", "2026-12-01"),
    item("Best Buy is selling two Pokémon TCG boxes at their true MSRPs: How it works - Mashable", "2026-12-03"),
    item("Amazon Has Restocked Loads of Pokémon Cards for Black Friday - IGN", "2026-12-03"),
    item('Pokemon Center Sending Out Invitations to Purchase "30th Celebration" Ultra-Premium Collections! - PokeBeach', "2026-12-03"),
]
rep9, _ = build2(groups, fetched, [], NEWS, calls, TODAY + datetime.timedelta(days=2))
leads = {(L["product"], L["type"]): L for L in rep9["leads"]}
check("leads found", sorted(k for k in leads if k[0]), [("30th Celebration Elite Trainer Box", "queue"), ("30th Celebration Ultra-Premium Collection", "queue"),
                                                        ("Ascended Heroes Elite Trainer Box", "queue"), ("Delta Reign Booster Bundle", "price")])
check("a retailer selling at MSRP with no set named still makes a line", [L["headline"][:40] for L in rep9["leads"] if L["type"] == "retail"], ["Best Buy is selling two Pokémon TCG boxe"])
check("bundle at $32 against a $42.20 market", (leads[("Delta Reign Booster Bundle", "price")]["price"], leads[("Delta Reign Booster Bundle", "price")]["underMarket"]), (32.0, 0.242))
check("'save $30' and '$20 below market' are not prices", [D.headline_price(n["title"]) for n in NEWS[2:5]], [None, None, None])
check("only fresh leads reach the email", sorted(e["line"][:15] for e in rep9["email"]), ["AT RETAIL in th", "QUEUE OR INVITE", "QUEUE OR INVITE", "RETAIL PRICE in"])
r9, _, shown9 = D.build(groups, fetched, [], NEWS, calls, TODAY + datetime.timedelta(days=2))
r9b, _, shown9b = D.build(groups, fetched, [], NEWS, calls, TODAY + datetime.timedelta(days=2), shown9)
r9c, _, _ = D.build(groups, fetched, [], NEWS, calls, TODAY + datetime.timedelta(days=3), shown9b)
check("a second run for the same email keeps its leads", len([e for e in r9b["email"] if "in the news" in e["line"]]), 4)
check("a lead is emailed once: none repeat the next day", [e for e in r9c["email"] if "in the news" in e["line"]], [])
upc_line = [e for e in rep9["email"] if "Ultra-Premium" in e["line"]][0]
check("invite line gives MSRP and market", "30th Celebration Ultra-Premium Collection, MSRP $179.99, TCGplayer market $296. Enter if it is still open." in upc_line["line"], True)
check("lead carries the article link apart from the text", (upc_line["label"], upc_line["url"]), ("Article:", "https://example.com/a"))
check("era name alone does not pick a set", D.news_leads([NEWS[11]], [], TODAY), [])

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
