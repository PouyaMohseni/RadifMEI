"""A score lined up with a recording of it, in whatever key it is played: each note's time in the recording.

Pitch from Basic Pitch (its salience at a third of a semitone, so quarter tones are seen). The key: the score's pitch
classes laid on the recording's in 33-cent steps, the four best fits tried, the one whose whole melody lines up best
kept. Then the recording's melody line against the score's (dynamic time warping over the whole range: the range is the
piece), the recording's notes matched to the score's in order near those times (riz
strokes and added ornaments are gaps), and each note onto the nearest onset of the three-method vote.

On tar renderings of seven encoded pieces in other keys (free rhythm, riz, grace notes, added ornaments), the median
note landed 13 ms from its true onset and 75% within 100 ms. A phrase repeated that the score writes once is not
handled yet.

notes: [{id, cents (MIDI x 100, koron -50), beats, grace, rest}] in score order.
"""
import warnings

import numpy as np

warnings.filterwarnings("ignore")
B0, BW, HOP = 2100, 100 / 3, 2
FPS = 22050 / 256 / HOP


def _analyse(wav):
    from basic_pitch import FilenameSuffix, build_icassp_2022_model_path
    from basic_pitch.inference import predict
    mo, _, notes = predict(wav, build_icassp_2022_model_path(FilenameSuffix.onnx), onset_threshold=0.5, frame_threshold=0.3,
                           minimum_note_length=40, melodia_trick=False)
    sal = mo["contour"][::HOP]
    f0 = np.where(sal.max(axis=1) > 0.3, B0 + sal.argmax(axis=1) * BW, np.nan)
    return f0, sorted((s, B0 + (p - 21) * 100) for s, e, p, a, _ in notes), notes


def _score_frames(notes, n):
    lens = [(0.12 if n_.get("grace") else float(n_.get("beats") or 0.25)) for n_ in notes]
    total = sum(lens) or 1.0
    pc, first, t = np.full(n, np.nan), {}, 0.0
    for n_, ln in zip(notes, lens):
        a = int(t / total * n)
        b = max(a + 1, int((t + ln) / total * n))
        if not n_.get("rest"):
            pc[a:b] = n_["cents"]
            first.setdefault(n_["id"], a)
        t += ln
    return pc, first


def _shifts(f0, pc, k=4):
    hist = lambda v: np.bincount((((v[~np.isnan(v)] - B0) / BW).round().astype(int)) % 36, minlength=36).astype(float)
    ha, hs = hist(f0), hist(pc)
    ha, hs = ha / (ha.sum() or 1), hs / (hs.sum() or 1)
    sc = np.array([np.dot(ha, np.roll(hs, j)) for j in range(36)])
    return [(j * BW if j <= 18 else (j - 36) * BW) for j in np.argsort(-sc)[:k]]


def _pitch_path(f0, notes):
    import librosa
    # the range is the piece: the whole score spread over the whole recording (the score at the recording's length)
    pc, first = _score_frames(notes, len(f0))
    a, best = f0[:, None], None
    for sh in _shifts(f0, pc):
        s = (pc + sh)[None, :]
        C = np.abs((a - s + 600) % 1200 - 600) / 600.0
        C = np.where(np.isnan(a) & np.isnan(s), 0.0, np.where(np.isnan(a) | np.isnan(s), 0.6, C))
        D, wp = librosa.sequence.dtw(C=C, backtrack=True)
        cost = C[wp[:, 0], wp[:, 1]].mean()
        if best is None or cost < best[0]:
            best = (cost, wp, sh)
    _, wp, sh = best
    s2a = {}
    for i, j in sorted(wp.tolist()):
        s2a.setdefault(j, i)
    js = np.array(sorted(s2a))
    times = {}
    for nid, j in first.items():
        k = js[min(np.searchsorted(js, j), len(js) - 1)]
        times[nid] = s2a[k] / FPS
    return times, sh


def _match_notes(ev, notes, rough, sh, band=1.5):
    sc = [n for n in notes if not n.get("rest") and n["id"] in rough]
    m, k = len(sc), len(ev)
    if not m or not k:
        return dict(rough)
    GS, GE = -1.0, -0.15
    D = np.full((m + 1, k + 1), -1e9)
    D[0, :] = np.arange(k + 1) * GE
    D[:, 0] = np.arange(m + 1) * GS
    F = np.zeros((m + 1, k + 1), np.int8)
    for i in range(1, m + 1):
        ti, ci = rough[sc[i - 1]["id"]], sc[i - 1]["cents"] + sh
        for j in range(1, k + 1):
            tj, cj = ev[j - 1]
            best, f = -1e9, 0
            if abs(tj - ti) <= band:
                d = abs((cj - ci + 600) % 1200 - 600)
                best = D[i - 1, j - 1] + (2.0 if d <= 60 else 0.5 if d <= 110 else -1.0) - 0.3 * abs(tj - ti)
            if D[i - 1, j] + GS > best:
                best, f = D[i - 1, j] + GS, 1
            if D[i, j - 1] + GE > best:
                best, f = D[i, j - 1] + GE, 2
            D[i, j], F[i, j] = best, f
    out, i, j = {}, m, k
    while i > 0 and j > 0:
        if F[i, j] == 0:
            out[sc[i - 1]["id"]] = ev[j - 1][0]; i -= 1; j -= 1
        elif F[i, j] == 1:
            i -= 1
        else:
            j -= 1
    return out


def _in_order(notes, matched, rough):
    """Every note a time, never earlier than the note before it in the score: a matched note keeps its time, an
    unmatched one goes between its matched neighbours in proportion to its place in the score (the rough time when it
    has a neighbour on one side only)."""
    seq = [n["id"] for n in notes if not n.get("rest") and n["id"] in rough]
    pos, acc = {}, 0.0
    for n in notes:  # each note's place in the score, in quarter notes
        if not n.get("rest") and n["id"] in rough:
            pos[n["id"]] = acc
        acc += 0.12 if n.get("grace") else float(n.get("beats") or 0.25)
    out, known = {}, [i for i, nid in enumerate(seq) if nid in matched]
    for i, nid in enumerate(seq):
        if nid in matched:
            out[nid] = matched[nid]
            continue
        lo = max((k for k in known if k < i), default=None)
        hi = min((k for k in known if k > i), default=None)
        if lo is not None and hi is not None:
            a, b = seq[lo], seq[hi]
            f = (pos[nid] - pos[a]) / ((pos[b] - pos[a]) or 1)
            out[nid] = matched[a] + f * (matched[b] - matched[a])
        else:
            out[nid] = rough[nid]
    last = -1e9
    for nid in seq:  # forward only
        if out[nid] < last + 0.01:
            out[nid] = last + 0.01
        last = out[nid]
    return out, seq


def _snap(times, seq, onsets, win=0.12):
    """Each note onto the nearest onset within win, in score order, never before the note before it."""
    on = np.array(sorted(onsets))
    out, last = {}, -1.0
    for nid in seq:
        t = times[nid]
        k = np.searchsorted(on, t)
        cand = [on[i] for i in (k - 1, k) if 0 <= i < len(on) and abs(on[i] - t) <= win and on[i] > last + 0.005]
        v = float(min(cand, key=lambda o: abs(o - t))) if cand else max(float(t), last + 0.01)
        out[nid] = v
        last = v
    return out


def align(path, notes, start=0.0, end=None):
    """{note id: seconds in the original file}, the transposition found (cents), the length read."""
    import soundfile as sf
    from onsets_vote import find_onsets, to_wav
    wav = to_wav(path, start, end)
    dur = sf.info(wav).duration
    f0, ev, bp = _analyse(wav)
    rough, sh = _pitch_path(f0, notes)
    onsets, _, _ = find_onsets(wav, bp_notes=bp)  # Basic Pitch once, for both
    ordered, seq = _in_order(notes, _match_notes(ev, notes, rough, sh), rough)
    times = _snap(ordered, seq, onsets)
    off = float(start or 0)
    return {k: round(v + off, 3) for k, v in times.items()}, round(float(sh)), dur, len(onsets)
