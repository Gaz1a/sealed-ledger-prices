#!/usr/bin/env python3
"""Self-test for grade_card.py on synthetic cards with known borders (no real photos needed).
    python scripts/grader/test_grade_card.py [workdir]"""
import json, os, sys, tempfile
import cv2, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import grade_card as G

rng = np.random.default_rng(3)


def card(kind, L, R, T, B, ww=2150, hh=3003):
    c = np.zeros((hh, ww, 3), np.uint8)
    if kind == "front":
        c[:] = (40, 200, 235)                                   # yellow border (BGR)
        c[T:hh - B, L:ww - R] = (150, 110, 70)                  # inner panel
        c[T + 250:T + 1300, L + 120:ww - R - 120] = rng.integers(0, 255, (1050, ww - L - R - 240, 3), dtype=np.uint8)   # "art"
    else:
        c[:] = (120, 50, 25)                                    # navy border
        inner = np.full((hh - T - B, ww - L - R, 3), (200, 120, 60), np.uint8)
        inner = np.clip(inner.astype(int) + rng.normal(0, 14, inner.shape), 0, 255).astype(np.uint8)
        c[T:hh - B, L:ww - R] = inner
        c[int(.08 * hh):int(.28 * hh), int(.14 * ww):int(.86 * ww)] = (40, 200, 240)      # yellow logo
        cv2.circle(c, (ww // 2, int(.47 * hh)), int(.22 * ww), (40, 40, 220), -1)         # red ball
        for x in (260, 520, 900, 1210, 1480, 1800):                                          # nicks of whitening along the bottom edge
            c[hh - 34:hh - 5, x:x + 70] = (245, 245, 245)
    c = cv2.GaussianBlur(c, (0, 0), 1.2)
    m = np.zeros((hh, ww), np.uint8); r = 100                    # rounded corners
    cv2.rectangle(m, (r, 0), (ww - r, hh), 255, -1); cv2.rectangle(m, (0, r), (ww, hh - r), 255, -1)
    for x, y in ((r, r), (ww - r, r), (r, hh - r), (ww - r, hh - r)): cv2.circle(m, (x, y), r, 255, -1)
    return c, m


def photo(c, m):
    """Drop the card onto a dark textured table, rotated and with a little perspective, like a phone photo."""
    H, W = 4032, 3024
    bg = np.clip(rng.normal(38, 6, (H, W, 3)), 0, 255).astype(np.uint8)
    hh, ww = c.shape[:2]
    src = np.float32([[0, 0], [ww, 0], [ww, hh], [0, hh]])
    dst = np.float32([[520, 430], [2530, 560], [2440, 3560], [450, 3400]])
    M = cv2.getPerspectiveTransform(src, dst)
    wc = cv2.warpPerspective(c, M, (W, H), flags=cv2.INTER_CUBIC); wm = cv2.warpPerspective(m, M, (W, H))
    bg[wm > 127] = wc[wm > 127]
    return cv2.GaussianBlur(bg, (0, 0), 0.8)


def main():
    work = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
    os.makedirs(work, exist_ok=True)
    cases = [("front", 156, 128, 140, 140, 54.9, 50.0), ("back", 120, 180, 150, 150, 60.0, 50.0), ("front", 200, 100, 170, 110, 66.7, 60.7)]
    ok = True
    for i, (kind, L, R, T, B, lr, tb) in enumerate(cases):
        f = os.path.join(work, f"synthetic_{i}_{kind}.jpg")
        cv2.imwrite(f, photo(*card(kind, L, R, T, B)), [cv2.IMWRITE_JPEG_QUALITY, 92])
        r = G.check_photo(f, i + 1, work)
        cen = r.get("centering") or {}
        glr = float(cen.get("lr", "0/0").split("/")[0]); gtb = float(cen.get("tb", "0/0").split("/")[0])
        good = r.get("side") == kind and abs(glr - lr) <= 1.2 and abs(gtb - tb) <= 1.2
        if kind == "back":
            wh = (r.get("whitening") or {}).get("sides") or {"bottom": 0, "top": 99}; good = good and wh["bottom"] > 2 and wh["top"] < 0.5
        ok = ok and good
        print(("PASS" if good else "FAIL"), kind, "expected L/R", lr, "T/B", tb, "| got", cen.get("lr"), cen.get("tb"), "| cap", (r.get("centeringCap") or {}).get("note"),
              "| whitening", (r.get("whitening") or {}).get("sides"), "| flags", r.get("flags"))
    print("ALL PASS" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
