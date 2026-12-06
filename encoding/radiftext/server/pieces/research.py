"""The research API: questions about the corpus answered on the server, with counts, shares and places (book, gusheh,
page, system) and never a piece's text or its run of notes. What an agent (through the radif research MCP server) or
a person may ask of pieces they may not open.

Each piece of the corpus (a superuser's piece with a book and a gusheh, not a site example) is indexed by
research_index.js: its notes, each with its pitch in quarter tones, written length, place and signs. The index is kept
in memory and brought up to date from the pieces' updated_at on every call (a few milliseconds a piece).

Guarantees (what no answer contains): RadifText, MEI, alignment, page images, recordings; a piece's notes in order; a
motif found in fewer than two pieces; a melody search's surrounding notes (only where it is: book, gusheh, page,
system); a seyir finer than 40 parts.
"""
import json
import re
import shutil
import subprocess
import threading
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

INDEX_JS = Path(__file__).with_name("research_index.js")
MAX_GROUPS = 200
SEYIR_MAX_PARTS = 40
MOTIF_MIN_PIECES = 2
SEARCH_LEN = (3, 16)

# ---------------------------------------------------------------------------------------------------------------
# the index

FAMILIES = {"St": "stroke", "CS": "compound stroke", "Tr": "trill", "Aux": "auxiliary-note figure (eshareh)",
            "Vib": "vibrato", "Perf": "finger and string", "Rep": "repetition"}
_SIGN_TYPES = None


def sign_family(sign):
    """radif:riz -> ('radif', 'compound stroke'); western:staccato -> ('western', 'common notation'); unexplained:..."""
    global _SIGN_TYPES
    kind, _, name = sign.partition(":")
    if kind == "western":
        return "western", "common notation"
    if kind == "unexplained":
        return "unexplained", "unexplained (a book's own sign no source explains)"
    if _SIGN_TYPES is None:
        _SIGN_TYPES = _load_sign_types()
    return "radif", FAMILIES.get(_SIGN_TYPES.get(name, ""), "radif")


def _load_sign_types():
    node = shutil.which("node")
    rt = INDEX_JS.parent.parent / "radiftext.js"
    if not rt.exists():
        rt = INDEX_JS.parent.parent.parent / "radiftext.js"
    if not node or not rt.exists():
        return {}
    js = "const S=require(process.argv[1]).SIGNS||{};const o={};for(const[k,v]of Object.entries(S))if(v&&v.type)o[k]=v.type;" \
         "process.stdout.write(JSON.stringify(o))"
    try:
        return json.loads(subprocess.run([node, "-e", js, str(rt)], capture_output=True, text=True, timeout=30).stdout or "{}")
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


class Entry:
    """One indexed piece: its metadata and its notes as arrays."""
    __slots__ = ("id", "updated", "meta", "q", "beats", "grace", "spell", "page", "system", "signs", "systems", "timed")


_index = {}
_lock = threading.Lock()


def corpus_qs():
    from .models import Piece
    return Piece.objects.filter(owner__is_superuser=True, book__isnull=False, gusheh__isnull=False, example__isnull=True)


def _meta(p):
    return {"book": p.book.name, "year": p.book.year, "instrument": p.book.instrument or "", "school": p.book.school or "",
            "mode": p.gusheh.mode.name, "kind": p.gusheh.mode.kind, "gusheh": p.gusheh.name, "page": p.page or "",
            "number": p.number or "", "proofread": bool(p.proofread), "place": p.place}


def _run_index(texts):
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node is not installed on the server.")
    r = subprocess.run([node, str(INDEX_JS)], input=json.dumps(texts), capture_output=True, text=True, timeout=600)
    if r.returncode:
        raise RuntimeError("Indexing failed: " + r.stderr[-300:])
    return json.loads(r.stdout)


def _entry(p, ix):
    e = Entry()
    e.id, e.updated, e.meta = p.id, p.updated_at, _meta(p)
    notes = (ix or {}).get("notes") or []
    e.q = np.array([n[0] for n in notes], dtype=np.int16)
    e.beats = np.array([n[4] for n in notes], dtype=np.float32)
    e.grace = np.array([bool(n[5]) for n in notes], dtype=bool)
    e.spell = [n[1] + {"flat": "b", "sharp": "#", "koron": "k", "sori": "s", "double-flat": "bb", "double-sharp": "##"}.get(n[2], "")
               + str(n[3]) for n in notes]
    pages = sorted({n[6] for n in notes}, key=lambda x: (len(x), x))
    e.page = (pages, np.array([pages.index(n[6]) for n in notes], dtype=np.int16))
    e.system = np.array([n[7] or 0 for n in notes], dtype=np.int16)
    e.signs = {i: tuple(n[9]) for i, n in enumerate(notes) if n[9]}
    e.systems, e.timed = (ix or {}).get("systems", 0), bool((ix or {}).get("timed"))
    return e


def entries():
    """Every corpus piece, indexed and up to date."""
    with _lock:
        current = dict(corpus_qs().values_list("id", "updated_at"))
        for pid in list(_index):
            if pid not in current:
                del _index[pid]
        stale = [pid for pid, t in current.items() if pid not in _index or _index[pid].updated != t]
        for k in range(0, len(stale), 200):
            ps = list(corpus_qs().filter(id__in=stale[k:k + 200]).select_related("book", "gusheh__mode").only(
                "id", "rt", "updated_at", "page", "number", "proofread", "place", "book__name", "book__year",
                "book__instrument", "book__school", "gusheh__name", "gusheh__mode__name", "gusheh__mode__kind"))
            for p, ix in zip(ps, _run_index([p.rt for p in ps])):
                _index[p.id] = _entry(p, ix)
        return list(_index.values())


def reset():
    with _lock:
        _index.clear()


# ---------------------------------------------------------------------------------------------------------------
# names and filters

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or ""))
    return re.sub(r"[^a-z0-9]+", "", "".join(c for c in s if not unicodedata.combining(c)).lower())


FIELDS = ("book", "year", "instrument", "school", "mode", "kind", "gusheh", "proofread")
FILTER_KEYS = {"book", "books", "mode", "modes", "gusheh", "gushehs", "instrument", "school", "kind", "year_min", "year_max",
               "proofread_only", "exclude_books", "exclude_gushehs"}


class Bad(ValueError):
    pass


def _as_list(v):
    if v in (None, "", []):
        return []
    return [v] if isinstance(v, (str, int)) else list(v)


def select(es, f):
    """The pieces a filter keeps, and the values each name matched (an exact match, or else every value containing it)."""
    f = dict(f or {})
    unknown = set(f) - FILTER_KEYS
    if unknown:
        raise Bad(f"Unknown filter {sorted(unknown)}; filters: {sorted(FILTER_KEYS)}.")
    matched = {}
    for field, keys in (("book", ("book", "books")), ("mode", ("mode", "modes")), ("gusheh", ("gusheh", "gushehs")),
                        ("instrument", ("instrument",)), ("school", ("school",)), ("kind", ("kind",))):
        wanted = [w for k in keys for w in _as_list(f.get(k))]
        if not wanted:
            continue
        values = {e.meta[field] for e in es}
        keep = set()
        for w in wanted:
            n = norm(w)
            exact = {v for v in values if norm(v) == n}
            keep |= exact or {v for v in values if n and n in norm(v)}
        matched[field] = sorted(keep)
        es = [e for e in es if e.meta[field] in keep]
    for field, k in (("book", "exclude_books"), ("gusheh", "exclude_gushehs")):
        drop = {norm(w) for w in _as_list(f.get(k))}
        if drop:
            gone = sorted({e.meta[field] for e in es if norm(e.meta[field]) in drop})
            matched[k] = gone
            es = [e for e in es if norm(e.meta[field]) not in drop]
    if f.get("year_min") is not None:
        es = [e for e in es if (e.meta["year"] or 0) >= int(f["year_min"])]
    if f.get("year_max") is not None:
        es = [e for e in es if (e.meta["year"] or 9999) <= int(f["year_max"])]
    if f.get("proofread_only"):
        es = [e for e in es if e.meta["proofread"]]
    return es, matched


def group_key(e, by):
    return tuple(e.meta[b] if b != "piece" else f'{e.meta["book"]} / {e.meta["mode"]} / {e.meta["gusheh"]} (p. {e.meta["page"]})'
                 for b in by)


def check_group(by):
    by = _as_list(by)
    for b in by:
        if b not in FIELDS + ("piece",):
            raise Bad(f"Cannot group by {b!r}; fields: {list(FIELDS) + ['piece']}.")
    if len(by) > 3:
        raise Bad("Group by three fields at most.")
    return by


def grouped(es, by):
    g = defaultdict(list)
    for e in es:
        g[group_key(e, by)].append(e)
    return sorted(g.items(), key=lambda kv: [str(x) for x in kv[0]])


def label(key, by):
    return {b: k for b, k in zip(by, key)}


def scope(es, matched=None):
    """What every answer says it was made from."""
    out = {"pieces": len(es), "proofread_pieces": sum(e.meta["proofread"] for e in es),
           "books": len({e.meta["book"] for e in es})}
    if matched:
        out["matched"] = matched
    return out


# ---------------------------------------------------------------------------------------------------------------
# pitch

STEP = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def qname(q):
    """A quarter-tone number as a name: 2 per semitone; the odd ones as koron (a quarter tone flat) of the step above."""
    q = int(round(q))
    oct_, r = divmod(q, 24)
    names = {0: "C", 2: "C#", 4: "D", 6: "Eb", 8: "E", 10: "F", 12: "F#", 14: "G", 16: "Ab", 18: "A", 20: "Bb", 22: "B"}
    if r in names:
        return f"{names[r]}{oct_}"
    up = {1: "Dk", 3: "Dk", 5: "Ek", 7: "Ek", 9: "Fk", 11: "Fs", 13: "Gk", 15: "Ak", 17: "Ak", 19: "Bk", 21: "Bk", 23: "Ck"}
    name = up[r]
    return f"{name}{oct_ + 1 if name == 'Ck' else oct_}"


INTERVAL_NAMES = {0: "unison", 1: "quarter tone", 2: "semitone", 3: "three-quarter tone", 4: "whole tone",
                  5: "five-quarter tone", 6: "minor third", 7: "neutral third", 8: "major third", 9: "nine-quarter (wide third)",
                  10: "fourth", 11: "wide fourth", 12: "tritone", 13: "narrow fifth", 14: "fifth"}


def interval_name(d):
    a = abs(int(d))
    if a in INTERVAL_NAMES:
        return INTERVAL_NAMES[a]
    if a < 24:
        return "sixth or seventh"
    return "octave or more"


def final_q(e):
    """The last non-grace note's pitch (the piece's ending note)."""
    idx = np.flatnonzero(~e.grace)
    return int(e.q[idx[-1]]) if len(idx) else None


def pitch_labels(e, mode):
    """Each note's pitch as asked: spelled as written (Bk4), as a pitch class (Bk), or in quarter tones from the piece's
    last note (+8 = a major third above it), which compares books written in different keys."""
    if mode == "spelled":
        return e.spell
    if mode == "pitch_class":
        return [re.sub(r"\d+$", "", s) for s in e.spell]
    if mode == "relative_final":
        f = final_q(e)
        return [f"{int(q) - f:+d}" if f is not None else "?" for q in e.q]
    raise Bad("pitch: spelled, pitch_class or relative_final.")


# ---------------------------------------------------------------------------------------------------------------
# per-piece features and the general query

def features(e):
    n = len(e.q)
    main = ~e.grace
    sc = Counter(s for ss in e.signs.values() for s in ss)
    fam = Counter(sign_family(s)[0] for s in sc.elements())
    fq = final_q(e)
    lo, hi = (int(e.q.min()), int(e.q.max())) if n else (None, None)
    return {"notes": int(main.sum()), "grace_notes": int(e.grace.sum()), "length_beats": float(e.beats.sum()),
            "systems": e.systems, "timed": int(e.timed), "signs": sum(sc.values()), "radif_signs": fam["radif"],
            "western_signs": fam["western"], "unexplained_signs": fam["unexplained"], "signed_notes": len(e.signs),
            "range_quarter_tones": (hi - lo) if n else 0, "lowest": lo, "highest": hi, "final": fq, "sign_counts": sc}


METRICS = ("pieces", "gushehs", "modes", "books", "notes", "grace_notes", "length_beats", "systems", "timed_pieces",
           "signs", "radif_signs", "western_signs", "unexplained_signs", "signs_per_100_notes", "signed_notes_share",
           "range_quarter_tones", "lowest", "highest", "final_notes", "proofread_pieces")


def query(f=None, group_by=None, metrics=None, sort=None, limit=50):
    """Count, sum and compare anything per piece, grouped as asked. Metrics are the names in METRICS, and
    'sign:<name>' (how many times the sign is written) or 'sign_rate:<name>' (per 100 notes)."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    metrics = _as_list(metrics) or ["pieces", "gushehs", "notes"]
    for m in metrics:
        if m not in METRICS and not re.match(r"^sign(_rate)?:[a-z0-9.\-]+$", m):
            raise Bad(f"Unknown metric {m!r}; metrics: {list(METRICS)} and sign:<name>, sign_rate:<name>.")
    rows = []
    for key, grp in grouped(es, by):
        fs = [features(e) for e in grp]
        notes = sum(x["notes"] for x in fs)
        row = label(key, by)
        for m in metrics:
            if m == "pieces":
                row[m] = len(grp)
            elif m == "proofread_pieces":
                row[m] = sum(e.meta["proofread"] for e in grp)
            elif m == "gushehs":
                row[m] = len({(e.meta["mode"], e.meta["gusheh"]) for e in grp})
            elif m == "modes":
                row[m] = len({e.meta["mode"] for e in grp})
            elif m == "books":
                row[m] = len({e.meta["book"] for e in grp})
            elif m == "timed_pieces":
                row[m] = sum(x["timed"] for x in fs)
            elif m in ("notes", "grace_notes", "systems", "signs", "radif_signs", "western_signs", "unexplained_signs"):
                row[m] = sum(x[m] for x in fs)
            elif m == "length_beats":
                row[m] = round(sum(x[m] for x in fs), 2)
            elif m == "signs_per_100_notes":
                row[m] = round(100 * sum(x["signs"] for x in fs) / notes, 2) if notes else 0
            elif m == "signed_notes_share":
                row[m] = round(sum(x["signed_notes"] for x in fs) / notes, 3) if notes else 0
            elif m == "range_quarter_tones":
                r = [x[m] for x in fs if x["notes"]]
                row[m] = {"mean": round(float(np.mean(r)), 1), "min": min(r), "max": max(r)} if r else None
            elif m in ("lowest", "highest"):
                v = [x[m] for x in fs if x[m] is not None]
                row[m] = qname(min(v) if m == "lowest" else max(v)) if v else None
            elif m == "final_notes":
                row[m] = dict(Counter(qname(x["final"]) for x in fs if x["final"] is not None).most_common(5))
            else:
                kind, _, name = m.partition(":")
                c = sum(x["sign_counts"].get(s, 0) for x in fs for s in (f"radif:{name}", f"western:{name}"))
                row[m] = c if kind == "sign" else (round(100 * c / notes, 2) if notes else 0)
        rows.append(row)
    if sort:
        desc = sort.startswith("-")
        k = sort.lstrip("-")
        rows.sort(key=lambda r: (r.get(k) is None, r.get(k) if not isinstance(r.get(k), dict) else 0), reverse=desc)
    total = len(rows)
    return {"scope": scope(es, matched), "group_by": by, "groups": total, "rows": rows[:max(1, min(int(limit or 50), MAX_GROUPS))]}


def values(field, f=None, limit=100):
    """The values a field takes (books, modes, gushehs ...) with how many pieces and proofread pieces each has; also
    'sign' (every sign written, with its family) and 'pitch' (every spelled pitch)."""
    es, matched = select(entries(), f)
    if field in FIELDS:
        c = Counter(e.meta[field] for e in es)
        pr = Counter(e.meta[field] for e in es if e.meta["proofread"])
        rows = [{"value": v, "pieces": n, "proofread_pieces": pr[v]} for v, n in c.most_common()]
        if field == "gusheh":
            modes = defaultdict(set)
            for e in es:
                modes[e.meta["gusheh"]].add(e.meta["mode"])
            for r in rows:
                r["in"] = sorted(modes[r["value"]])
    elif field == "sign":
        c, pieces = Counter(), defaultdict(set)
        for e in es:
            for ss in e.signs.values():
                for s in ss:
                    c[s] += 1
                    pieces[s].add(e.id)
        rows = [{"value": s.partition(":")[2], "family": sign_family(s)[0], "type": sign_family(s)[1], "written": n,
                 "pieces": len(pieces[s])} for s, n in c.most_common()]
    elif field == "pitch":
        c = Counter(s for e in es for s in e.spell)
        rows = [{"value": v, "notes": n} for v, n in c.most_common()]
    else:
        raise Bad(f"Field: {list(FIELDS) + ['sign', 'pitch']}.")
    return {"scope": scope(es, matched), "field": field, "count": len(rows), "values": rows[:max(1, min(int(limit or 100), 500))]}


# ---------------------------------------------------------------------------------------------------------------
# profiles

def pitch_profile(f=None, group_by=None, weight="duration", pitch="spelled", top=30):
    """Each pitch's share of the music, by written length (duration) or by number of notes."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    if weight not in ("duration", "count"):
        raise Bad("weight: duration or count.")
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        c = Counter()
        for e in grp:
            labs = pitch_labels(e, pitch)
            for i, lab in enumerate(labs):
                if e.grace[i]:
                    continue
                c[lab] += float(e.beats[i]) if weight == "duration" else 1
        tot = sum(c.values()) or 1
        out.append(dict(label(key, by), pieces=len(grp),
                        shares={k: round(v / tot, 4) for k, v in c.most_common(max(1, min(int(top or 30), 60)))}))
    return {"scope": scope(es, matched), "weight": weight, "pitch": pitch, "groups": out}


def _melody(e, ignore_grace=True):
    keep = ~e.grace if ignore_grace else np.ones(len(e.q), dtype=bool)
    return np.flatnonzero(keep)


def interval_profile(f=None, group_by=None, ignore_grace=True):
    """How the melody moves: each interval's share (in quarter tones, up and down together), how many go up, how
    many are steps (a whole tone or less) and how many repeat the note."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        c, up, down, rep, steps, tot = Counter(), 0, 0, 0, 0, 0
        for e in grp:
            idx = _melody(e, ignore_grace)
            d = np.diff(e.q[idx].astype(int))
            for x in d:
                c[interval_name(x)] += 1
                up += x > 0
                down += x < 0
                rep += x == 0
                steps += 0 < abs(x) <= 4
            tot += len(d)
        t = tot or 1
        order = list(INTERVAL_NAMES.values()) + ["sixth or seventh", "octave or more"]
        out.append(dict(label(key, by), pieces=len(grp), intervals=tot,
                        shares={k: round(c[k] / t, 4) for k in order if c[k]},
                        up=round(up / t, 3), down=round(down / t, 3), repeated=round(rep / t, 3), steps=round(steps / t, 3)))
    return {"scope": scope(es, matched), "unit": "quarter tones (24 to the octave)", "groups": out}


def sign_profile(f=None, group_by=None, family=None, sign=None, by_pitch=False, pitch="spelled", top=40):
    """Which signs are written, how often (per 100 notes, and on what share of the notes), by family: radif signs
    (strokes, riz and dorrab, eshareh figures, vibratos, fingers ...), common Western marks, and a book's unexplained
    signs. With by_pitch, which notes carry them: for each sign the pitches it is written on, and how long those notes
    are on average."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    if family and family not in ("radif", "western", "unexplained"):
        raise Bad("family: radif, western or unexplained.")
    want = norm(sign) if sign else None
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        c, on_notes, notes, pieces = Counter(), Counter(), 0, defaultdict(set)
        at = defaultdict(Counter)
        length = defaultdict(list)
        fam_c = Counter()
        for e in grp:
            notes += int((~e.grace).sum())
            labs = pitch_labels(e, pitch) if by_pitch else None
            for i, ss in e.signs.items():
                for s in set(ss):
                    fam, typ = sign_family(s)
                    if family and fam != family:
                        continue
                    name = s.partition(":")[2]
                    if want and norm(name) != want:
                        continue
                    c[s] += ss.count(s)
                    fam_c[fam] += ss.count(s)
                    pieces[s].add(e.id)
                    if by_pitch:
                        at[s][labs[i]] += 1
                        length[s].append(float(e.beats[i]))
        n = notes or 1
        rows = []
        for s, k in c.most_common(max(1, min(int(top or 40), 100))):
            fam, typ = sign_family(s)
            r = {"sign": s.partition(":")[2], "family": fam, "type": typ, "written": k, "per_100_notes": round(100 * k / n, 2),
                 "pieces": len(pieces[s])}
            if by_pitch:
                tot = sum(at[s].values()) or 1
                r["on_pitches"] = {p: round(v / tot, 3) for p, v in at[s].most_common(8)}
                r["mean_note_length_beats"] = round(float(np.mean(length[s])), 3) if length[s] else None
            rows.append(r)
        out.append(dict(label(key, by), pieces=len(grp), notes=notes, by_family=dict(fam_c), signs=rows))
    return {"scope": scope(es, matched), "groups": out}


def pitch_signs(f=None, group_by=None, pitch="spelled", family=None, top=20):
    """The other way round: for each pitch, how many of its notes carry a sign and which signs."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        total, signed, which = Counter(), Counter(), defaultdict(Counter)
        for e in grp:
            labs = pitch_labels(e, pitch)
            for i, lab in enumerate(labs):
                if e.grace[i]:
                    continue
                total[lab] += 1
                ss = [s for s in e.signs.get(i, ()) if not family or sign_family(s)[0] == family]
                if ss:
                    signed[lab] += 1
                    for s in set(ss):
                        which[lab][s.partition(":")[2]] += 1
        rows = [{"pitch": p, "notes": n, "signed_share": round(signed[p] / n, 3),
                 "signs": dict(which[p].most_common(6))} for p, n in total.most_common(max(1, min(int(top or 20), 60)))]
        out.append(dict(label(key, by), pieces=len(grp), pitches=rows))
    return {"scope": scope(es, matched), "pitch": pitch, "groups": out}


def seyir(f=None, group_by=None, parts=20, pitch="spelled"):
    """The path through the mode (seyir), as Bozkurt (2015) draws it for makam: each piece cut into equal parts of its
    length; for each part, the pitch held longest and the mean pitch, over the pieces of the group (each piece counts
    the same)."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    parts = max(4, min(int(parts or 20), SEYIR_MAX_PARTS))
    if pitch not in ("spelled", "relative_final"):
        raise Bad("pitch: spelled or relative_final.")
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        held = [Counter() for _ in range(parts)]
        means = [[] for _ in range(parts)]
        used = 0
        for e in grp:
            idx = np.flatnonzero(~e.grace)
            if not len(idx) or e.beats[idx].sum() <= 0:
                continue
            used += 1
            q = e.q[idx].astype(float)
            b = e.beats[idx].astype(float)
            ref = final_q(e) if pitch == "relative_final" else 0
            start = np.concatenate([[0], np.cumsum(b)[:-1]]) / b.sum()
            end = np.cumsum(b) / b.sum()
            for k in range(parts):
                lo, hi = k / parts, (k + 1) / parts
                ov = np.clip(np.minimum(end, hi) - np.maximum(start, lo), 0, None)
                if ov.sum() <= 0:
                    continue
                means[k].append(float((q * ov).sum() / ov.sum()) - ref)
                for qq, w in zip(q, ov):
                    if w > 0:
                        held[k][int(qq) - ref] += w / ov.sum()
        name = (lambda v: qname(v)) if pitch == "spelled" else (lambda v: f"{int(round(v)):+d}")
        path = [{"part": k + 1, "held_most": name(held[k].most_common(1)[0][0]) if held[k] else None,
                 "mean": name(np.mean(means[k])) if means[k] else None,
                 "mean_quarter_tones": round(float(np.mean(means[k])), 1) if means[k] else None} for k in range(parts)]
        out.append(dict(label(key, by), pieces=used, path=path))
    return {"scope": scope(es, matched), "parts": parts, "pitch": pitch, "groups": out}


def _tokens(e, unit, ignore_grace=True, merge_repeats=False):
    idx = _melody(e, ignore_grace)
    q = e.q[idx].astype(int)
    if merge_repeats and len(q):
        keep = np.concatenate([[True], np.diff(q) != 0])
        idx, q = idx[keep], q[keep]
    if unit == "interval":
        return idx[1:], [f"{d:+d}" for d in np.diff(q)]
    if unit == "contour":
        return idx[1:], ["u" if d > 0 else "d" if d < 0 else "=" for d in np.diff(q)]
    raise Bad("unit: interval or contour.")


def motifs(f=None, length=3, unit="interval", top=20, min_pieces=3, ignore_grace=True, merge_repeats=False):
    """The commonest motifs: runs of `length` intervals (in quarter tones, +4 = a whole tone up) or contour steps
    (u, d, =), with how many times and in how many pieces and books each occurs. A motif in fewer than two pieces is
    never shown."""
    es, matched = select(entries(), f)
    length = max(2, min(int(length or 3), 6))
    min_pieces = max(MOTIF_MIN_PIECES, int(min_pieces or 3))
    c, pieces, books = Counter(), defaultdict(set), defaultdict(set)
    for e in es:
        _, t = _tokens(e, unit, ignore_grace, merge_repeats)
        for i in range(len(t) - length + 1):
            m = " ".join(t[i:i + length])
            c[m] += 1
            pieces[m].add(e.id)
            books[m].add(e.meta["book"])
    rows = [{"motif": m, "times": n, "pieces": len(pieces[m]), "books": len(books[m])}
            for m, n in c.most_common() if len(pieces[m]) >= min_pieces][:max(1, min(int(top or 20), 100))]
    return {"scope": scope(es, matched), "unit": unit, "length": length, "min_pieces": min_pieces, "motifs": rows}


def _parse_query(text):
    """A melody as notes (D5 C5 Bk4), intervals in quarter tones (-4 -4 +2) or a contour (u d d): its kind and steps."""
    toks = str(text or "").replace(",", " ").split()
    if not toks:
        raise Bad("Give a melody: notes (D5 C5 Bk4), intervals in quarter tones (-4 -4 +2), or a contour (u d d).")
    if all(t.lower() in ("u", "d", "=") for t in toks):
        return "contour", [t.lower() for t in toks]
    if all(re.fullmatch(r"[+-]?\d+", t) for t in toks):
        return "interval", [int(t) for t in toks]
    qs = []
    for t in toks:
        m = re.fullmatch(r"([A-Ga-g])(bb|##|b|#|k|s|n)?(-?\d)", t)
        if not m:
            raise Bad(f"Cannot read {t!r}: notes as D5, Bk4 (koron), Fs4 (sori), Eb5, F#4.")
        acc = {"bb": -4, "##": 4, "b": -2, "#": 2, "k": -1, "s": 1, "n": 0, None: 0}[m.group(2)]
        qs.append((int(m.group(3)) * 12 + STEP[m.group(1).upper()]) * 2 + acc)
    return "notes", qs


def find_melody(query_text, f=None, match="exact", ignore_grace=True, merge_repeats=False, limit=30):
    """Where a melody occurs: notes at their pitch (or, with match="transposed", at any pitch), intervals, or a contour,
    optionally within a quarter tone (match="close"). Only places are returned (book, gusheh, page, system), never the
    notes around them."""
    es, matched = select(entries(), f)
    kind, steps = _parse_query(query_text)
    n_notes = len(steps) if kind == "notes" else len(steps) + 1
    if not SEARCH_LEN[0] <= n_notes <= SEARCH_LEN[1]:
        raise Bad(f"A melody of {SEARCH_LEN[0]} to {SEARCH_LEN[1]} notes.")
    if match not in ("exact", "close", "transposed"):
        raise Bad("match: exact, close (within a quarter tone) or transposed (notes at any pitch).")
    tol = 1 if match == "close" else 0
    hits, per = [], Counter()
    for e in es:
        idx = _melody(e, ignore_grace)
        q = e.q[idx].astype(int)
        if merge_repeats and len(q):
            keep = np.concatenate([[True], np.diff(q) != 0])
            idx, q = idx[keep], q[keep]
        if kind == "contour":
            seq = np.sign(np.diff(q))
            pat = np.array([{"u": 1, "d": -1, "=": 0}[s] for s in steps])
        elif kind == "interval" or match == "transposed":
            seq = np.diff(q)
            pat = np.array(steps if kind == "interval" else np.diff(steps))
        else:
            seq, pat = q, np.array(steps)
        L = len(pat)
        for i in range(len(seq) - L + 1):
            w = seq[i:i + L]
            if (kind == "contour" and np.array_equal(w, pat)) or (kind != "contour" and np.all(np.abs(w - pat) <= tol)):
                first = idx[i]
                pages, pix = e.page
                hits.append({"book": e.meta["book"], "mode": e.meta["mode"], "gusheh": e.meta["gusheh"],
                             "page": pages[pix[first]] if len(pix) else e.meta["page"], "system": int(e.system[first]),
                             "proofread": e.meta["proofread"]})
                per[(e.meta["book"], e.meta["mode"], e.meta["gusheh"])] += 1
    by_place = [{"book": b, "mode": m, "gusheh": g, "times": n} for (b, m, g), n in per.most_common(50)]
    return {"scope": scope(es, matched), "query": {"kind": kind, "notes": n_notes, "match": match}, "matches": len(hits),
            "by_gusheh": by_place, "places": hits[:max(1, min(int(limit or 30), 100))]}


def compare(gusheh, mode=None, books=None, pitch="relative_final"):
    """One gusheh in each book side by side: how much music, its range and ending note, the pitches it dwells on, how
    it moves and which signs it carries."""
    f = {"gusheh": gusheh}
    if mode:
        f["mode"] = mode
    if books:
        f["books"] = books
    es, matched = select(entries(), f)
    if not es:
        return {"scope": scope(es, matched), "books": []}
    rows = []
    pp = {g["book"]: g for g in pitch_profile(f, ["book"], pitch=pitch, top=6)["groups"]}
    ip = {g["book"]: g for g in interval_profile(f, ["book"])["groups"]}
    sp = {g["book"]: g for g in sign_profile(f, ["book"], top=6)["groups"]}
    q = {r["book"]: r for r in query(f, ["book"], ["pieces", "proofread_pieces", "notes", "length_beats", "range_quarter_tones",
                                                   "final_notes", "signs_per_100_notes"], limit=MAX_GROUPS)["rows"]}
    for b in sorted(q, key=lambda x: (next((e.meta["year"] for e in es if e.meta["book"] == x), 0) or 0, x)):
        g = pp.get(b, {})
        rows.append({"book": b, **{k: v for k, v in q[b].items() if k != "book"},
                     "dwells_on": g.get("shares", {}),
                     "steps": ip.get(b, {}).get("steps"), "up": ip.get(b, {}).get("up"),
                     "top_signs": {s["sign"]: s["per_100_notes"] for s in sp.get(b, {}).get("signs", [])}})
    return {"scope": scope(es, matched), "pitch": pitch, "books": rows}


def about():
    es = entries()
    return {"what": "Printed radifs (Iranian classical music), transcribed as RadifText and encoded in MEI: each gusheh of each "
                    "book is a piece. Answers are counts, shares and places; no piece's text or notes in order are given.",
            "scope": scope(es), "gushehs": len({(e.meta["mode"], e.meta["gusheh"]) for e in es}),
            "modes": len({e.meta["mode"] for e in es}), "notes": int(sum(int((~e.grace).sum()) for e in es)),
            "fields": list(FIELDS), "filters": sorted(FILTER_KEYS), "metrics": list(METRICS) + ["sign:<name>", "sign_rate:<name>"],
            "pitch": "quarter tones, 24 to the octave; spelled as written: k koron, s sori, b flat, # sharp (Bk4, Fs4, Eb5)",
            "sign_families": {"radif": sorted(set(FAMILIES.values())), "western": "common notation marks (staccato, accent, "
                              "tenuto, fermata, dynamics ...)", "unexplained": "a book's own signs no source explains"},
            "caveats": ["Only proofread pieces have been checked by a person; every answer gives how many of its pieces are "
                        "proofread (proofread_only=true to use only those).",
                        "A sign's count depends on the transcriber: whether a book writes an ornament says how its transcriber "
                        "notated, not only what the master played.",
                        "Lengths are written lengths (most gushehs are in free meter)."]}


# ---------------------------------------------------------------------------------------------------------------
# more primitives: endings, pitch sets, contrasts, similarity, rhythm, sign contexts and pairs, a dastgah's path,
# gusheh order

def _rel(e):
    f = final_q(e)
    return (lambda q: int(q) - f) if f is not None else (lambda q: 0)


def endings(f=None, group_by=None, length=3, pitch="relative_final", top=10):
    """How pieces end (the forud): the ending notes, the commonest closing figures (the last `length` intervals,
    shown only when two or more pieces share them), and the notes the printed lines end on (a rough stand-in for
    phrase ends), each as a share."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    length = max(1, min(int(length or 3), 5))
    if pitch not in ("relative_final", "spelled"):
        raise Bad("pitch: relative_final or spelled.")
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        finals, figs, figp, lines = Counter(), Counter(), defaultdict(set), Counter()
        for e in grp:
            idx = np.flatnonzero(~e.grace)
            if not len(idx):
                continue
            rel = _rel(e)
            finals[e.spell[idx[-1]]] += 1
            q = e.q[idx].astype(int)
            if len(q) > length:
                fig = " ".join(f"{d:+d}" for d in np.diff(q[-length - 1:]))
                figs[fig] += 1
                figp[fig].add(e.id)
            sysn = e.system[idx]
            pages = e.page[1][idx]
            for k in range(len(idx)):
                if k == len(idx) - 1 or sysn[k + 1] != sysn[k] or pages[k + 1] != pages[k]:
                    lines[f"{rel(q[k]):+d}" if pitch == "relative_final" else e.spell[idx[k]]] += 1
        tl = sum(lines.values()) or 1
        out.append(dict(label(key, by), pieces=len(grp), ending_notes=dict(finals.most_common(top)),
                        closing_figures=[{"figure": k, "pieces": len(figp[k])} for k, _ in figs.most_common()
                                         if len(figp[k]) >= MOTIF_MIN_PIECES][:top],
                        line_endings={k: round(v / tl, 3) for k, v in lines.most_common(top)}))
    return {"scope": scope(es, matched), "pitch": pitch, "closing_figure": f"the last {length} intervals, quarter tones",
            "groups": out}


def pitch_set(f=None, group_by=None, min_share=0.005):
    """The pitch classes a group uses (spelled: Bk is B koron), each with its share of the written length, and how
    much of the music is on koron and sori notes."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        c, kor, sor, tot = Counter(), 0.0, 0.0, 0.0
        for e in grp:
            for i, s in enumerate(e.spell):
                if e.grace[i]:
                    continue
                w = float(e.beats[i])
                pc = re.sub(r"-?\d+$", "", s)
                c[pc] += w
                tot += w
                kor += w if pc.endswith("k") else 0
                sor += w if pc.endswith("s") and not pc.endswith("#") else 0
        t = tot or 1
        shares = {k: round(v / t, 4) for k, v in c.most_common() if v / t >= float(min_share or 0)}
        out.append(dict(label(key, by), pieces=len(grp), pitch_classes=shares, count=len(shares),
                        koron_share=round(kor / t, 4), sori_share=round(sor / t, 4),
                        microtonal=[k for k in shares if k.endswith(("k", "s")) and not k.endswith("#")]))
    return {"scope": scope(es, matched), "groups": out}


def _profile(es, what, length=3, pitch="relative_final"):
    """A selection's profile as shares: pitches (by length), intervals, signs (per note), motifs (with the pieces
    each is in), note values."""
    c, pieces = Counter(), defaultdict(set)
    if what == "pitches":
        for e in es:
            labs = pitch_labels(e, pitch)
            for i, lab in enumerate(labs):
                if not e.grace[i]:
                    c[lab] += float(e.beats[i])
    elif what == "intervals":
        for e in es:
            idx = _melody(e)
            for d in np.diff(e.q[idx].astype(int)):
                c[f"{d:+d}"] += 1
    elif what == "signs":
        notes = 0
        for e in es:
            notes += int((~e.grace).sum())
            for ss in e.signs.values():
                for s in ss:
                    c[s.partition(":")[2]] += 1
        return {k: v / (notes or 1) for k, v in c.items()}, None
    elif what == "motifs":
        for e in es:
            _, t = _tokens(e, "interval")
            for i in range(len(t) - length + 1):
                m = " ".join(t[i:i + length])
                c[m] += 1
                pieces[m].add(e.id)
    elif what == "rhythm":
        for e in es:
            for i in range(len(e.q)):
                c[_value_name(float(e.beats[i]), bool(e.grace[i]))] += 1
    else:
        raise Bad("what: pitches, intervals, signs, motifs or rhythm.")
    tot = sum(c.values()) or 1
    return {k: v / tot for k, v in c.items()}, pieces


def contrast(a=None, b=None, what="pitches", length=3, pitch="relative_final", top=15):
    """What sets selection a apart from selection b (two filters): the items (pitches, intervals, signs, motifs or
    note values) much more common in a than in b, and the other way round, with each one's share in both. E.g. a
    gusheh against its dastgah's darāmad (its changing notes), one book against the others (its transcriber's habits),
    a gusheh against the rest of its dastgah (its characteristic figures)."""
    ea, ma = select(entries(), a)
    eb, mb = select(entries(), b)
    if not ea or not eb:
        raise Bad("Both selections need pieces: check the names with values().")
    pa, piecesa = _profile(ea, what, length, pitch)
    pb, piecesb = _profile(eb, what, length, pitch)
    keys = set(pa) | set(pb)
    if what == "motifs":  # a motif counts only when two or more pieces of its side have it
        keys = {k for k in keys if len((piecesa or {}).get(k, ())) >= MOTIF_MIN_PIECES or len((piecesb or {}).get(k, ())) >= MOTIF_MIN_PIECES}
    eps = 1e-3
    rows = [{"item": k, "share_a": round(pa.get(k, 0), 4), "share_b": round(pb.get(k, 0), 4),
             "lift": round((pa.get(k, 0) + eps) / (pb.get(k, 0) + eps), 2)} for k in keys]
    top = max(1, min(int(top or 15), 50))
    more_a = sorted([r for r in rows if r["share_a"] > r["share_b"]], key=lambda r: r["share_a"] - r["share_b"], reverse=True)[:top]
    more_b = sorted([r for r in rows if r["share_b"] > r["share_a"]], key=lambda r: r["share_b"] - r["share_a"], reverse=True)[:top]
    only_a = [r["item"] for r in rows if r["share_b"] == 0 and r["share_a"] >= 0.005][:top]
    return {"a": scope(ea, ma), "b": scope(eb, mb), "what": what, "unit": {"signs": "per note"}.get(what, "share"),
            "more_in_a": more_a, "more_in_b": more_b, "only_in_a": only_a}


def similarity(f=None, group_by="book", feature="pitches", length=3, pitch="relative_final"):
    """How alike the groups are (books, gushehs, modes ...), 0 to 1 (cosine of their profiles): pitches (by length,
    relative to each piece's last note), intervals, motifs, signs or rhythm. Each group's nearest ones, and the whole
    table. E.g. which editions of a gusheh are closest, which gushehs of a dastgah are alike."""
    es, matched = select(entries(), f)
    by = check_group(group_by) or ["book"]
    groups = grouped(es, by)
    if len(groups) > 30:
        raise Bad(f"{len(groups)} groups: narrow the filter to 30 groups or fewer.")
    names = [" / ".join(str(x) for x in k) for k, _ in groups]
    profs = [_profile(g, feature, length, pitch)[0] for _, g in groups]
    keys = sorted(set().union(*profs)) if profs else []
    M = np.array([[p.get(k, 0.0) for k in keys] for p in profs], dtype=float)
    nrm = np.linalg.norm(M, axis=1, keepdims=True)
    nrm[nrm == 0] = 1
    S = (M / nrm) @ (M / nrm).T
    nearest = []
    for i, n in enumerate(names):
        order = [j for j in np.argsort(-S[i]) if j != i][:3]
        nearest.append({"group": n, "pieces": len(groups[i][1]), "nearest": {names[j]: round(float(S[i, j]), 3) for j in order}})
    return {"scope": scope(es, matched), "feature": feature, "groups": names,
            "table": [[round(float(x), 3) for x in row] for row in S], "nearest": nearest}


VALUES = [(4, "whole"), (2, "half"), (1, "quarter"), (0.5, "eighth"), (0.25, "16th"), (0.125, "32nd"), (0.0625, "64th"),
          (0.03125, "128th")]


def _value_name(b, grace):
    if grace:
        return "grace"
    for v, n in VALUES:
        if abs(b - v) < 1e-3:
            return n
        if abs(b - 1.5 * v) < 1e-3:
            return "dotted " + n
        if abs(b - 1.75 * v) < 1e-3:
            return "double-dotted " + n
    return "tuplet or other"


def rhythm_profile(f=None, group_by=None):
    """Note values: each value's share of the notes (grace notes apart), how many notes a quarter-note beat holds on
    average, and how much of the music is measured (prints a time signature)."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        c, notes, beats = Counter(), 0, 0.0
        for e in grp:
            for i in range(len(e.q)):
                c[_value_name(float(e.beats[i]), bool(e.grace[i]))] += 1
            notes += int((~e.grace).sum())
            beats += float(e.beats.sum())
        t = sum(c.values()) or 1
        out.append(dict(label(key, by), pieces=len(grp), values={k: round(v / t, 4) for k, v in c.most_common()},
                        notes_per_beat=round(notes / beats, 2) if beats else None,
                        measured_pieces=sum(e.timed for e in grp)))
    return {"scope": scope(es, matched), "groups": out}


def sign_context(sign, f=None, group_by=None, pitch="relative_final"):
    """Where a sign is written: on what kind of note (its length, against the average note), how the note is
    approached and left (the interval in and out), on which pitch (from the piece's last note), where in the piece
    (first, middle or last fifth) and whether it ends a printed line."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    want = norm(sign)
    if not want:
        raise Bad("Name a sign (riz, tekiyeh, rast ...): values('sign') lists them.")
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        n, lens, all_lens = 0, [], []
        into, outof, deg, where, line_end = Counter(), Counter(), Counter(), Counter(), 0
        for e in grp:
            idx = _melody(e)
            pos = {int(i): k for k, i in enumerate(idx)}
            all_lens += [float(x) for x in e.beats[idx]]
            labs = pitch_labels(e, pitch)
            for i, ss in e.signs.items():
                if not any(norm(s.partition(":")[2]) == want for s in ss) or i not in pos:
                    continue
                k = pos[i]
                n += 1
                lens.append(float(e.beats[i]))
                q = e.q[idx].astype(int)
                if k > 0:
                    d = int(q[k] - q[k - 1])
                    into[("up " if d > 0 else "down " if d < 0 else "") + interval_name(d)] += 1
                if k < len(q) - 1:
                    d = int(q[k + 1] - q[k])
                    outof[("up " if d > 0 else "down " if d < 0 else "") + interval_name(d)] += 1
                deg[labs[i]] += 1
                frac = k / max(1, len(idx) - 1)
                where["first fifth" if frac < 0.2 else "last fifth" if frac > 0.8 else "middle"] += 1
                if k == len(idx) - 1 or e.system[idx[k + 1]] != e.system[i]:
                    line_end += 1
        sh = lambda c: {k: round(v / (sum(c.values()) or 1), 3) for k, v in c.most_common(8)}
        out.append(dict(label(key, by), pieces=len(grp), written=n,
                        mean_length_beats=round(float(np.mean(lens)), 3) if lens else None,
                        mean_length_all_notes=round(float(np.mean(all_lens)), 3) if all_lens else None,
                        approached_by=sh(into), left_by=sh(outof), on_pitch=sh(deg), in_piece=sh(where),
                        ends_a_line=round(line_end / n, 3) if n else None))
    return {"scope": scope(es, matched), "sign": sign, "pitch": pitch, "groups": out}


def sign_pairs(f=None, group_by=None, family=None, top=20):
    """Signs together: pairs written on the same note (riz with tekiyeh), and pairs on one note and the next (rast
    then chap: the plectrum's patterns), with counts."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    keep = (lambda s: sign_family(s)[0] == family) if family else (lambda s: True)
    out = []
    for key, grp in grouped(es, by)[:MAX_GROUPS]:
        same, nxt = Counter(), Counter()
        for e in grp:
            idx = _melody(e)
            for k, i in enumerate(idx):
                ss = sorted({s.partition(":")[2] for s in e.signs.get(int(i), ()) if keep(s)})
                for a in range(len(ss)):
                    for b in range(a + 1, len(ss)):
                        same[f"{ss[a]} + {ss[b]}"] += 1
                if k + 1 < len(idx):
                    tt = sorted({s.partition(":")[2] for s in e.signs.get(int(idx[k + 1]), ()) if keep(s)})
                    for a in ss:
                        for b in tt:
                            nxt[f"{a} → {b}"] += 1
        out.append(dict(label(key, by), pieces=len(grp), same_note=dict(same.most_common(top)),
                        next_note=dict(nxt.most_common(top))))
    return {"scope": scope(es, matched), "groups": out}


def dastgah_path(mode, books=None):
    """A dastgah's gushehs in each book's order, each with its register against the first gusheh's ending note
    (mean, highest, lowest, ending, in quarter tones: the climb to the owj), its length, and the pitch classes it
    adds to the first gusheh's (its changing notes)."""
    f = {"mode": mode}
    if books:
        f["books"] = books
    es, matched = select(entries(), f)
    if not es:
        raise Bad("No pieces: check the dastgah's name with values('mode').")
    out = []
    for book in sorted({e.meta["book"] for e in es}):
        ps = sorted([e for e in es if e.meta["book"] == book], key=lambda e: (e.meta["place"] is None, e.meta["place"] or 0))
        first = next((e for e in ps if final_q(e) is not None), None)
        if not first:
            continue
        ref = final_q(first)
        base = {re.sub(r"-?\d+$", "", s) for i, s in enumerate(first.spell) if not first.grace[i]}
        rows = []
        for e in ps:
            idx = np.flatnonzero(~e.grace)
            if not len(idx):
                continue
            q, b = e.q[idx].astype(float), e.beats[idx].astype(float)
            pcs = {re.sub(r"-?\d+$", "", e.spell[i]) for i in idx}
            rows.append({"gusheh": e.meta["gusheh"], "page": e.meta["page"], "proofread": e.meta["proofread"],
                         "mean": round(float((q * b).sum() / b.sum()) - ref, 1) if b.sum() else None,
                         "highest": int(q.max()) - ref, "lowest": int(q.min()) - ref, "ending": int(q[-1]) - ref,
                         "length_beats": round(float(b.sum()), 1), "new_pitch_classes": sorted(pcs - base)})
        out.append({"book": book, "first": first.meta["gusheh"], "first_ending": qname(ref), "gushehs": rows})
    return {"scope": scope(es, matched), "unit": "quarter tones from the first gusheh's ending note", "books": out}


def gusheh_order(mode, books=None):
    """The order of a dastgah's gushehs in each book, how far each pair of books agrees on it (Kendall's tau over
    the gushehs both have: 1 the same order, -1 reversed), and a consensus order (each gusheh's mean relative place)."""
    f = {"mode": mode}
    if books:
        f["books"] = books
    es, matched = select(entries(), f)
    orders = {}
    for book in sorted({e.meta["book"] for e in es}):
        ps = sorted([e for e in es if e.meta["book"] == book and e.meta["place"] is not None], key=lambda e: e.meta["place"])
        seen = []
        for e in ps:
            if e.meta["gusheh"] not in seen:
                seen.append(e.meta["gusheh"])
        if seen:
            orders[book] = seen
    rel = defaultdict(list)
    for o in orders.values():
        for i, g in enumerate(o):
            rel[g].append(i / max(1, len(o) - 1))
    consensus = [{"gusheh": g, "place": round(float(np.mean(v)), 3), "books": len(v)}
                 for g, v in sorted(rel.items(), key=lambda kv: np.mean(kv[1]))]
    agree = []
    bl = list(orders)
    for i in range(len(bl)):
        for j in range(i + 1, len(bl)):
            a, b = orders[bl[i]], orders[bl[j]]
            common = [g for g in a if g in b]
            if len(common) < 3:
                continue
            ra, rb = [a.index(g) for g in common], [b.index(g) for g in common]
            conc = disc = 0
            for x in range(len(common)):
                for y in range(x + 1, len(common)):
                    s = (ra[x] - ra[y]) * (rb[x] - rb[y])
                    conc += s > 0
                    disc += s < 0
            agree.append({"books": [bl[i], bl[j]], "shared_gushehs": len(common),
                          "tau": round((conc - disc) / max(1, conc + disc), 3)})
    return {"scope": scope(es, matched), "orders": orders, "agreement": sorted(agree, key=lambda r: -r["tau"]),
            "consensus": consensus}
