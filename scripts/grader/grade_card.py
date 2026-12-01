#!/usr/bin/env python3
"""Card grade check from photos: measurements and close-up sheets. No trained model.

For raw Pokemon cards photographed on a phone (also works through a slab, less precisely). It measures centering
(front and back) and back-edge whitening at the photo's full resolution, checks that the photo is good enough to
judge, and writes close-up sheets of every corner and edge, to be judged by eye against PSA's published standards
(docs/psa_rubric.md). The numbers are aids for that judgement, not a grade.

    python grade_card.py --out OUT photo1.jpg photo2.jpg ...

Writes OUT/report.json and, per photo, OUT/<n>_<side>_overview.jpg, <n>_<side>_corners.jpg, <n>_<side>_edges.jpg.
Needs only opencv-python-headless and numpy.
"""
import argparse, json, os, sys

import cv2
import numpy as np

CARD_W_MM, CARD_H_MM = 63.0, 88.0
CARD_AR = CARD_W_MM / CARD_H_MM
MAXH = 3200          # flattened card height cap, px
MARGIN = 0.05        # background kept around the flattened card, as a share of card width
K = 17               # scan lines per side

# PSA's published centering limits (worst side's share, %), psacard.com/resources/cardgradingstandards, read Dec 2026.
# "strict" is the tighter end of each range; PSA allows about 5 points more when the rest of the card is strong.
FRONT_LIMITS = [(10, 55), (9, 60), (8, 65), (7, 70)]
BACK_LIMITS = [(10, 75), (9, 90)]


def quads(img, ar_lo, ar_hi, min_frac):
    """Every 4-sided outline with the wanted aspect ratio -> list of (corner points tl,tr,br,bl ; height px)."""
    h0, w0 = img.shape[:2]
    sc = 1000 / max(h0, w0)
    small = cv2.resize(img, (int(w0 * sc), int(h0 * sc)))
    blur = cv2.GaussianBlur(small, (5, 5), 0)
    gray = cv2.cvtColor(blur, cv2.COLOR_BGR2GRAY)
    # brightness alone first; then brightness + each colour channel + saturation, so a navy back still stands out on a dark table
    sets = [[gray], [gray, blur[..., 0], blur[..., 1], blur[..., 2], cv2.cvtColor(blur, cv2.COLOR_BGR2HSV)[..., 1]]]
    found = []
    for chans in sets:
        for lo, hi in ((30, 100), (50, 150), (10, 60), (80, 200)):
            e = np.zeros(small.shape[:2], np.uint8)
            for ch in chans:
                e |= cv2.Canny(ch, lo, hi)
            for it in (1, 2):
                ed = cv2.dilate(e, np.ones((3, 3), np.uint8), iterations=it)
                cs, _ = cv2.findContours(ed, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
                for c in sorted(cs, key=cv2.contourArea, reverse=True)[:12]:
                    if cv2.contourArea(c) < min_frac * small.shape[0] * small.shape[1]:
                        break
                    p = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
                    if len(p) != 4:
                        continue
                    pts = p.reshape(4, 2).astype("float32") / sc
                    s, d = pts.sum(1), np.diff(pts, axis=1).ravel()
                    q = np.array([pts[s.argmin()], pts[d.argmin()], pts[s.argmax()], pts[d.argmax()]], dtype="float32")
                    wq = (np.linalg.norm(q[0] - q[1]) + np.linalg.norm(q[3] - q[2])) / 2
                    hq = (np.linalg.norm(q[0] - q[3]) + np.linalg.norm(q[1] - q[2])) / 2
                    if hq > 0 and ar_lo <= wq / hq <= ar_hi and not any(np.abs(q - f[0]).max() < 0.01 * max(h0, w0) for f in found):
                        found.append((q, hq))
    return found


def edge_score(img, q, hq):
    """How card-like an outline is: the share of scan lines, on all four sides, where a clean step from background to
    border sits right on the outline. A real card scores near 1; an outline around background texture scores low."""
    hh = 600; ww = int(round(hh * CARD_AR)); m = int(round(MARGIN * ww)); ppm = ww / CARD_W_MM
    dst = np.array([[m, m], [m + ww - 1, m], [m + ww - 1, m + hh - 1], [m, m + hh - 1]], dtype="float32")
    flat = cv2.warpPerspective(img, cv2.getPerspectiveTransform(q, dst), (ww + 2 * m, hh + 2 * m), flags=cv2.INTER_AREA, borderMode=cv2.BORDER_REPLICATE)
    lab = cv2.cvtColor(cv2.GaussianBlur(flat, (0, 0), 0.8), cv2.COLOR_BGR2LAB).astype(np.float32)
    return outline_hits(lab, m, ppm)


def is_inner_frame(inner, outer):
    """True when `inner` sits inside `outer` like a card's printed frame inside its edge: every corner inset 1.2-8 mm both ways."""
    q, hq = outer
    M = cv2.getPerspectiveTransform(q, np.array([[0, 0], [CARD_W_MM, 0], [CARD_W_MM, CARD_H_MM], [0, CARD_H_MM]], dtype="float32"))
    p = cv2.perspectiveTransform(inner[0].reshape(1, 4, 2), M)[0]           # inner corners in the outer card's millimetres
    ins = [(p[0][0], p[0][1]), (CARD_W_MM - p[1][0], p[1][1]), (CARD_W_MM - p[2][0], CARD_H_MM - p[2][1]), (p[3][0], CARD_H_MM - p[3][1])]
    return all(1.2 <= v <= 8.0 for xy in ins for v in xy)


def best_quad(img, ar_lo, ar_hi, min_frac):
    """The most card-like outline, ignoring outlines that are just the frame printed inside a larger card-like outline."""
    ok = [(q, hq, sc_) for q, hq, sc_ in ((q, hq, edge_score(img, q, hq)) for q, hq in quads(img, ar_lo, ar_hi, min_frac)) if sc_ >= 0.55]
    outer = [c for c in ok if not any(o is not c and is_inner_frame(c[:2], o[:2]) for o in ok)]
    if os.environ.get("GRADE_DEBUG"):
        print("outlines (height px, score):", [(int(h), round(s_, 2)) for _, h, s_ in ok], "kept:", [int(h) for _, h, _ in outer], file=sys.stderr)
    return max(outer, key=lambda x: (round(x[2], 2), x[1])) if outer else None


def flatten(img, q, hq):
    """Perspective-correct the card to a flat rectangle with a margin of background around it."""
    hh = int(min(MAXH, hq)); ww = int(round(hh * CARD_AR)); m = int(round(MARGIN * ww))
    dst = np.array([[m, m], [m + ww - 1, m], [m + ww - 1, m + hh - 1], [m, m + hh - 1]], dtype="float32")
    M = cv2.getPerspectiveTransform(q, dst)
    return cv2.warpPerspective(img, M, (ww + 2 * m, hh + 2 * m), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE), ww, hh, m


def refine(img, q, hq):
    """Sharpen the outline: flatten once, find the true card edge along each side at full resolution, fit a straight
    line to each side and take the four intersections as the corners. Returns the improved (q, hq), or the input."""
    flat, ww, hh, m = flatten(img, q, hq)
    H_, W_ = flat.shape[:2]; ppm = ww / CARD_W_MM
    lab = cv2.cvtColor(cv2.GaussianBlur(flat, (0, 0), max(0.6, 0.06 * ppm)), cv2.COLOR_BGR2LAB).astype(np.float32)
    col = border_colour(lab, m, ppm)
    fits = {}
    for name, k in (("left", 0), ("top", 1), ("right", 2), ("bottom", 3)):
        runs = border_runs(np.rot90(lab, k), m, ppm, col, 0.12, 0.88, 31)
        pts = np.array([(y, e1) for e1, _, y in runs if e1 is not None], np.float32)
        if len(pts) < 12:
            return q, hq
        a, b = np.polyfit(pts[:, 0], pts[:, 1], 1)
        res = np.abs(pts[:, 1] - (a * pts[:, 0] + b)); keep = res <= max(1.5, 2.5 * float(np.median(res)) * 1.4826)
        if keep.sum() < 10:
            return q, hq
        a, b = np.polyfit(pts[keep, 0], pts[keep, 1], 1)       # in the rotated view: edge column = a * row + b
        fits[name] = (float(a), float(b))
    # back to the flat image's own x,y: left x = a*y + b ; top y = a*(W-1-x) + b ; right x = W-1-(a*(H-1-y)+b) ; bottom y = H-1-(a*x+b)
    aL, bL = fits["left"]; aT, bT = fits["top"]; aR, bR = fits["right"]; aB, bB = fits["bottom"]
    vert = {"left": (aL, bL), "right": (aR, (W_ - 1) - aR * (H_ - 1) - bR)}                 # x = A*y + B
    horiz = {"top": (-aT, aT * (W_ - 1) + bT), "bottom": (-aB, (H_ - 1) - bB)}             # y = C*x + D
    def cross(v, h):
        A, B = vert[v]; C, D = horiz[h]
        x = (A * D + B) / (1 - A * C); return [x, C * x + D]
    c = np.array([cross("left", "top"), cross("right", "top"), cross("right", "bottom"), cross("left", "bottom")], np.float32)
    dst = np.array([[m, m], [m + ww - 1, m], [m + ww - 1, m + hh - 1], [m, m + hh - 1]], dtype="float32")
    Minv = np.linalg.inv(cv2.getPerspectiveTransform(q, dst))
    q2 = cv2.perspectiveTransform(c.reshape(1, 4, 2), Minv)[0].astype("float32")
    h2 = (np.linalg.norm(q2[0] - q2[3]) + np.linalg.norm(q2[1] - q2[2])) / 2
    w2 = (np.linalg.norm(q2[0] - q2[1]) + np.linalg.norm(q2[3] - q2[2])) / 2
    if not (0.9 * hq <= h2 <= 1.1 * hq) or not (0.64 <= w2 / h2 <= 0.79):
        return q, hq
    return q2, float(h2)


def find_card(img):
    """The card itself, or the card inside a grading slab. -> (flat image, card w, card h, margin, source px height, in_slab)."""
    b = best_quad(img, 0.66, 0.77, 0.08)
    if b is not None:
        q, hq = refine(img, *refine(img, b[0], b[1]))
        return (*flatten(img, q, hq), int(hq), False)
    slabs = quads(img, 0.53, 0.66, 0.12)             # a PSA slab is about 3.3 x 5.35 in
    for sq, sh in sorted(slabs, key=lambda x: -x[1])[:3]:
        sw = int(sh * 0.62)
        M = cv2.getPerspectiveTransform(sq, np.array([[0, 0], [sw - 1, 0], [sw - 1, int(sh) - 1], [0, int(sh) - 1]], dtype="float32"))
        slab = cv2.warpPerspective(img, M, (sw, int(sh)))
        roi = slab[int(0.20 * sh):, :]
        b = best_quad(roi, 0.66, 0.77, 0.30)
        if b is not None:
            q, hq = refine(roi, *refine(roi, b[0], b[1]))
            return (*flatten(roi, q, hq), int(hq), True)
    return None


def side_of(card):
    """'back' for the standard blue Pokemon card back, else 'front'."""
    hsv = cv2.cvtColor(cv2.resize(card, (126, 176)), cv2.COLOR_BGR2HSV)
    top = hsv[10:52, 15:111]; mid = hsv[63:92, 38:88]
    blue = ((hsv[..., 0] >= 95) & (hsv[..., 0] <= 130) & (hsv[..., 1] > 60)).mean()
    ylw = ((top[..., 0] >= 15) & (top[..., 0] <= 40) & (top[..., 1] > 90)).mean()
    red = (((mid[..., 0] <= 8) | (mid[..., 0] >= 170)) & (mid[..., 1] > 90)).mean()
    return "back" if blue > 0.35 and ylw > 0.10 and red > 0.03 else "front"


def side_samples(v, m, ppm, lo, hi, n):
    """Colour samples just inside the outline (0.5-1.3 mm in) along one side of a rotated view. -> [(row, colour, noise)]."""
    H_ = v.shape[0]; r1, r2 = max(3, int(0.5 * ppm)), max(6, int(1.3 * ppm)); half = max(2, int(0.25 * ppm))
    out = []
    for y in np.linspace(m + lo * (H_ - 2 * m), m + hi * (H_ - 2 * m), n).astype(int):
        zone = v[y - half:y + half + 1, m + r1:m + r2].mean(0)
        ref = np.median(zone, 0)
        out.append((int(y), ref, float(np.median(np.linalg.norm(zone - ref, axis=1)))))
    return out


def border_colour(lab, m, ppm):
    """The card's border colour: the median of the samples from all four sides (most land on the border even when the
    outline is a little off)."""
    refs = np.array([r for k in range(4) for _, r, _ in side_samples(np.rot90(lab, k), m, ppm, 0.12, 0.88, 25)])
    col = np.median(refs, 0)
    near = np.linalg.norm(refs - col, axis=1) < 25
    return np.median(refs[near], 0) if near.mean() >= 0.5 else col


def border_runs(v, m, ppm, col, lo=0.25, hi=0.75, n=K):
    """One side, rotated so the card's edge runs down the left of `v`. For n scan lines across the lo-hi span of the side,
    find the stretch of border colour: it starts at the card's edge and ends at the inner frame. Each line is matched
    against the border colour sampled on that line (lighting varies across a photo); where the sample did not land on
    the border (outline a little off, an edge nick, glare) the nearest good line's colour is used instead.
    -> list of (edge, inner, row); edge/inner are None where no clean border was found."""
    W_ = v.shape[1]
    half = max(2, int(0.25 * ppm)); sus = max(3, int(0.3 * ppm))
    s0, s_mid, s1 = max(1, m - int(2.5 * ppm)), m + int(3.0 * ppm), min(W_ - 1, m + int(11 * ppm))
    smp = side_samples(v, m, ppm, lo, hi, n)
    okv = [i for i, (_, r, _) in enumerate(smp) if np.linalg.norm(r - col) < 35]
    out = []
    for i, (y, ref, noise) in enumerate(smp):
        if i not in okv:
            if okv:
                j = min(okv, key=lambda t: abs(t - i)); ref, noise = smp[j][1], smp[j][2]
            else:
                ref, noise = col, 3.0
        T = max(14.0, 5.0 * noise)
        line = v[y - half:y + half + 1, :s1].mean(0)
        match = np.linalg.norm(line - ref, axis=1) < T
        e1 = e2 = None
        for a_ in range(s0, min(s_mid, s1 - sus)):              # from the background inward: first clean run of border colour
            if match[a_:a_ + sus].all():
                e1 = a_ if a_ > s0 else None; break             # border colour right at the window's start = no edge seen
        if e1 is not None:
            for b_ in range(e1 + sus, s1 - sus):                # then inward to where the border colour stops
                if not match[b_:b_ + sus].any():
                    e2 = b_; break
        out.append((e1, e2, y))
    return out


def outline_hits(lab, m, ppm):
    """For checking a candidate outline (works for borderless cards too): the share of scan lines, on all four sides,
    where the colour just inside the outline gives way to something else right at the outline."""
    r1 = max(3, int(0.5 * ppm)); hit = tot = 0
    for k in range(4):
        v = np.rot90(lab, k)
        for y, ref, noise in side_samples(v, m, ppm, 0.25, 0.75, K):
            half = max(2, int(0.25 * ppm))
            d = np.linalg.norm(v[y - half:y + half + 1, :m + r1 + 1].mean(0) - ref, axis=1)
            T = max(12.0, 5.0 * noise); e1 = None
            for i in range(m + r1, 1, -1):
                if d[i] > T and d[i - 1] > T:
                    e1 = i + 1; break
            tot += 1; hit += e1 is not None and abs(e1 - m) <= 1.0 * ppm
    return hit / max(1, tot)


def measure_centering(flat, ww, hh, m):
    """Border widths (mm) per side and the L/R and T/B split. None when the borders cannot be measured reliably."""
    ppm = ww / CARD_W_MM
    lab = cv2.cvtColor(cv2.GaussianBlur(flat, (0, 0), max(0.6, 0.06 * ppm)), cv2.COLOR_BGR2LAB).astype(np.float32)
    col = border_colour(lab, m, ppm)
    res, lines = {}, {}
    for name, k in (("left", 0), ("top", 1), ("right", 2), ("bottom", 3)):   # rot90 k times brings that side to the left
        runs = border_runs(np.rot90(lab, k), m, ppm, col)
        good = [(a_, b_) for a_, b_, _ in runs if a_ is not None and b_ is not None and b_ - a_ > 0.6 * ppm]
        if len(good) < 0.5 * K:
            return None, None
        w = np.array([b_ - a_ for a_, b_ in good], np.float32)
        med = float(np.median(w)); mad = float(np.median(np.abs(w - med))) * 1.4826
        if med <= 0 or mad / med > 0.15:
            return None, None
        res[name] = {"mm": round(med / ppm, 2), "px": round(med, 1), "spread": round(mad / med, 3)}
        lines[name] = (float(np.median([a_ for a_, _ in good])), float(np.median([b_ for _, b_ in good])))
    L, R, T_, B = (res[k]["px"] for k in ("left", "right", "top", "bottom"))
    lr = max(L, R) / (L + R) * 100; tb = max(T_, B) / (T_ + B) * 100
    res.update({"lr": f"{lr:.1f}/{100 - lr:.1f}", "tb": f"{tb:.1f}/{100 - tb:.1f}", "worst": round(max(lr, tb), 1),
                "lrWide": "left" if L >= R else "right", "tbWide": "top" if T_ >= B else "bottom"})
    return res, lines


def centering_cap(worst, side):
    """Highest PSA grade the measured centering allows on its own (strict limit, and with PSA's ~5 point leeway)."""
    lim, floor = (FRONT_LIMITS, 6) if side == "front" else (BACK_LIMITS, 8)
    strict = next((g for g, x in lim if worst <= x + 0.5), floor)
    lenient = next((g for g, x in lim if worst <= x + 5.0), floor)
    name = lambda g: f"PSA {g}" + (" or lower" if g == floor else "")
    note = f"{side} centering alone allows {name(strict)}" + (f" ({name(lenient)} if the rest of the card is strong)" if lenient != strict else "")
    return {"strict": strict, "withLeeway": lenient, "note": note}


def whitening(flat, ww, hh, m):
    """Back only: share (%) of white pixels in the outer part of the blue border, per side and per corner. Clean is ~0."""
    ppm = ww / CARD_W_MM; r = int(3.0 * ppm)
    H_, W_ = flat.shape[:2]
    mask = np.zeros((H_, W_), np.uint8)
    x0, y0, x1, y1 = m, m, m + ww - 1, m + hh - 1
    cv2.rectangle(mask, (x0 + r, y0), (x1 - r, y1), 255, -1); cv2.rectangle(mask, (x0, y0 + r), (x1, y1 - r), 255, -1)
    for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
        cv2.circle(mask, (cx, cy), r, 255, -1)
    dist = cv2.distanceTransform(mask, cv2.DIST_L2, 3)
    band = (dist > 0.3 * ppm) & (dist < 1.6 * ppm)
    hsv = cv2.cvtColor(flat, cv2.COLOR_BGR2HSV)
    white = (hsv[..., 2] > 185) & (hsv[..., 1] < 60)
    c = int(0.10 * ww)
    reg = {"top": (slice(y0, y0 + c), slice(x0 + c, x1 - c)), "bottom": (slice(y1 - c, y1 + 1), slice(x0 + c, x1 - c)),
           "left": (slice(y0 + c, y1 - c), slice(x0, x0 + c)), "right": (slice(y0 + c, y1 - c), slice(x1 - c, x1 + 1)),
           "tl": (slice(y0, y0 + c), slice(x0, x0 + c)), "tr": (slice(y0, y0 + c), slice(x1 - c, x1 + 1)),
           "bl": (slice(y1 - c, y1 + 1), slice(x0, x0 + c)), "br": (slice(y1 - c, y1 + 1), slice(x1 - c, x1 + 1))}
    f = lambda s: round(float(white[s][band[s]].mean()) * 100, 2) if band[s].any() else 0.0
    out = {"sides": {k: f(reg[k]) for k in ("top", "bottom", "left", "right")}, "corners": {k: f(reg[k]) for k in ("tl", "tr", "bl", "br")}}
    # wear shows as specks and nicks (a few percent at most); a quarter of the band or more turning white is a reflection
    out["glare"] = [k for grp in ("sides", "corners") for k, v in out[grp].items() if v > 25]
    return out


def label(img, text, scale=0.8):
    cv2.putText(img, text, (10, int(30 * scale + 6)), cv2.FONT_HERSHEY_SIMPLEX, scale, (0, 0, 0), 5, cv2.LINE_AA)
    cv2.putText(img, text, (10, int(30 * scale + 6)), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 2, cv2.LINE_AA)
    return img


def sheets(flat, ww, hh, m, lines, stem, title):
    H_, W_ = flat.shape[:2]
    # overview, with the measured card edge (green) and inner frame (magenta) drawn in
    ov = flat.copy(); t = max(2, ww // 500)
    if lines:
        for name, (a, b) in lines.items():
            for v, col in ((a, (0, 220, 0)), (b, (255, 0, 255))):
                v = int(round(v))
                if name == "left": cv2.line(ov, (v, 0), (v, H_ - 1), col, t)
                elif name == "right": cv2.line(ov, (W_ - 1 - v, 0), (W_ - 1 - v, H_ - 1), col, t)
                elif name == "top": cv2.line(ov, (0, v), (W_ - 1, v), col, t)
                else: cv2.line(ov, (0, H_ - 1 - v), (W_ - 1, H_ - 1 - v), col, t)
    ov = cv2.resize(ov, (int(W_ * 1200 / H_), 1200), interpolation=cv2.INTER_AREA)
    cv2.imwrite(stem + "_overview.jpg", label(ov, title), [cv2.IMWRITE_JPEG_QUALITY, 88])
    # corners at full resolution, each with a little background so the tip shows
    c = int(0.17 * ww)
    crops = {"top-left": flat[0:c, 0:c], "top-right": flat[0:c, W_ - c:W_], "bottom-left": flat[H_ - c:H_, 0:c], "bottom-right": flat[H_ - c:H_, W_ - c:W_]}
    tiles = [label(cv2.resize(v, (700, 700), interpolation=cv2.INTER_CUBIC if c < 700 else cv2.INTER_AREA), k) for k, v in crops.items()]
    cv2.imwrite(stem + "_corners.jpg", np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])]), [cv2.IMWRITE_JPEG_QUALITY, 92])
    # edges: the outer strip of each side, laid flat, split in two halves so the detail stays large
    tk = int(0.075 * ww) + m
    strips = {"top edge": flat[0:tk, :], "bottom edge": np.rot90(flat[H_ - tk:H_, :], 2),
              "left edge": np.rot90(flat[:, 0:tk], 3), "right edge": np.rot90(flat[:, W_ - tk:W_], 1)}
    rows = []
    for k, v in strips.items():
        half = v.shape[1] // 2
        for part, piece in (("first half", v[:, :half]), ("second half", v[:, half:])):
            p = cv2.resize(np.ascontiguousarray(piece), (1500, max(40, int(piece.shape[0] * 1500 / piece.shape[1]))), interpolation=cv2.INTER_CUBIC)
            rows.append(label(p, f"{k}, {part} (card edge at the top of the strip)", 0.6))
    cv2.imwrite(stem + "_edges.jpg", np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 92])
    return [stem + "_overview.jpg", stem + "_corners.jpg", stem + "_edges.jpg"]


def check_photo(path, n, out):
    info = {"file": os.path.basename(path), "flags": []}
    img = cv2.imread(path, cv2.IMREAD_COLOR)
    if img is None:
        info["flags"].append("could not read this file as a photo (HEIC needs converting to JPEG first)"); return info
    info["photoPx"] = [int(img.shape[1]), int(img.shape[0])]
    found = find_card(img)
    if found is None:
        info["flags"].append("card outline not found: retake on a plain dark surface with the whole card and a little background in frame")
        return info
    flat, ww, hh, m, px, in_slab = found
    card = flat[m:m + hh, m:m + ww]
    side = side_of(card)
    info.update({"side": side, "cardPx": px, "inSlab": in_slab})
    if px < 1400:
        info["flags"].append(f"card is only {px}px tall in this photo: fine for centering, too small to judge corners and edges for a 9 or 10 (aim for 2500px+: fill the frame)")
    g = cv2.cvtColor(cv2.resize(card, (int(1500 * CARD_AR), 1500), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
    info["sharpness"] = round(float(cv2.Laplacian(g, cv2.CV_64F).var()), 1)
    if info["sharpness"] < 12:      # a rough hint only (plain card backs score low); judge focus by eye on the corners sheet
        info["flags"].append("photo may be out of focus: check the corners sheet, and retake if the card edge is not crisp")
    hsv = cv2.cvtColor(card, cv2.COLOR_BGR2HSV)
    info["glarePct"] = round(float(((hsv[..., 2] > 250) & (hsv[..., 1] < 25)).mean()) * 100, 2)
    if info["glarePct"] > 3:
        info["flags"].append("glare covers part of the card: move the light to the side or tilt the phone slightly")
    if in_slab:
        info["flags"].append("card is inside a slab: measurements are approximate (plastic edges and reflections)")
    cen, lines = measure_centering(flat, ww, hh, m)
    if cen:
        info["centering"] = cen
        info["centeringCap"] = centering_cap(cen["worst"], side)
    else:
        info["centering"] = None
        info["flags"].append("centering not measurable here (borderless or full-art design, low contrast with the background, or glare): judge it by eye on the overview")
    if side == "back":
        info["whitening"] = whitening(flat, ww, hh, m)
        if info["whitening"]["glare"]:
            names = {"tl": "top-left corner", "tr": "top-right corner", "bl": "bottom-left corner", "br": "bottom-right corner"}
            info["flags"].append("a reflection washes out the " + ", ".join(names.get(k, k + " edge") for k in info["whitening"]["glare"])
                                 + ": whitening cannot be judged there; retake with the light off to one side")
    title = f"photo {n}: {side.upper()}  {px}px" + (f"  centering L/R {cen['lr']}  T/B {cen['tb']}" if cen else "  centering not measured")
    info["sheets"] = [os.path.basename(x) for x in sheets(flat, ww, hh, m, lines, os.path.join(out, f"{n}_{side}"), title)]
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True); ap.add_argument("photos", nargs="+")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rep = {"tool": "grade_card.py (measurements only, no trained model)", "photos": [check_photo(p, i + 1, a.out) for i, p in enumerate(a.photos)]}
    sides = {p.get("side") for p in rep["photos"] if p.get("side")}
    rep["missing"] = [s for s in ("front", "back") if s not in sides]
    caps = [p["centeringCap"]["strict"] for p in rep["photos"] if p.get("centeringCap")]
    rep["centeringCap"] = min(caps) if caps else None
    json.dump(rep, open(os.path.join(a.out, "report.json"), "w"), indent=1)
    print(json.dumps(rep, indent=1))


if __name__ == "__main__":
    main()
