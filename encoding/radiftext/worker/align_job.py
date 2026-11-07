"""A score lined up with a recording of it, in whatever key it is played: each note's time in the recording.

Pitch from Basic Pitch (its salience at a third of a semitone, so quarter tones are seen). The key: the score's pitch
classes laid on the recording's in 33-cent steps, the four best fits tried, the one whose whole melody lines up best
kept. Then the recording's melody line against the score's (dynamic time warping, open at both ends of the score, since
a recording may hold only part of it), the recording's notes matched to the score's in order near those times (riz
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
    # the whole written piece is found inside the recording (which may hold more: what comes before and after);
    # the score at a written pace (80 to the quarter), no longer than the recording
    beats = sum((0.12 if n.get("grace") else float(n.get("beats") or 0.25)) for n in notes)
    pc, first = _score_frames(notes, max(20, min(int(beats * 0.75 * FPS), len(f0) - 1)))
    a, best = f0[:, None], None
    for sh in _shifts(f0, pc):
        s = (pc + sh)[None, :]
        C = np.abs((a - s + 600) % 1200 - 600) / 600.0
        C = np.where(np.isnan(a) & np.isnan(s), 0.0, np.where(np.isnan(a) | np.isnan(s), 0.6, C))
        # score frames into the recording; a step through the recording alone costs less, or squeezing the whole score
        # into a short stretch (fewer steps) would look cheapest
        D, wp = librosa.sequence.dtw(C=C.T, subseq=True, backtrack=True, step_sizes_sigma=np.array([[1, 1], [0, 1], [1, 0]]),
                                     weights_mul=np.array([1.0, 0.35, 1.0]))
        wp = wp[:, ::-1]  # (recording frame, score frame)
        # and the recording as the piece from end to end: whichever lines the melody up better is kept
        D2, wp2 = librosa.sequence.dtw(C=C, backtrack=True)
        for w in (wp, wp2):
            cost = C[w[:, 0], w[:, 1]].mean()
            if best is None or cost < best[0]:
                best = (cost, w, sh)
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
    for n in sc:
        out.setdefault(n["id"], rough[n["id"]])
    return out


def _snap(times, onsets, win=0.12):
    on = np.array(sorted(onsets))
    out, last = {}, -1.0
    for nid, t in sorted(times.items(), key=lambda kv: kv[1]):
        k = np.searchsorted(on, t)
        cand = [on[i] for i in (k - 1, k) if 0 <= i < len(on) and abs(on[i] - t) <= win and on[i] > last]
        v = float(min(cand, key=lambda o: abs(o - t))) if cand else float(t)
        out[nid] = v
        last = max(last, v)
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
    times = _snap(_match_notes(ev, notes, rough, sh), onsets)
    off = float(start or 0)
    return {k: round(v + off, 3) for k, v in times.items()}, round(float(sh)), dur, len(onsets)
