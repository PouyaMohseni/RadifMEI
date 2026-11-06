"""Staves and noteheads on a page: homr's segmentation network at three widths, each width's heads cleaned, then kept
where two of the three widths agree.

Clean-ups (a radif staff holds one melody line):
  cover  - nothing at the start of a staff: the clef and the key signature (as many accidentals as the key lists)
  mono   - one head per column of a staff: the most notehead-sized of marks closer than 0.55 spaces
  size   - notehead-sized: 0.45-1.7 spaces tall, 0.5-2.2 wide (no slivers along a staff line, no beam pieces)
  reach  - within about four ledger lines of the staff
On four printed radif pages scored against their encodings (253 notes), this found 246 with 7 false marks (F 0.97).

The staves are in the editor's format (natural pixels of the page): top, bot (the top and bottom line at xc), sp, x0,
x1, xc, slope. The heads: x, y and the staff they belong to.
"""
import time

import cv2
import numpy as np
from scipy import ndimage

WIDTHS = (1600, 1920, 2400)


def _homr(img_bgr, width, gpu):
    import homr.resize as RZ
    from homr import color_adjust
    from homr.debug import Debug
    from homr.main import get_predictions
    from homr.noise_filtering import filter_predictions
    RZ.calc_target_image_size = lambda w, h: (width, round(h * width / w))
    im = RZ.resize_image(img_bgr)
    pre = color_adjust.apply_clahe(im)
    pr = get_predictions(im, pre, "page.png", False, gpu)
    return filter_predictions(pr, Debug(pr.original, "page.png", False))


def _staves(staff_mask, W, H):
    """Five-line staves from the staff-line layer (in the network's scale), returned in the page's pixels."""
    h, w = staff_mask.shape
    sx, sy = W / w, H / h
    rows = staff_mask.sum(axis=1)
    on = rows > 0.25 * w
    lines, y = [], 0
    while y < h:
        if on[y]:
            e = y
            while e < h and on[e]:
                e += 1
            band = staff_mask[max(0, y - 2):min(h, e + 2)]
            ys, xs = np.nonzero(band)
            ys = ys + max(0, y - 2)
            slope, icpt = (np.polyfit(xs, ys, 1) if len(xs) > 20 else (0.0, float(np.mean(ys))))
            if abs(slope) > 0.05:
                slope, icpt = 0.0, float(np.mean(ys))
            lines.append({"x0": float(xs.min()), "x1": float(xs.max()), "slope": float(slope), "icpt": float(icpt)})
            y = e
        else:
            y += 1
    for L in lines:
        L["xc"] = (L["x0"] + L["x1"]) / 2
        L["yc"] = L["icpt"] + L["slope"] * L["xc"]
    lines.sort(key=lambda L: L["yc"])
    staves, i = [], 0
    while i + 4 < len(lines):
        grp = lines[i:i + 5]
        gaps = np.diff([L["yc"] for L in grp])
        if gaps.min() > 0 and gaps.max() < 1.45 * gaps.min():
            x0, x1 = min(L["x0"] for L in grp), max(L["x1"] for L in grp)
            xc, slope = (x0 + x1) / 2, float(np.mean([L["slope"] for L in grp]))
            top = grp[0]["icpt"] + grp[0]["slope"] * xc
            bot = grp[4]["icpt"] + grp[4]["slope"] * xc
            staves.append({"top": top * sy, "bot": bot * sy, "sp": (bot - top) * sy / 4, "x0": x0 * sx, "x1": x1 * sx,
                           "xc": xc * sx, "slope": slope * sy / sx})
            i += 5
        else:
            i += 1
    return staves


def _boxes(head_mask, W, H):
    h, w = head_mask.shape
    sx, sy = W / w, H / h
    lab, _ = ndimage.label(head_mask > 0)
    out = []
    for sl in ndimage.find_objects(lab):
        if sl is None:
            continue
        bh, bw = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if bh * bw < 12:
            continue
        out.append(((sl[1].start + bw / 2) * sx, (sl[0].start + bh / 2) * sy, bw * sx, bh * sy))
    return out


def _bot_at(S, x):
    return S["bot"] + S["slope"] * (x - S["xc"])


def _staff_of(staves, x, y):
    best, bd = None, 1e9
    for i, S in enumerate(staves):
        sp = S["sp"]
        top, bot = S["top"] + S["slope"] * (x - S["xc"]), _bot_at(S, x)
        if top - 5 * sp <= y <= bot + 5 * sp and S["x0"] - sp <= x <= S["x1"] + sp:
            d = 0 if top <= y <= bot else min(abs(y - top), abs(y - bot))
            if d < bd:
                best, bd = i, d
    return best


def _cover_end(ink, S, key_n):
    sp = S["sp"]
    H, W = ink.shape
    y0, y1 = int(max(0, S["top"] - 2.5 * sp)), int(min(H - 1, S["bot"] + 2.5 * sp))
    t = max(2, round(sp * 0.24))
    x1 = int(min(W - 1, S["x1"]))

    def inked(x):
        run = 0
        for v in ink[y0:y1, x]:
            run = run + 1 if v else 0
            if run > t:
                return True
        return False
    x = int(S["x0"] + 2.2 * sp)
    while x < x1 and inked(x):
        x += 1
    for _ in range(key_n):
        while x < x1 and not inked(x):
            x += 1
        while x < x1 and inked(x):
            x += 1
    return x + 0.2 * sp


def _clean(boxes, staves, ink, key_n):
    per = [[] for _ in staves]
    for b in boxes:
        k = _staff_of(staves, b[0], b[1])
        if k is not None:
            per[k].append(b)
    out = []
    for k, S in enumerate(staves):
        sp = S["sp"]
        hs = sorted(per[k])
        hs = [h for h in hs if -9 <= (_bot_at(S, h[0]) - h[1]) / (sp / 2) <= 17]                                  # reach
        hs = [h for h in hs if 0.45 * sp <= h[3] <= 1.7 * sp and 0.5 * sp <= h[2] <= 2.2 * sp]                    # size
        xe = _cover_end(ink, S, key_n)
        hs = [h for h in hs if h[0] > xe]                                                                        # cover
        kept = []                                                                                                # mono
        bad = lambda q: abs(q[2] - 1.25 * sp) / (1.25 * sp) + abs(q[3] - 0.95 * sp) / (0.95 * sp)
        for h in hs:
            if kept and abs(h[0] - kept[-1][0]) < 0.55 * sp:
                if bad(h) < bad(kept[-1]):
                    kept[-1] = h
            else:
                kept.append(h)
        out += [(h[0], h[1], k) for h in kept]
    return out


def _vote(lists, staves, need=2):
    clusters = []
    for i, L in enumerate(lists):
        for x, y, k in L:
            sp = staves[k]["sp"]
            for c in clusters:
                if c["k"] == k and abs(c["x"] - x) < 0.6 * sp and abs(c["y"] - y) < 0.6 * sp:
                    c["who"].add(i); c["pts"].append((x, y))
                    c["x"], c["y"] = float(np.mean([p[0] for p in c["pts"]])), float(np.mean([p[1] for p in c["pts"]]))
                    break
            else:
                clusters.append({"x": x, "y": y, "k": k, "who": {i}, "pts": [(x, y)]})
    return [c for c in clusters if len(c["who"]) >= need]


def detect_page(path, key_n=0, gpu=True):
    t0 = time.time()
    img = cv2.imread(path)
    if img is None:
        raise ValueError("The page image could not be read.")
    H, W = img.shape[:2]
    ink = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) < 140
    runs, staves = {}, None
    for width in WIDTHS:
        pr = _homr(img, width, gpu)
        if width == 1920:
            staves = _staves(pr.staff > 0, W, H)
        runs[width] = _boxes(pr.notehead, W, H)
    if not staves:
        return {"staves": [], "heads": [], "seconds": round(time.time() - t0, 2)}
    cleaned = [_clean(runs[w], staves, ink, int(key_n or 0)) for w in WIDTHS]
    heads = sorted(_vote(cleaned, staves), key=lambda c: (c["k"], c["x"]))
    r = lambda v: round(float(v), 1)
    return {"staves": [{k: (round(v, 6) if k == "slope" else r(v)) for k, v in S.items()} for S in staves],
            "heads": [{"x": r(c["x"]), "y": r(c["y"]), "staff": c["k"]} for c in heads],
            "seconds": round(time.time() - t0, 2)}
