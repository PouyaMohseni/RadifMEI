"""A score lined up with a recording of it, with nothing tuned: a statistical model whose settings are measured on
each recording.

The model (an explicit-duration hidden Markov model):
- States: each written note, in order, and "outside" (talking, silence, a pause), before, between and after notes.
- What a note sounds like: Basic Pitch's pitch salience folded into 36 pitch classes (a third of a semitone, so koron
  and sori are seen); each frame read as its strongest class with the network's confidence, silence with the rest,
  divided by how often each is said over the recording (a scaled likelihood). A note's distribution over pitch-class offsets from its written pitch, and its
  share of silence, are learned; so are the outside state's distribution, and how sure the pitch network is in each
  (in 0.05 steps): playing is heard with confidence, talking only faintly.
- How long a note lasts: lognormal, around its written beats times the performer's local seconds per beat: a
  smooth tempo curve over the score whose smoothness is chosen from the data (generalized cross-validation); the
  spread around it (the rubato) is learned, and grace notes have their own.
- Where a note starts: the onset networks (Basic Pitch's onsets and madmom's CNN, averaged); how strongly they fire
  at note starts against anywhere is learned (in 0.05 steps).
- Moves: the next note, a pause (outside) then the next note, or a jump (a passage left out) from the end of a
  phrase to the start of a later one or to the end; phrases are read from the score (a rest, or a note longer than
  both its neighbours); about one jump per piece is expected.
- The key: the shift where the score's pitch classes (by written length) best match the recording's.
The settings are learned by aligning (Viterbi), measuring everything again from the alignment, and repeating until
the alignment no longer changes.

Fixed structural choices, not tuned: the pitch resolution, the frame rate, one jump per piece expected, even odds of
starting with music or with talking, the starting guesses (replaced by what is learned), and the duration table cut
where the lognormal has less than one part in a million left.

notes: [{id, cents (MIDI x 100, koron -50), beats, grace, rest}] in score order.
"""
import math
import warnings

import numpy as np

warnings.filterwarnings("ignore")
SR_BP, HOP_BP = 22050, 256
HOP = 2  # frames: Basic Pitch's 86 per second, every second one (23 ms)
FPS = SR_BP / HOP_BP / HOP
NC = 36  # pitch classes: a third of a semitone
NS = NC + 1  # and silence
TAIL_Z = 4.75  # the duration table ends where the lognormal has less than one part in a million left
MAX_ITER = 12  # the alignment stops changing well before this; it only guards against a cycle


def _features(wav):
    """Per frame: P(pitch class or silence | sound), the onset activity, the loudness (dB)."""
    import librosa
    from basic_pitch import FilenameSuffix, build_icassp_2022_model_path
    from basic_pitch.inference import predict
    from madmom.features.onsets import CNNOnsetProcessor
    mo, _, bp_notes = predict(wav, build_icassp_2022_model_path(FilenameSuffix.onnx), melodia_trick=False)
    sal = mo["contour"][::HOP]  # 264 bins, a third of a semitone from MIDI 21
    T = len(sal)
    fold = np.zeros((T, NC))
    for b in range(sal.shape[1]):
        fold[:, b % NC] = np.maximum(fold[:, b % NC], sal[:, b])
    # the network's salience is per bin (harmonics and neighbours light up too), so a frame is read as: its strongest
    # pitch class, with the network's confidence; silence with the rest
    top = fold.max(axis=1)
    P = np.zeros((T, NS))
    P[np.arange(T), fold.argmax(axis=1)] = top
    P[:, NC] = 1.0 - top
    on_bp = mo["onset"].max(axis=1)[::HOP][:T]
    cnn = CNNOnsetProcessor()(wav)  # 100 per second
    tc = np.arange(len(cnn)) / 100.0
    on_cnn = np.interp(np.arange(T) / FPS, tc, cnn)
    onset = 0.5 * (on_bp + on_cnn)
    y, _ = librosa.load(wav, sr=SR_BP, mono=True)
    rms = librosa.feature.rms(y=y, frame_length=2 * HOP_BP * HOP, hop_length=HOP_BP * HOP)[0]
    db = librosa.amplitude_to_db(rms, ref=np.max)
    db = np.pad(db, (0, max(0, T - len(db))), constant_values=db.min())[:T]
    return P, onset, db, bp_notes


def _viterbi_impl(cumE, cls, EO, B, mu, sig, dmax, la_next, la_out, la_jump, l_stay, l_leave, l_start, lo, hi, pend, pstart):
    """cumE[c, t]: cumulative emission of class c up to frame t; cls[k]: note k's class; EO[t]: outside emission;
    B[t]: onset term at a start; mu, sig: log-seconds duration of note k; la_*: log transition probabilities.
    Returns note start and end frames (-1: not played) and whether each frame is outside."""
    N, T = len(cls), len(EO)
    NEG = -1e300
    Nend = np.full((T, N), NEG)
    NendD = np.zeros((T, N), np.int32)
    ready = np.full((T, N), NEG)
    rsrc = np.zeros((T, N), np.int8)  # 0 start, 1 next, 2 after outside, 3 jump
    rj = np.zeros((T, N), np.int32)
    O = np.full((T, N + 1), NEG)  # outside, before note k (k == N: after the last)
    osrc = np.zeros((T, N + 1), np.int8)  # 0 stay, 1 entered (from note k-1, or the start), 2 jumped in (k == N)
    oj = np.zeros((T, N + 1), np.int32)
    lfps = math.log(FPS)
    half_l2pi = 0.5 * math.log(2 * math.pi)
    for t in range(T):
        # ready to start note k at t
        if t == 0:
            ready[0, 0] = l_start + la_next  # music first, from the first note
            rsrc[0, 0] = 0
            for k in range(1, N):
                if pstart[k]:
                    ready[0, k] = l_start + la_jump
                    rsrc[0, k] = 0
        else:
            best, arg = NEG, 0
            for k in range(N):
                if k >= 2 and pend[k - 2] and Nend[t - 1, k - 2] > best:  # a jump leaves from the end of a phrase
                    best, arg = Nend[t - 1, k - 2], k - 2
                v, s, j = NEG, 0, 0
                if k >= 1 and Nend[t - 1, k - 1] + la_next > v:
                    v, s = Nend[t - 1, k - 1] + la_next, 1
                if O[t - 1, k] + l_leave > v:
                    v, s = O[t - 1, k] + l_leave, 2
                if pstart[k] and best + la_jump > v:  # and lands at the start of one
                    v, s, j = best + la_jump, 3, arg
                ready[t, k], rsrc[t, k], rj[t, k] = v, s, j
        # note k ends at t
        for k in range(N):
            c = cls[k]
            m, sg = mu[k], sig[k]
            vb, db = NEG, 0
            for d in range(1, min(dmax[k], t + 1) + 1):
                s0 = t - d + 1
                if s0 < lo[k] or s0 > hi[k]:  # where note k may start (everywhere, unless checking a given path)
                    continue
                r = ready[s0, k]
                if r <= NEG:
                    continue
                x = math.log(d) - lfps
                ld = -0.5 * ((x - m) / sg) ** 2 - x - math.log(sg) - half_l2pi - lfps
                v = r + cumE[c, t + 1] - cumE[c, s0] + ld + B[s0]
                if v > vb:
                    vb, db = v, d
            Nend[t, k], NendD[t, k] = vb, db
        # outside at t
        best, arg = NEG, 0
        for k in range(N + 1):
            v, s, j = NEG, 0, 0
            if t > 0 and O[t - 1, k] + l_stay > v:
                v, s = O[t - 1, k] + l_stay, 0
            if k == 0 and t == 0 and l_start > v:
                v, s = l_start, 1  # talking first
            if t > 0 and k >= 1:
                e = Nend[t - 1, k - 1] + (la_out if k < N else la_next)
                if e > v:
                    v, s = e, 1
            if k == N and t > 0:
                for jj in range(N - 1):
                    if pend[jj] and Nend[t - 1, jj] + la_jump > v:
                        v, s, j = Nend[t - 1, jj] + la_jump, 2, jj
            O[t, k], osrc[t, k], oj[t, k] = v + EO[t], s, j
    # the end: the last note just ended, the tail outside, or a jump to the end
    start = np.full(N, -1, np.int32)
    end = np.full(N, -1, np.int32)
    outside = np.zeros(T, np.bool_)
    t = T - 1
    state, k = 1, N  # 0 note, 1 outside
    bv = O[t, N]
    if Nend[t, N - 1] + la_next > bv:
        bv, state, k = Nend[t, N - 1] + la_next, 0, N - 1
    for jj in range(N - 1):
        if pend[jj] and Nend[t, jj] + la_jump > bv:
            bv, state, k = Nend[t, jj] + la_jump, 0, jj
    while t >= 0:
        if state == 1:
            outside[t] = True
            s = osrc[t, k]
            if s == 0:
                t -= 1
            elif s == 1:
                if k == 0:
                    break
                state, k, t = 0, k - 1, t - 1
            else:
                state, k, t = 0, oj[t, k], t - 1
        else:
            d = NendD[t, k]
            s0 = t - d + 1
            start[k], end[k] = s0, t
            s = rsrc[s0, k]
            if s == 0:
                break
            if s == 1:
                state, k, t = 0, k - 1, s0 - 1
            elif s == 2:
                state, t = 1, s0 - 1
            else:
                state, k, t = 0, rj[s0, k], s0 - 1
    return start, end, outside, bv


_VIT = None


def _viterbi(*a):
    global _VIT
    if _VIT is None:
        from numba import njit
        _VIT = njit(cache=True)(_viterbi_impl)
    return _VIT(*a)


class Model:
    """The learned settings, and their starting guesses."""

    def __init__(self, P, db, notes):
        self.prior = P.mean(axis=0) + 1e-9  # how often Basic Pitch says each class over the recording
        k = np.full(NC, 1.0)
        k[0], k[1], k[-1] = NC, NC / 3, NC / 3  # start: mostly the written class, some a third of a semitone off
        self.kernel = k / k.sum()
        self.note_sil = 0.3
        self.out = self.prior.copy()  # outside starts as "anything": neutral
        # how sure the pitch network is (its top salience) in 0.05 steps: playing is heard with confidence, talking and
        # noise only faintly (a voice is picked up at a fifth of the strength of a plucked string)
        self.cbin = np.clip(((1.0 - P[:, NC]) * 20).astype(int), 0, 19)
        h = _hist(self.cbin, 20)
        self.conf = [h, h]  # note, outside: equal at the start (neutral)
        self.dbin = np.clip(np.round(db - db.min()).astype(int), 0, None)  # loudness in 1 dB steps (about what is heard)
        h = _hist(self.dbin, self.dbin.max() + 1)
        self.loud = [h, h]
        beats = sum(float(n.get("beats") or 0.25) for n in notes if not n.get("grace"))
        self.spb = (len(db) / FPS) / max(beats, 0.25)  # seconds per beat: the score over the whole recording
        self.sig = 1.0
        self.on_lr = None  # learned: log P(onset activity | a note starts) / P(onset activity), in 0.05 steps
        self.lspb = None  # per note: log seconds per beat from the local tempo curve (None: the whole piece's)
        self.grace = (math.log(0.1), 1.0)
        n = max(1, len([x for x in notes if not x.get("rest")]))
        self.p_out = 1.0 / n
        self.p_jump = 1.0 / n  # one jump per piece expected (fixed)
        self.out_len = FPS  # frames per outside stretch, for its stay probability

    def note_dist(self, c):
        d = np.empty(NS)
        d[:NC] = (1 - self.note_sil) * np.roll(self.kernel, c)
        d[NC] = self.note_sil
        return d


def _obin(onset):
    return np.clip((onset * 20).astype(int), 0, 19)  # onset activity in 0.05 steps


def _hist(bins, n):
    """A learned distribution over 1 dB steps: counts from one each (Laplace)."""
    c = np.bincount(bins, minlength=n).astype(float)[:n] + 1.0
    return np.log(c / c.sum())


def _emissions(M, P, db):
    """Log emissions: per pitch class (and the rest/outside model) per frame."""
    W = P / M.prior  # scaled likelihood: P(class | sound) / P(class)
    En = np.log(np.stack([W @ M.note_dist(c) for c in range(NC)]) + 1e-300) + M.loud[0][M.dbin][None, :]
    Eo = np.log(W @ M.out + 1e-300) + M.loud[1][M.dbin]
    E = np.vstack([En, Eo[None, :]])  # class NC: a rest sounds like outside
    cumE = np.zeros((NC + 1, len(db) + 1))
    cumE[:, 1:] = np.cumsum(E, axis=1)
    return cumE, Eo


def _run(M, P, onset, db, notes, cls, lo=None, hi=None):
    cumE, Eo = _emissions(M, P, db)
    if M.on_lr is not None:
        B = M.on_lr[_obin(onset)]
    else:
        B = np.log(np.clip(onset, 1e-6, None) / (onset.mean() + 1e-9))
    lspb = M.lspb if M.lspb is not None else np.full(len(notes), math.log(M.spb))
    mu = np.array([M.grace[0] if n.get("grace") else math.log(float(n.get("beats") or 0.25)) + lspb[k]
                   for k, n in enumerate(notes)])
    sig = np.array([M.grace[1] if n.get("grace") else M.sig for n in notes])
    dmax = np.minimum(len(db), np.ceil(np.exp(mu + TAIL_Z * sig) * FPS)).astype(np.int32)
    dmax = np.maximum(dmax, 1)
    N = len(notes)
    la_jump = math.log(M.p_jump / (N + 1))
    la_out = math.log(M.p_out)
    la_next = math.log(max(1e-9, 1 - M.p_out - M.p_jump))
    l_stay = math.log(1 - 1.0 / max(M.out_len, 1.0 + 1e-6))
    l_leave = math.log(1.0 / max(M.out_len, 1.0 + 1e-6))
    T = len(db)
    lo = np.zeros(N, np.int64) if lo is None else lo
    hi = np.full(N, T, np.int64) if hi is None else hi
    pend = _phrase_ends(notes)
    pstart = np.zeros(N, np.bool_)
    pstart[0] = True
    pstart[1:] = pend[:-1]
    njump = int(pend[:-1].sum()) + 1  # where a jump can land: each phrase start, or the end
    la_jump = math.log(M.p_jump / max(njump, 1))
    return _viterbi(cumE, cls, Eo, B, mu, sig, dmax, la_next, la_out, la_jump, l_stay, l_leave, math.log(0.5), lo, hi,
                    pend, pstart)


def _phrase_ends(notes):
    """Where a phrase ends, read from the score: at a rest, before a rest, at the last note, or at a note longer than
    both its neighbours (a held note closing a figure)."""
    N = len(notes)
    b = [0.0 if n.get("grace") else float(n.get("beats") or 0.25) for n in notes]
    out = np.zeros(N, np.bool_)
    for k in range(N):
        if notes[k].get("rest") or k == N - 1 or notes[k + 1].get("rest"):
            out[k] = True
        elif 0 < k and b[k] > b[k - 1] and b[k] > b[k + 1]:
            out[k] = True
    return out


def _learn(M, P, db, onset, notes, cls, start, end, outside):
    """Everything measured again from an alignment (counts start from one each: Laplace)."""
    pos, acc = np.zeros(len(notes)), 0.0  # each note's place in the score, in beats
    for k, n in enumerate(notes):
        pos[k] = acc
        acc += 0.0 if n.get("grace") else float(n.get("beats") or 0.25)
    kc, sil, tot = np.ones(NC), 1.0, 2.0
    oc = np.ones(NS)
    W = P
    ln, lo = [], []
    durs, gdurs = [], []
    for k, n in enumerate(notes):
        if start[k] < 0:
            continue
        seg = W[start[k]:end[k] + 1]
        d = end[k] - start[k] + 1
        if n.get("rest"):
            oc += seg.sum(axis=0)
        else:
            c = cls[k]
            kc += np.roll(seg[:, :NC].sum(axis=0), -c)
            sil += seg[:, NC].sum()
            tot += seg.sum()
        if n.get("grace"):
            gdurs.append(math.log(d / FPS))
        else:
            durs.append((pos[k], math.log(d / FPS) - math.log(float(n.get("beats") or 0.25))))
    oc += W[outside].sum(axis=0)
    M.kernel = kc / kc.sum()
    M.note_sil = sil / tot
    M.out = oc / oc.sum() / M.prior * M.prior  # a distribution over the 37 symbols
    M.out = M.out / M.out.sum()
    note_frames = np.zeros(len(db), bool)
    for k, n in enumerate(notes):
        if start[k] >= 0 and not n.get("rest"):
            note_frames[start[k]:end[k] + 1] = True
    M.conf = [_hist(M.cbin[note_frames], 20), _hist(M.cbin[outside], 20)]
    nb = M.dbin.max() + 1
    M.loud = [_hist(M.dbin[note_frames], nb), _hist(M.dbin[outside], nb)]
    ob = _obin(onset)
    starts = np.array([start[k] for k in range(len(notes)) if start[k] >= 0 and not notes[k].get("rest")], int)
    if len(starts):
        M.on_lr = _hist(ob[starts], 20) - _hist(ob, 20)
    if len(durs) >= 2:
        x = np.array([a for a, _ in durs]); y = np.array([b for _, b in durs])
        med = float(np.median(y))
        M.spb = math.exp(med)
        fit = np.full(len(y), med)
        M.lspb = np.full(len(notes), med)
        # the local tempo: a smooth curve over the score, its smoothness chosen from the data (generalized
        # cross-validation); what is left around it is the rubato
        xs, idx = np.unique(x, return_index=True)
        if len(xs) >= 5:
            from scipy.interpolate import make_smoothing_spline
            try:
                f = make_smoothing_spline(xs, y[idx])
                fit = f(x)
                M.lspb = f(np.clip(pos, xs[0], xs[-1]))
            except Exception:
                pass
        r = y - fit
        M.sig = max(1.4826 * float(np.median(np.abs(r - np.median(r)))), 1.0 / FPS)
    if len(gdurs) >= 2:
        med = float(np.median(gdurs))
        M.grace = (med, max(1.4826 * float(np.median(np.abs(np.array(gdurs) - med))), 1.0 / FPS))
    played = [k for k in range(len(notes)) if start[k] >= 0]
    pauses = sum(1 for a, b in zip(played, played[1:]) if outside[end[a] + 1:start[b]].any())
    M.p_out = (pauses + 1) / (len(played) + 1)
    runs, prev = [], False
    for o in outside:
        if o and not prev:
            runs.append(0)
        if o:
            runs[-1] += 1
        prev = o
    M.out_len = (sum(runs) + FPS) / (len(runs) + 1)


def align(path, notes, start=0.0, end=None):
    """{note id: seconds in the original file}, the transposition found (cents), the length read, onsets found."""
    import soundfile as sf
    from onsets_vote import to_wav
    wav = to_wav(path, start, end)
    dur = sf.info(wav).duration
    if not notes:
        return {}, 0, dur, 0
    P, onset, db, _ = _features(wav)
    base = np.array([int(round((float(n.get("cents") or 0) - 2100) / (100 / 3))) for n in notes])
    rest = np.array([bool(n.get("rest")) for n in notes])
    # the key: the shift where the score's pitch classes (by written length) best match the recording's (by the
    # network's confidence)
    hs = np.zeros(NC)
    for b, n in zip(base, notes):
        if not n.get("rest"):
            hs[b % NC] += 0.12 if n.get("grace") else float(n.get("beats") or 0.25)
    ha = P[:, :NC].sum(axis=0)
    s = int(np.argmax([np.dot(ha, np.roll(hs, j)) for j in range(NC)]))
    cls = np.where(rest, NC, (base + s) % NC).astype(np.int64)
    M = Model(P, db, notes)
    st, en, out, _ = _run(M, P, onset, db, notes, cls)
    for _ in range(MAX_ITER):
        _learn(M, P, db, onset, notes, cls, st, en, out)
        st2, en2, out2, _ = _run(M, P, onset, db, notes, cls)
        same = np.array_equal(st2, st) and np.array_equal(en2, en)
        st, en, out = st2, en2, out2
        if same:
            break
    off = float(start or 0)
    times = {n["id"]: round(st[k] / FPS + off, 3) for k, n in enumerate(notes) if st[k] >= 0 and not n.get("rest")}
    shift = s * 100 / 3
    shift = shift - 1200 if shift >= 600 else shift
    return times, round(shift), dur, int((np.diff(np.sign(np.diff(onset))) < 0).sum())
