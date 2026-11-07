"""A score lined up with a recording of it, in whatever key it is played: each note's time in the recording.

1. Pitch from Basic Pitch (its salience at a third of a semitone, so quarter tones are seen); where the recording is
   music (loud for most of 2 s, so talking and silence are not), widened by a second at each edge.
2. The key: the score's pitch classes laid on the recording's in 33-cent steps, the four best tried.
3. A first pass over frames: the score's pitch line against the recording's, warping with frames left unmatched
   (talking), the score allowed to jump forward, and a free start and end.
4. The note stage: the onsets inside music (three-method vote) are the candidates, each with the pitch heard just
   after it. The notes go onto them in order (a note not found, an onset left over, a jump forward over a passage,
   each with its cost), near the first pass; then the refinement: notes not found between two found ones take the
   onsets between them (Basic Pitch's own note starts where the vote has none), the opening and closing notes take
   the onsets just before / after; then once more with the search narrowed.
5. A passage the performer left out: every passage of six or more notes is tried, and one is kept only when the score
   per written note rises clearly and the pace across the join is steadier with it (left in, an unplayed passage has
   to be squeezed into the time of what follows). Notes in it, and notes with no onset to take, get no time.

On three hand-synced recordings (tar, Borumand: Shur and Segah; santur, Javaheri: Shur with talking and a passage
left out): 100%, 100% and 89% of the hand marks within 1 s.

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
    f0 = np.where(sal.max(axis=1) > VOICED, B0 + sal.argmax(axis=1) * BW, np.nan)
    global _MUSIC
    _MUSIC = _music(wav, len(f0))
    return f0, sorted((s, B0 + (p - 21) * 100) for s, e, p, a, _ in notes), notes


VOICED = 0.3  # salience for a frame to have a pitch
LOUD_DB = -40.0  # louder than this (against the loudest part) is playing; the music is where most of 2 s is
_MUSIC = None


def _music(wav, n):
    """Where the recording is music, not talking or silence: most of the 2 s around louder than LOUD_DB. Pitch alone
    does not tell (a long held note fades out of the pitch tracker but is still heard)."""
    import librosa
    y, sr = librosa.load(wav, sr=22050, mono=True)
    db = librosa.amplitude_to_db(librosa.feature.rms(y=y, frame_length=2048, hop_length=256 * HOP)[0], ref=np.max)
    db = np.resize(db, n) if len(db) >= n else np.pad(db, (0, n - len(db)), constant_values=-80)
    k = max(1, int(FPS))
    core = np.convolve((db > LOUD_DB).astype(float), np.ones(2 * k + 1) / (2 * k + 1), mode="same") >= 0.6
    # the window blurs the edges: a piece's first and last notes sit within a second of where the test turns
    return np.convolve(core.astype(float), np.ones(2 * k + 1), mode="same") > 0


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


GAP_AUDIO = 0.35  # a recording frame left unmatched (talking, something the score does not have)
QUIET = 0.15  # a frame with no clear pitch during a written note (a plucked note fading): cheaper than unmatched
JUMP = 40.0  # skipping forward in the score (a passage not played)
END_JUMP = 45.0  # leaving out the end of the score
OCTAVE = 0.0  # a sound in the right pitch class but another octave (the register tells repeated passages apart)


def _dp(C, ga, jp):
    n, m = C.shape
    D = np.full((n, m), 1e18)
    F = np.zeros((n, m), np.int8)  # 0 diagonal, 1 recording advances (matched), 2 score advances, 3 recording frame unmatched, 4 jump
    J = np.zeros((n, m), np.int32)
    D[0, 0] = C[0, 0]
    for j in range(1, m):
        D[0, j] = D[0, j - 1] + C[0, j]; F[0, j] = 2
    for i in range(1, n):
        # the score may begin here: every recording frame before it left unmatched (5)
        c0 = C[i, 0]
        if i * ga + c0 < D[i - 1, 0] + min(c0, ga):
            D[i, 0], F[i, 0] = i * ga + c0, 5
        else:
            D[i, 0], F[i, 0] = D[i - 1, 0] + min(c0, ga), (1 if c0 <= ga else 3)
        best_prev, arg = 1e18, 0  # the best of row i-1 up to j-2, for a jump
        for j in range(1, m):
            if j >= 2 and D[i - 1, j - 2] < best_prev:
                best_prev, arg = D[i - 1, j - 2], j - 2
            c = C[i, j]
            v, f, a = D[i - 1, j] + min(c, ga), (1 if c <= ga else 3), 0
            if j > 0 and D[i - 1, j - 1] + c < v:
                v, f = D[i - 1, j - 1] + c, 0
            if j > 0 and D[i, j - 1] + c < v:
                v, f = D[i, j - 1] + c, 2
            if j >= 2 and best_prev + jp + c < v:
                v, f, a = best_prev + jp + c, 4, arg
            D[i, j], F[i, j], J[i, j] = v, f, a
    return D, F, J


_DP = None


def _skip_dtw(C, gap_audio=None, jump=None, end_jump=None):
    """Warping with two more moves: a recording frame may stay unmatched (gap_audio), and the score may jump forward
    over frames not played (jump). Returns the path as (recording frame, score frame) pairs, matched frames only, and
    the score frames jumped over."""

    global _DP
    gap_audio = GAP_AUDIO if gap_audio is None else gap_audio
    jump = JUMP if jump is None else jump
    end_jump = END_JUMP if end_jump is None else end_jump
    if _DP is None:
        from numba import njit
        _DP = njit(cache=True)(_dp)
    D, F, J = _DP(np.ascontiguousarray(C, dtype=np.float64), gap_audio, jump)
    n, m = C.shape
    # the end: the last recording frame, anywhere near the end of the score (a skipped ending is a jump)
    ends = D[n - 1] + np.where(np.arange(m) < m - 1, end_jump, 0.0)
    i, j = n - 1, int(np.argmin(ends))
    total = float(ends[j])
    skipped = set(range(j + 1, m))
    path = []
    while i > 0 or j > 0:
        f = F[i, j]
        if f != 3:
            path.append((i, j))
        if f == 5:  # the score began here
            break
        if f == 0:
            i, j = i - 1, j - 1
        elif f in (1, 3):
            i -= 1
        elif f == 2:
            j -= 1
        else:
            a = int(J[i, j]); skipped.update(range(a + 1, j)); i, j = i - 1, a
        if i == 0 and j > 0:
            while j > 0:
                path.append((0, j)); j -= 1
    if i == 0 and j == 0 and C[0, 0] <= gap_audio:
        path.append((0, 0))
    return np.array(path[::-1]), skipped, total


def _pitch_path(f0, notes):
    import librosa
    # the range is the piece: the whole score spread over the whole recording (the score at the recording's length)
    beats = sum((0.12 if n.get("grace") else float(n.get("beats") or 0.25)) for n in notes)
    pc, first = _score_frames(notes, max(50, min(int(beats * 0.75 * FPS), 3 * len(f0))))
    a, best = f0[:, None], None
    # inside music (most of the 2 s around has a clear pitch) a frame without one is a note fading; elsewhere (talking,
    # silence) it is better left unmatched
    music = _MUSIC if _MUSIC is not None and len(_MUSIC) == len(f0) else np.ones(len(f0), bool)
    quiet = np.where(music, QUIET, 0.6)
    for sh in _shifts(f0, pc):
        # the octave the piece is played in, against the written one
        oc = 1200 * round(float(np.nanmedian(f0) - np.nanmedian(pc + sh)) / 1200) if np.any(~np.isnan(f0)) else 0
        s = (pc + sh + oc)[None, :]
        C = np.abs((a - s + 600) % 1200 - 600) / 600.0
        if OCTAVE:
            C = C + OCTAVE * np.minimum(1.0, np.abs(np.round((a - s) / 1200.0)))
        C = np.where(np.isnan(a) & np.isnan(s), 0.0, np.where(np.isnan(a), quiet[:, None], np.where(np.isnan(s), 0.6, C)))
        wp, skipped, cost = _skip_dtw(C)  # the whole alignment's cost decides the key
        if best is None or cost < best[0]:
            best = (cost, wp, sh, skipped)
    _, wp, sh, skipped = best
    s2a = {}
    for i, j in sorted(wp.tolist()):
        s2a.setdefault(j, i)
    js = np.array(sorted(s2a))
    times = {}
    for nid, j in first.items():
        if j in skipped and (j + 1 in skipped or j + 1 >= len(pc)):  # a note in a passage not played: no time
            continue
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



# ---- notes onto onsets: candidates, jumps, refinement ----
N_MATCH, N_NEAR, N_FAR, N_UNKNOWN = 2.0, 0.5, -1.0, 0.3  # a note on an onset of its pitch class, a semitone off, wrong, unheard
N_SKIP = -0.6  # a written note not found (played too softly, merged into a riz)
N_EXTRA = -0.15  # an onset no note takes (riz strokes, ornaments)
N_JUMP = -4.0  # jumping forward over a written passage: taken only when what follows matches better by more than this
N_TEMPO = 0.0  # a note's pace (onset to next onset, against its written length) away from the piece's, per unit of log ratio
N_TEMPO_CAP = 1.5
N_TIME = 0.4  # per second away from where the first pass put the note
N_TIME_CAP = 3.0


def _events(onsets, f0, music):
    """The candidates: each onset inside music, with the pitch heard just after it (None when there is none)."""
    out = []
    for t in onsets:
        i = int(t * FPS)
        if i >= len(f0) or not music[min(i, len(music) - 1)]:
            continue
        seg = f0[i + 1:i + max(3, int(0.15 * FPS))]
        seg = seg[~np.isnan(seg)]
        out.append((float(t), float(np.median(seg)) if len(seg) else None))
    return out


def _note_dp(notes, ev, prior, sh, band, far=None, rate=None):
    """Score notes onto onset candidates in order. Moves: a note on an onset, a note not found, an onset left over,
    and a jump forward over two or more written notes. Returns {note id: onset time}."""
    sc = [n for n in notes if not n.get("rest")]
    m, k = len(sc), len(ev)
    _note_dp.value = 0.0
    if not m or not k:
        return {}
    NEG = -1e9
    D = np.full((m + 1, k + 1), NEG)
    F = np.zeros((m + 1, k + 1), np.int8)
    J = np.zeros((m + 1, k + 1), np.int32)
    D[0, :] = np.arange(k + 1) * N_EXTRA * 0.3  # onsets before the first note: cheap (a prelude, tuning)
    D[1:, 0] = np.arange(1, m + 1) * N_SKIP
    best_up = np.full(k + 1, NEG)  # per column: the best D[i', j] for i' <= i - 2 (for a jump), and its row
    arg_up = np.zeros(k + 1, np.int32)
    lens = [0.12 if n.get("grace") else float(n.get("beats") or 0.25) for n in sc]
    lr = np.log(rate) if rate else None

    def tempo(pi, pj, j):  # the note before (score index pi, onset pj) to this onset: its pace against the piece's
        if lr is None or pi < 1 or pj < 1 or F[pi, pj] not in (0, 3):
            return 0.0
        dt = ev[j - 1][0] - ev[pj - 1][0]
        return N_TEMPO * min(N_TEMPO_CAP, abs(np.log(max(dt, 0.02) / lens[pi - 1]) - lr))
    for i in range(1, m + 1):
        if i >= 2:
            better = D[i - 2] > best_up
            best_up = np.where(better, D[i - 2], best_up)
            arg_up = np.where(better, i - 2, arg_up)
        n = sc[i - 1]
        ci, ti = n["cents"] + sh, prior.get(n["id"])
        for j in range(1, k + 1):
            tj, cj = ev[j - 1]
            v, f, a = D[i - 1, j] + N_SKIP, 1, 0
            if D[i, j - 1] + N_EXTRA > v:
                v, f = D[i, j - 1] + N_EXTRA, 2
            if ti is None or abs(tj - ti) <= band:
                if cj is None:
                    g = N_UNKNOWN
                else:
                    d = abs((cj - ci + 600) % 1200 - 600)
                    g = N_MATCH if d <= 60 else N_NEAR if d <= 110 else (N_FAR if far is None else far)
                g -= min(N_TIME_CAP, N_TIME * abs(tj - ti)) if ti is not None else 0
                vd = D[i - 1, j - 1] + g - tempo(i - 1, j - 1, j)
                if vd > v:
                    v, f = vd, 0
                if i >= 2:  # a jump: the notes between were not played
                    au = int(arg_up[j - 1])
                    vj = best_up[j - 1] + N_JUMP + g - tempo(au, j - 1, j)
                    if vj > v:
                        v, f, a = vj, 3, au
            D[i, j], F[i, j], J[i, j] = v, f, a
    # the end: anywhere, the rest of the score left out at the price of a jump (or note by note when cheaper)
    ends = [(D[i, k] + max(N_JUMP, N_SKIP * (m - i)) if i < m else D[m, k], i) for i in range(m + 1)]
    val, i = max(ends)
    _note_dp.value = float(val)
    out, j = {}, k
    while i > 0 and j > 0:
        f = F[i, j]
        if f == 0:
            out[sc[i - 1]["id"]] = ev[j - 1][0]; i -= 1; j -= 1
        elif f == 3:
            out[sc[i - 1]["id"]] = ev[j - 1][0]; i, j = int(J[i, j]), j - 1
        elif f == 1:
            i -= 1
        else:
            j -= 1
    return out


def _fill(notes, matched, ev, skipped):
    """Refinement: a note not found, between two found ones, takes one of the onsets between them in order (by pitch
    where it can); with no onset there it goes between its neighbours in proportion to the written lengths. Notes in a
    passage jumped over, and notes before the first or after the last found note, get no time."""
    seq = [n for n in notes if not n.get("rest")]
    ids = [n["id"] for n in seq]
    pos, acc = {}, 0.0
    for n in notes:
        if not n.get("rest"):
            pos[n["id"]] = acc
        acc += 0.12 if n.get("grace") else float(n.get("beats") or 0.25)
    out = dict(matched)
    known = [i for i, nid in enumerate(ids) if nid in matched]
    for a, b in zip(known, known[1:]):
        gap = [ids[x] for x in range(a + 1, b) if ids[x] not in skipped]
        if not gap:
            continue
        ta, tb = matched[ids[a]], matched[ids[b]]
        cand = [e for e in _with_extra(ev) if ta + 0.005 < e[0] < tb - 0.005]
        # the onsets between, given to the notes between in order: a small alignment by pitch
        if cand:
            sub = _note_dp([n for n in seq if n["id"] in gap], cand, {}, SH_FILL[0], 1e9, far=FILL_FAR)
        else:
            sub = {}
        for nid in gap:
            if nid in sub:
                out[nid] = sub[nid]
        # what is still without a time: in proportion between its timed neighbours
        for nid in gap:
            if nid in out:
                continue
            lo = max((x for x in ids[a:b] if x in out and pos[x] < pos[nid]), key=lambda x: pos[x])
            hi = min((x for x in ids[a + 1:b + 1] if x in out and pos[x] > pos[nid]), key=lambda x: pos[x])
            f = (pos[nid] - pos[lo]) / ((pos[hi] - pos[lo]) or 1)
            out[nid] = out[lo] + f * (out[hi] - out[lo])
    # the notes before the first found one and after the last: the onsets just before / after (within EDGE_S), by pitch
    if known:
        a, b = known[0], known[-1]
        head = [n for n in seq[:a] if n["id"] not in skipped]
        tail = [n for n in seq[b + 1:] if n["id"] not in skipped]
        t0, t1 = matched[ids[a]], matched[ids[b]]
        ev = _with_extra(ev)
        if head:
            cand = [e for e in ev if t0 - EDGE_S <= e[0] < t0 - 0.005]
            out.update(_note_dp_end(head, cand, from_end=True))
        if tail:
            cand = [e for e in ev if t1 + 0.005 < e[0] <= t1 + EDGE_S]
            out.update(_note_dp_end(tail, cand, from_end=False))
    last = -1e9
    for nid in ids:
        if nid in out:
            out[nid] = max(out[nid], last + 0.01)
            last = out[nid]
    return out


def _jumped(notes, matched):
    """The notes inside a passage the note alignment jumped over (two or more in a row not found)."""
    ids = [n["id"] for n in notes if not n.get("rest")]
    known = [i for i, nid in enumerate(ids) if nid in matched]
    out = set()
    for a, b in zip(known, known[1:]):
        if b - a - 1 >= JUMP_MIN:
            out.update(ids[a + 1:b])
    return out


FILL_FAR = -0.3  # in the refinement the order already fixes a note between its neighbours: a wrong pitch reading costs less
SH_FILL = [0.0]  # the key, for the refinement
_EXTRA = []  # Basic Pitch's own note starts inside music: candidates for the refinement where the vote found no onset


def _with_extra(ev):
    """The vote's onsets, and Basic Pitch's note starts more than 50 ms from any of them."""
    if not _EXTRA:
        return ev
    on = np.array([e[0] for e in ev]) if ev else np.array([])
    add = [e for e in _EXTRA if not len(on) or np.min(np.abs(on - e[0])) > 0.05]
    return sorted(ev + add, key=lambda e: e[0])


EDGE_S = 4.0  # how far before the first found note (after the last) the opening (closing) notes are looked for


def _note_dp_end(part, cand, from_end):
    """The opening notes onto the onsets before the first found note, kept next to it (the closing ones likewise after
    the last): the order is reversed so the alignment is anchored at the found note."""
    if not part or not cand:
        return {}
    if from_end:
        rp = [dict(n, id=n["id"]) for n in reversed(part)]
        rc = [(-t, c) for t, c in reversed(cand)]
        got = _note_dp(rp, rc, {}, SH_FILL[0], 1e9, far=FILL_FAR)
        return {k: -v for k, v in got.items()}
    return _note_dp(part, cand, {}, SH_FILL[0], 1e9, far=FILL_FAR)


JUMP_MIN = 6  # this many written notes in a row not found, with no onset to give them, is a passage not played


def refine(notes, f0, onsets, rough, sh, bp_events=None):
    """The note stage: the onsets inside music are the candidates; the notes go onto them in order with jumps (a wide
    search around the first pass), then the notes left between found ones take the onsets between, then once more with
    the search narrowed around that result."""
    music = _MUSIC if _MUSIC is not None and len(_MUSIC) == len(f0) else np.ones(len(f0), bool)
    ev = _events(onsets, f0, music)
    global _EXTRA
    _EXTRA = [(float(t), float(c)) for t, c in (bp_events or []) if int(t * FPS) < len(music) and music[int(t * FPS)]]
    times = refine_ev(notes, ev, rough, sh)
    skip = _skipped_passage(notes, ev, rough, sh, times)
    if skip:
        times = skip[1]
    refine.skipped = skip[0] if skip else None
    return times


SKIP_MIN = 6  # a passage left out is at least this many written notes, and leaves at least this many after it
SKIP_GAIN = 0.09  # it must raise the score per written note by this much (set on the three hand-synced recordings)
SKIP_PACE_W = 12  # notes either side of the join whose pace is compared


def _shifted(rough, ids, a, b):
    """The first pass with the passage ids[a:b] taken out: the notes after it moved back by the time it was given."""
    ta = next((rough[k] for k in ids[a:] if k in rough), None)
    tb = next((rough[k] for k in ids[b:] if k in rough), None)
    if ta is None or tb is None:
        return None
    gone = set(ids[a:b])
    return {k: (rough[k] - (tb - ta) if i >= b else rough[k]) for i, k in enumerate(ids) if k not in gone and k in rough}


def _pace(notes, t, part):
    sc = [n for n in notes if not n.get("rest") and n["id"] in part and n["id"] in t]
    r = [(t[b["id"]] - t[a["id"]]) / (0.12 if a.get("grace") else float(a.get("beats") or 0.25))
         for a, b in zip(sc, sc[1:]) if t[b["id"]] > t[a["id"]]]
    return float(np.median(r)) if r else None


def _skipped_passage(notes, ev, rough, sh, base):
    """A written passage the performer left out, decided over the whole piece: each passage of SKIP_MIN or more notes
    is tried (first in steps of three with one pass, then the best ten note by note with the full note stage). One is
    kept only when (1) the score per written note rises by SKIP_GAIN over playing everything, and (2) the pace across
    the join is steadier with it than without it (left in, an unplayed passage has to be squeezed into the time of
    what follows). Returns ((first id, last id), times) or None."""
    sc = [n for n in notes if not n.get("rest")]
    ids, N = [n["id"] for n in sc], len(sc)
    per = lambda v, ns: v / max(1, sum(1 for n in ns if not n.get("rest")))
    v0 = per(refine_ev.value, notes)
    screen = []
    for a in range(1, N - 2 * SKIP_MIN, 3):
        for b in range(a + SKIP_MIN, min(N - SKIP_MIN, a + N // 2) + 1, 3):
            pr = _shifted(rough, ids, a, b)
            if pr is None:
                continue
            gone = set(ids[a:b]); red = [n for n in notes if n.get("id") not in gone]
            _note_dp(red, ev, pr, sh, BAND_WIDE, rate=_rate(red, pr))
            screen.append((per(_note_dp.value, red), a, b))
    screen.sort(reverse=True)
    best, tried = None, set()
    for _, a, b in screen[:10]:
        for a2 in range(max(1, a - 2), a + 3):
            for b2 in range(b - 2, b + 3):
                if (a2, b2) in tried or b2 - a2 < SKIP_MIN or b2 > N - SKIP_MIN:
                    continue
                tried.add((a2, b2))
                pr = _shifted(rough, ids, a2, b2)
                if pr is None:
                    continue
                gone = set(ids[a2:b2]); red = [n for n in notes if n.get("id") not in gone]
                t = refine_ev(red, ev, pr, sh)
                v = per(refine_ev.value, red)
                if v >= v0 + SKIP_GAIN and (best is None or v > best[0]):
                    best = (v, a2, b2, t)
    if best is None:
        return None
    _, a, b, t = best
    before = set(ids[max(0, a - SKIP_PACE_W):a])
    p0, p1 = _pace(notes, base, before), _pace(notes, base, set(ids[a:a + SKIP_PACE_W]))
    q0, q1 = _pace(notes, t, before), _pace(notes, t, set(ids[b:b + SKIP_PACE_W]))
    if None in (p0, p1, q0, q1) or abs(np.log(q1 / q0)) >= abs(np.log(p1 / p0)):
        return None
    return (ids[a], ids[b - 1]), t


N_JUMP_STRUCT = -4.0  # a passage left out by the performer, decided over the whole piece


def refine_ev(notes, ev, rough, sh):
    SH_FILL[0] = sh
    prior = dict(rough)
    for band in (BAND_WIDE, BAND_NARROW):
        matched = _note_dp(notes, ev, prior, sh, band, rate=_rate(notes, prior))
        refine_ev.value = _note_dp.value  # the whole piece's score (the last pass's), before the refinement's own
        times = _fill(notes, matched, ev, _jumped_unfilled(notes, matched, ev))
        prior = times
    return times


def _jumped_unfilled(notes, matched, ev):
    """A run of notes not found counts as not played when it is long and the onsets between its neighbours are too few
    for it."""
    ids = [n["id"] for n in notes if not n.get("rest")]
    known = [i for i, nid in enumerate(ids) if nid in matched]
    out = set()
    for a, b in zip(known, known[1:]):
        k = b - a - 1
        if k >= JUMP_MIN:
            ta, tb = matched[ids[a]], matched[ids[b]]
            n_on = sum(1 for e in ev if ta < e[0] < tb)
            if n_on < k / 2:
                out.update(ids[a + 1:b])
    return out


BAND_WIDE, BAND_NARROW = 8.0, 1.5


def _rate(notes, times):
    """The piece's pace: the median of seconds per written beat from note to next note."""
    sc = [n for n in notes if not n.get("rest") and n["id"] in times]
    r = [(times[b["id"]] - times[a["id"]]) / (0.12 if a.get("grace") else float(a.get("beats") or 0.25))
         for a, b in zip(sc, sc[1:]) if times[b["id"]] > times[a["id"]]]
    return float(np.median(r)) if r else None

def align(path, notes, start=0.0, end=None):
    """{note id: seconds in the original file}, the transposition found (cents), the length read."""
    import soundfile as sf
    from onsets_vote import find_onsets, to_wav
    wav = to_wav(path, start, end)
    dur = sf.info(wav).duration
    f0, ev, bp = _analyse(wav)
    rough, sh = _pitch_path(f0, notes)
    onsets, _, _ = find_onsets(wav, bp_notes=bp)  # Basic Pitch once, for both
    times = refine(notes, f0, onsets, rough, sh, bp_events=ev)
    off = float(start or 0)
    return {k: round(v + off, 3) for k, v in times.items()}, round(float(sh)), dur, len(onsets)
