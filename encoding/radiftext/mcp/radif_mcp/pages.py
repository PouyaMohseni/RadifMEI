"""Staves on a scanned page, found from the image alone (the rules built and tested on Maroufi 1963, then on six more
books): every page is first drawn 3000 pixels wide and straightened; coordinates given back are in the page image's own
pixels.

- the staves: a comb of five evenly spaced inked rows, over narrow windows across the page (lines tilt and curve);
- each staff's five lines found again close up near its left end (a beam is one thick row, not five);
- where a staff begins: the first column, right of the margin, with four of its five lines inked (a gusheh's title in
  the margin has no lines), walking back through a faintly printed clef;
- a system alone: from just under the staff above to just over the staff below; in each gap, every ink mark is given
  to the staff it hangs from (a stem) or to the nearer one, and the other staff's marks are painted over.
"""
import functools
import io

import numpy as np
from PIL import Image
from scipy import ndimage

WIDTH = 3000
INK = 160


def _window(a, x0, x1, spacing, ink):
    h, w = a.shape
    f = a[:, int(w * x0): int(w * x1)].mean(1)
    f = np.maximum(f, np.r_[f[1:], 0])
    best, sp = -1.0, spacing[0]
    for s in range(*spacing):
        if h - 4 * s <= 0:
            continue
        sc = np.sort(sum(f[k * s: h - (4 - k) * s] for k in range(5)))[-50:].mean()
        if sc > best:
            best, sp = sc, s
    comb = sum(f[k * sp: h - (4 - k) * sp] for k in range(5))
    low = np.minimum.reduce([f[k * sp: h - (4 - k) * sp] for k in range(5)])
    return np.r_[np.where(low > ink, comb, 0), np.zeros(4 * sp)][:h], sp


class Page:
    """One scanned page: its staves, each staff's lines and start, a system alone, a clef-and-key strip."""

    def __init__(self, data: bytes):
        im = Image.open(io.BytesIO(data)).convert("L")
        self.orig_size = im.size
        self.scale = WIDTH / im.width
        im = im.resize((WIDTH, max(1, round(im.height * self.scale))))
        small = np.array(im.resize((im.width // 3, im.height // 3))) < 128

        def score(d):
            r = np.array(Image.fromarray((small * 255).astype(np.uint8)).rotate(d, fillcolor=0)) > 0
            f = r[:, int(r.shape[1] * .2): int(r.shape[1] * .8)].mean(1)
            return (f ** 2).sum()
        self.angle = float(max(np.arange(-1.5, 1.51, 0.1), key=score))
        self.im = im.rotate(self.angle, fillcolor=255, resample=Image.BICUBIC)
        self.g = np.array(self.im)
        self.ink = self.g < INK

    # ---------------------------------------------------------------- geometry
    @functools.cached_property
    def spacing(self) -> int:
        b = np.where(self.ink.mean(1, keepdims=True) > 0.95, False, self.ink)
        _, sp = _window(b, 0.3, 0.7, (8, 45), 0.25)
        return int(sp)

    @functools.cached_property
    def staves(self) -> list[tuple[int, int]]:
        """Rough (top line, bottom line) of each staff, top to bottom."""
        a = np.where(self.ink.mean(1, keepdims=True) > 0.95, False, self.ink)
        sp = self.spacing
        best = None
        for x in np.arange(0.08, 0.8, 0.04):
            s, _ = _window(a, x, x + 0.05, (max(6, sp - 3), sp + 4), 0.25)
            best = s if best is None else np.maximum(best, s[:len(best)])
        out = []
        for y in np.argsort(-best):
            if best[y] <= 0:
                break
            if all(abs(y - t) >= 5.5 * sp for t in out):
                out.append(int(y))
        out.sort()
        return [(t, t + 4 * sp) for t in out if t < 0.94 * a.shape[0]]

    @functools.lru_cache(maxsize=256)
    def lines(self, k: int, left: bool = False) -> tuple[list[int], int]:
        """The five lines of staff k, found again close up (near its left end with left=True)."""
        t, _ = self.staves[k]
        w = self.g.shape[1]
        s0 = self.spacing
        x0, x1 = (0.1, 0.45) if left else (0.3, 0.9)
        y0 = max(0, t - 70)
        band = self.ink[y0: t + 4 * (s0 + 4) + 70, int(w * x0): int(w * x1)].mean(1)
        best = None
        for s in range(max(6, s0 - 3), s0 + 4):
            for y in range(0, len(band) - 4 * s):
                five = [band[y + j * s] for j in range(5)]
                sc = min(five) * 5 + sum(five) - abs(y0 + y - t) / 40
                if best is None or sc > best[0]:
                    best = (sc, y, s)
        _, y, sp = best
        return [y0 + y + j * sp for j in range(5)], sp

    @functools.lru_cache(maxsize=256)
    def start(self, k: int) -> int:
        """The x where staff k begins (its clef)."""
        ys, sp = self.lines(k, left=True)
        w = self.g.shape[1]
        shifts = range(-12, 13, 2)
        four, three = np.zeros(w, bool), np.zeros(w, bool)
        for d in shifts:
            n = sum(self.ink[q + d - 1: q + d + 2].any(0).astype(int) for q in ys)
            four |= n >= 4
            three |= n >= 3
        run = max(8, sp // 2)
        x = next((x for x in range(int(w * 0.03), int(w * 0.7)) if four[x: x + run].mean() > 0.8), int(w * 0.08))
        while x - sp > int(w * 0.03) and three[x - sp: x].mean() > 0.3:
            x -= 4
        return x

    @functools.cached_property
    def owners(self):
        """For the gap above each staff k (k >= 1): (y0, y1, labelled marks, the labels belonging to the staff above)."""
        st = [self.lines(k) for k in range(len(self.staves))]
        out = {}
        for k in range(1, len(st)):
            sp = st[k][1]
            y0, y1 = st[k - 1][0][4] + 4, st[k][0][0] - 3
            if y1 - y0 < 10:
                continue
            lab, _ = ndimage.label(self.ink[y0:y1], structure=np.ones((3, 3)))
            objs = ndimage.find_objects(lab)
            hang = [(s[1].start, s[1].stop, s[0].stop) for s in objs if s and s[0].start == 0]
            up = {i for i, s in enumerate(objs, 1) if s and s[0].start == 0}
            for i, s in enumerate(objs, 1):
                if not s or s[0].start == 0 or s[0].stop >= y1 - y0:
                    continue
                xa, xb, top = s[1].start, s[1].stop, s[0].start
                above = [top - bot for a0, a1, bot in hang if a0 - sp <= xb and a1 + sp >= xa and bot <= top + 2]
                if (min(above) if above else top + 4) < (y1 - y0) - s[0].stop:
                    up.add(i)
            out[k] = (y0, y1, lab, up)
        return out

    # ---------------------------------------------------------------- images
    def system(self, k: int, blank_neighbours: bool = True, cut: tuple | None = None) -> Image.Image:
        """System k alone; cut (x0, x1) in the page image's own pixels (None: open): a shared system's other part blanked."""
        im = self._system(k, blank_neighbours)
        if cut and (cut[0] is not None or cut[1] is not None):
            a = np.array(im)
            paper = int(np.median(a[a > INK])) if (a > INK).any() else 255
            if cut[0] is not None:
                x = min(a.shape[1], int(cut[0] * self.scale)); a[:, :x] = paper; a[:, max(0, x - 2):x] = 90
            if cut[1] is not None:
                x = max(0, int(cut[1] * self.scale)); a[:, x:] = paper; a[:, x:x + 2] = 90
            im = Image.fromarray(a)
        return im

    def _system(self, k: int, blank_neighbours: bool = True) -> Image.Image:
        st = [self.lines(j) for j in range(len(self.staves))]
        h = st[k][0][4] - st[k][0][0]
        pad = int(0.6 * st[k][1])  # clear of the neighbours' own lines (a pixel or two off on a small image)
        top = st[k - 1][0][4] + pad if k else max(0, int(st[k][0][0] - 2.2 * h))
        bot = st[k + 1][0][0] - pad if k + 1 < len(st) else min(self.g.shape[0], int(st[k][0][4] + 2.6 * h))
        part = self.g[top:bot].copy()
        if blank_neighbours:
            paper = int(np.median(part[part > INK])) if (part > INK).any() else 255
            if k in self.owners:
                y0, y1, lab, up = self.owners[k]
                m = ndimage.binary_dilation(np.isin(lab, list(up)), iterations=2) if up else np.zeros(lab.shape, bool)
                part[max(0, y0 - top): y1 - top][m[max(0, top - y0):]] = paper
            if k + 1 in self.owners:
                y0, y1, lab, up = self.owners[k + 1]
                m = ndimage.binary_dilation((lab > 0) & ~np.isin(lab, list(up)), iterations=2)
                n = min(y1, bot) - y0
                part[y0 - top: y0 - top + n][m[:n]] = paper
        return Image.fromarray(part)

    def zoom(self, k: int, start: float, end: float, scale: float = 2.5, cut: tuple | None = None) -> Image.Image:
        """Part of system k alone, from start to end (0 = where the staff begins, 1 = the right edge), enlarged."""
        im = self.system(k, cut=cut)
        x0 = self.start(k) - 20
        w = im.width - x0
        a, b = max(0, int(x0 + w * min(start, end))), min(im.width, int(x0 + w * max(start, end)))
        part = im.crop((max(0, a - 15), 0, min(im.width, b + 15), im.height))
        return part.resize((max(1, int(part.width * scale)), max(1, int(part.height * scale))), Image.LANCZOS)

    def key_strip(self, k: int) -> Image.Image:
        x = self.start(k)
        ys, sp = self.lines(k, left=True)
        return self.im.crop((max(0, x - 10), max(0, ys[0] - 3 * sp), min(self.im.width, x + 15 * sp),
                             min(self.im.height, ys[0] + 7 * sp)))

    def describe(self) -> list[dict]:
        """Every staff, in the page image's own pixels (straightening undone only approximately: small angles)."""
        s = 1 / self.scale
        out = []
        for k in range(len(self.staves)):
            ys, sp = self.lines(k)
            out.append({"system_on_page": k + 1, "lines_y": [round(y * s) for y in ys], "line_spacing": round(sp * s, 1),
                        "staff_starts_x": round(self.start(k) * s), "top": round(ys[0] * s), "bottom": round(ys[4] * s)})
        return out


def png(im: Image.Image, max_width: int | None = None) -> bytes:
    if max_width and im.width > max_width:
        im = im.resize((max_width, max(1, round(im.height * max_width / im.width))))
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return buf.getvalue()
