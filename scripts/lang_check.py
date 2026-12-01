#!/usr/bin/env python3
"""One language rule for every listing scan: a listing must be the same language version as the want.

Why (Dec 1 2026): a Chinese-version booster box filed under a Japanese product was recommended as a bargain.
Other-language versions are cheaper, so any scan that sorts by price pulls them to the top unless it checks.

  langs(text)                          languages a title names (words, [JP]-style tags, or its script)
  listing_ok(want, title)              English want: the title names no other language.
                                       Other want: the title names no language outside the want's own.
  listing_ok(want, title, True)        ...and, for a non-English want, the title must name that language.
  aspect_language(item)                the eBay item's own "Language" item specific, '' when absent

The want's language comes from its own text (title + set): "[JP] ...", "Pokemon Japan · SV8a", "Japanese Vending",
"(Korean)", "Portuguese". No language word means English.
"""
import re

MARK = {
    "japanese": r"\bjapanese\b|\bjapan\b|\bjpn?\b|日本|ポケモン",
    "korean": r"\bkorean?\b|\bkor\b|한국|포켓몬",
    "chinese": r"\bchinese\b|\b[st][- ]?chinese\b|\bsimplified\b|\btraditional\b|\bmandarin\b|\bchn\b|\bcn\b|"
               r"中文|简体|簡體|繁體|繁体|宝可梦|寶可夢|\btaiwan(ese)?\b|\bhong ?kong\b",
    "thai": r"\bthai(land)?\b",
    "indonesian": r"\bindonesian?\b|\bbahasa\b",
    "german": r"\bgerman\b|\bdeutsch\b",
    "french": r"\bfrench\b|\bfran[cç]ais\b",
    "italian": r"\bitalian\b|\bitaliano\b",
    "spanish": r"\bspanish\b|\bespa[nñ]ol\b|\bcastellano\b",
    "portuguese": r"\bportuguese\b|\bportugu[eê]s\b|\bbrazilian\b",
    "dutch": r"\bdutch\b",
    "russian": r"\brussian\b",
    "polish": r"\bpolish\b",
}
_RX = {k: re.compile(v, re.I) for k, v in MARK.items()}
TAG = {"jp": "japanese", "kr": "korean", "cn": "chinese", "zh": "chinese", "tw": "chinese", "th": "thai", "id": "indonesian",
       "fr": "french", "de": "german", "it": "italian", "es": "spanish", "pt": "portuguese"}
_TAG = re.compile(r"\[([a-z]{2})\]", re.I)
_KANA = re.compile(r"[぀-ヿ]")
_HANGUL = re.compile(r"[가-힯]")
_HAN = re.compile(r"[一-鿿]")
_THAI = re.compile(r"[฀-๿]")


def langs(text):
    """Set of languages the text names. Empty set = nothing but English."""
    t = text or ""
    out = {k for k, rx in _RX.items() if rx.search(t)}
    for m in _TAG.finditer(t):
        if m.group(1).lower() in TAG:
            out.add(TAG[m.group(1).lower()])
    if _KANA.search(t):
        out.add("japanese")
    if _HANGUL.search(t):
        out.add("korean")
    if _THAI.search(t):
        out.add("thai")
    if _HAN.search(t) and not ({"japanese", "korean"} & out):
        out.add("chinese")          # Chinese characters with no kana or hangul around them
    return out


def listing_ok(want_text, listing_title, need_marker=False):
    w, l = langs(want_text), langs(listing_title)
    if not w:
        return not l                # English want: any other language named in the title is the wrong version
    if l - w:
        return False                # names a language the want is not (a Chinese box under a Japanese want)
    return bool(l & w) if need_marker else True


def why_not(want_text, listing_title):
    """Short reason for logs and notes, '' when the listing is fine."""
    w, l = langs(want_text), langs(listing_title)
    bad = l - w if w else l
    if bad:
        return "listing is the " + "/".join(sorted(bad)) + " version; the want is " + ("/".join(sorted(w)) if w else "english")
    return ""


def aspect_language(item):
    """The Language item specific from an eBay Browse getItem response."""
    return " ".join(str(a.get("value") or "") for a in (item or {}).get("localizedAspects") or []
                    if str(a.get("name") or "").strip().lower() == "language").strip()
