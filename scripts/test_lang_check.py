#!/usr/bin/env python3
"""Self-test for lang_check.py (no network). Run: python scripts/test_lang_check.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from lang_check import listing_ok, langs, why_not, aspect_language

JP_BOX = "Terastal Fest ex Booster Box Pokemon Japan · SV8a: Terastal Fest ex"
CASES = [
    # (want text, listing title, need_marker, expected)
    (JP_BOX, "Pokemon Terastal Festival ex SV8a Booster Box Japanese Sealed", False, True),
    (JP_BOX, "Pokemon Terastal Festival ex Booster Box Simplified Chinese Sealed", False, False),   # the Dec 1 miss
    (JP_BOX, "Pokemon S-Chinese Terastal Festival Booster Box CSV8C", False, False),
    (JP_BOX, "宝可梦 太晶庆典ex 补充包 Booster Box", False, False),
    (JP_BOX, "Pokemon Terastal Festival ex Booster Box Korean sv8a", False, False),
    (JP_BOX, "Pokemon Terastal Festival ex SV8a Booster Box Sealed", False, True),    # no language named: left to the item's Language field
    (JP_BOX, "Pokemon Terastal Festival ex SV8a Booster Box Sealed", True, False),    # flash and card scans need the language named
    (JP_BOX, "ポケモンカード テラスタルフェスex BOX シュリンク付き", True, True),
    ("Journey Together Booster Box SV09: Journey Together", "Pokemon Journey Together Booster Box Factory Sealed", False, True),
    ("Journey Together Booster Box SV09: Journey Together", "Pokemon Journey Together Booster Box Japanese", False, False),
    ("Journey Together Booster Box SV09: Journey Together", "Pokemon Journey Together Booster Box Thai Edition", False, False),
    ("[JP] Dark Gyarados 004/020 (Silver Deck Kit) · Unlimited", "Dark Gyarados 004/020 Silver Deck Japanese Pokemon", True, True),
    ("[JP] Dark Gyarados 004/020 (Silver Deck Kit) · Unlimited", "Dark Gyarados 004/020 Chinese Pokemon", True, False),
    ("[JP] Dark Gyarados 004/020 (Silver Deck Kit) · Unlimited", "Dark Gyarados 004/020 Pokemon holo", True, False),
    ("Gyarados 6/102 Base Set", "Gyarados 6/102 Base Set Holo Rare WOTC", True, True),
    ("Gyarados 6/102 Base Set", "Gyarados Base Set Holo Japanese No.130", True, False),
    ("Magikarp Special Set (Korean) Korean", "포켓몬 카드 잉어킹 스페셜 세트", False, True),
    ("30th Celebration Traditional Chinese booster box", "Pokemon 30th Celebration Booster Box Traditional Chinese Sealed", False, True),
    ("30th Celebration Traditional Chinese booster box", "Pokemon 30th Celebration Booster Box Japanese Sealed", False, False),
    ("Vending Series 2 (Red) Sheet #01 Japanese Vending Series 2 (1998)", "Pokemon Vending Series 2 Sheet 01 Unpeeled 1998", False, True),
]
bad = 0
for want, title, need, exp in CASES:
    got = listing_ok(want, title, need)
    if got != exp:
        bad += 1
    print("PASS" if got == exp else "FAIL", "|", "want", sorted(langs(want)) or ["english"], "| title", sorted(langs(title)) or ["-"], "|", title[:60])
assert why_not(JP_BOX, "Booster Box Simplified Chinese") == "listing is the chinese version; the want is japanese"
assert why_not("Journey Together Booster Box", "Journey Together Booster Box Sealed") == ""
assert aspect_language({"localizedAspects": [{"name": "Language", "value": "Chinese"}, {"name": "Set", "value": "x"}]}) == "Chinese"
assert listing_ok(JP_BOX, "English") and not listing_ok(JP_BOX, "Chinese") and not listing_ok("Journey Together", "Japanese")
print("ALL PASS" if not bad else f"{bad} FAILED")
sys.exit(1 if bad else 0)
