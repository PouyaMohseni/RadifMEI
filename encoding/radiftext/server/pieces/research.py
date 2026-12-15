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
# each book's transcriber and narration (the master whose radif it is; else its narrator), from the edition model
# (osf_upload/radif_model.json, written here by build.py)
try:
    BOOK_META = json.loads(Path(__file__).with_name("book_meta.json").read_text())
except (OSError, ValueError):
    BOOK_META = {}
MAX_GROUPS = 2000
SEYIR_MAX_PARTS = 40
MOTIF_MIN_PIECES = 2
SEARCH_LEN = (3, 16)
MAX_PLACES = 20000  # a search's places (book, gusheh, page, system): as many as are asked for, up to this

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
    __slots__ = ("id", "updated", "meta", "q", "beats", "grace", "spell", "page", "system", "signs", "systems", "timed",
                 "feat", "syl", "poem")


_index = {}
_lock = threading.Lock()


def corpus_qs():
    from .models import Piece
    return Piece.objects.filter(owner__is_superuser=True, book__isnull=False, gusheh__isnull=False, example__isnull=True)


def _head(rt, key):
    m = re.search(r"(?m)^" + key + r":[ \t]*(.+)$", rt or "")
    return m.group(1).strip() if m else ""


def _meta(p):
    bm = BOOK_META.get(p.book.name) or {}
    return {"book": p.book.name, "year": p.book.year, "instrument": p.book.instrument or "", "school": p.book.school or "",
            "transcriber": bm.get("transcriber") or "", "narration": bm.get("narration") or "",
            "poet": _head(p.rt, "poet"), "poem": _head(p.rt, "poem"),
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
    e.syl = {i: n[10] for i, n in enumerate(notes) if len(n) > 10 and n[10]}
    e.poem = {i: n[11] for i, n in enumerate(notes) if len(n) > 11 and n[11]}
    e.systems, e.timed = (ix or {}).get("systems", 0), bool((ix or {}).get("timed"))
    e.meta["measured"] = "measured" if e.timed else "free"
    e.meta["gusheh_merged"] = gusheh_key(e.meta["gusheh"])
    e.feat = {}
    return e


_seen = {"agg": None}


def entries():
    """Every corpus piece, indexed and up to date: a piece saved, added or taken away since the last question is read
    again (how many pieces there are and when the last was saved say whether anything changed: one small query)."""
    from django.db.models import Count, Max
    with _lock:
        agg = corpus_qs().aggregate(n=Count("id"), t=Max("updated_at"))
        if _index and agg == _seen["agg"]:
            return list(_index.values())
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
        _seen["agg"] = agg
        return list(_index.values())


def reset():
    with _lock:
        _index.clear()


# ---------------------------------------------------------------------------------------------------------------
# names and filters

def norm(s):
    s = unicodedata.normalize("NFKD", str(s or ""))
    return re.sub(r"[\W_]+", "", "".join(c for c in s if not unicodedata.combining(c)).lower())  # any script's letters


FIELDS = ("book", "year", "instrument", "school", "transcriber", "narration", "mode", "kind", "gusheh", "gusheh_merged",
          "proofread", "measured")
FILTER_KEYS = {"book", "books", "mode", "modes", "gusheh", "gushehs", "gusheh_like", "instrument", "school", "kind",
               "transcriber", "narration",
               "year_min", "year_max", "proofread_only", "exclude_books", "exclude_gushehs", "measured"}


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
                        ("instrument", ("instrument",)), ("school", ("school",)), ("kind", ("kind",)),
                        ("transcriber", ("transcriber",)), ("narration", ("narration",))):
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
    like = _as_list(f.get("gusheh_like"))
    if like:
        keys = {gusheh_key(w) for w in like}
        matched["gusheh_like"] = sorted({e.meta["gusheh"] for e in es if e.meta["gusheh_merged"] in keys})
        es = [e for e in es if e.meta["gusheh_merged"] in keys]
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
    if f.get("measured") not in (None, ""):
        m = str(f["measured"]).lower()
        if m not in ("measured", "free", "true", "false"):
            raise Bad("measured: measured (a time signature is printed) or free.")
        want = "measured" if m in ("measured", "true") else "free"
        es = [e for e in es if e.meta["measured"] == want]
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


def merged_name(grp):
    """How a merged gusheh is shown: its commonest Latin spelling (else its commonest), and how many spellings."""
    c = Counter(e.meta["gusheh"] for e in grp)
    latin = [n for n, _ in c.most_common() if not any("\u0600" <= ch <= "\u06ff" for ch in n)]
    name = (latin or [c.most_common(1)[0][0]])[0]
    return name + (f" (+{len(c) - 1} spellings)" if len(c) > 1 else "")


def grouped(es, by):
    g = defaultdict(list)
    for e in es:
        g[group_key(e, by)].append(e)
    if "gusheh_merged" in by:
        k = by.index("gusheh_merged")
        names = {}
        for key, grp in g.items():
            names.setdefault(key[k], []).extend(grp)
        names = {sk: merged_name(grp) for sk, grp in names.items()}
        g = {key[:k] + (names[key[k]],) + key[k + 1:]: grp for key, grp in g.items()}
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


def query(f=None, group_by=None, metrics=None, sort=None, limit=50, notes=None, _all=False):
    """Count, sum and compare anything per piece, grouped as asked. Metrics are the names in METRICS, the per-piece
    measures in PIECE_METRICS (the group's mean over its pieces), 'sign:<name>' (how many times the sign is written)
    or 'sign_rate:<name>' (per 100 notes), and with a note filter (`notes`) matching_notes and matching_share (the
    notes that pass it, and their share of the notes)."""
    es, matched = select(entries(), f)
    by = check_group(group_by)
    metrics = _as_list(metrics) or ["pieces", "gushehs", "notes"]
    for m in metrics:
        check_metric(m)
    nf = check_notes(notes)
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
            elif m in ("matching_notes", "matching_share"):
                k = sum(len(note_rows(e, nf)) for e in grp)
                row[m] = k if m == "matching_notes" else (round(k / notes, 4) if notes else 0)
            elif m in PIECE_METRICS:
                v = [x for x in (PIECE_METRICS[m][0](e) for e in grp) if x is not None]
                row[m] = round(float(np.mean(v)), 3) if v else None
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
    return {"scope": scope(es, matched), "group_by": by, "groups": total,
            "rows": rows if _all else rows[:max(1, min(int(limit or 50), MAX_GROUPS))]}


def values(field, f=None, limit=100):
    """The values a field takes (books, modes, gushehs ...) with how many pieces and proofread pieces each has; also
    'sign' (every sign written, with its family) and 'pitch' (every spelled pitch)."""
    es, matched = select(entries(), f)
    if field in FIELDS:
        c = Counter(e.meta[field] for e in es)
        pr = Counter(e.meta[field] for e in es if e.meta["proofread"])
        rows = [{"value": v, "pieces": n, "proofread_pieces": pr[v]} for v, n in c.most_common()]
        if field == "gusheh_merged":
            grp = defaultdict(list)
            for e in es:
                grp[e.meta["gusheh_merged"]].append(e)
            rows = [{"value": merged_name(g), "pieces": len(g), "proofread_pieces": sum(e.meta["proofread"] for e in g),
                     "books": len({e.meta["book"] for e in g}), "in": sorted({e.meta["mode"] for e in g}),
                     "spellings": sorted({e.meta["gusheh"] for e in g})[:12]}
                    for g in sorted(grp.values(), key=len, reverse=True)]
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
    return {"scope": scope(es, matched), "field": field, "count": len(rows), "values": rows[:max(1, min(int(limit or 100), 5000))]}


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
                        shares={k: round(v / tot, 4) for k, v in c.most_common(max(1, min(int(top or 30), 500)))}))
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
        for s, k in c.most_common(max(1, min(int(top or 40), 500))):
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
                 "signs": dict(which[p].most_common(6))} for p, n in total.most_common(max(1, min(int(top or 20), 500)))]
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
            for m, n in c.most_common() if len(pieces[m]) >= min_pieces][:max(1, min(int(top or 20), 500))]
    return {"scope": scope(es, matched), "unit": unit, "length": length, "min_pieces": min_pieces, "motifs": rows}


NOTE_TOKEN = re.compile(r"([A-Ga-g])(bb|##|[#bksnx])?(-?\d)?")
SPELL = re.compile(r"([A-G])(bb|##|[#bks])?(-?\d+)")


def _parse_query(text):
    """A melody as notes (D5 C5 Bk4; a note without its octave or accidental matches any: A, Bk), intervals in quarter
    tones (-4 -4 +2) or a contour (u d d); * any note or step. Its kind and its steps (None: any)."""
    toks = str(text or "").replace(",", " ").split()
    if not toks or all(t == "*" for t in toks):
        raise Bad("Give a melody: notes (D5 C5 Bk4), intervals in quarter tones (-4 -4 +2), or a contour (u d d); * for any.")
    if all(t.lower() in ("u", "d", "=", "*") for t in toks):
        return "contour", [None if t == "*" else t.lower() for t in toks]
    if all(t == "*" or re.fullmatch(r"[+-]?\d+", t) for t in toks):
        return "interval", [None if t == "*" else int(t) for t in toks]
    notes = []
    for t in toks:
        if t == "*":
            notes.append(None)
            continue
        m = NOTE_TOKEN.fullmatch(t)
        if not m:
            raise Bad(f"Cannot read {t!r}: notes as D5, Bk4 (koron), Fs4 (sori), Eb5, F#4 (A: any octave), * any.")
        acc = {"x": "##", "n": ""}.get(m.group(2), m.group(2))
        notes.append((m.group(1).upper(), acc, int(m.group(3)) if m.group(3) else None))
    return "notes", notes


def _q_of(note):
    """A full note's pitch in quarter tones (None if its octave is not given)."""
    L, acc, o = note
    if o is None:
        return None
    return (o * 12 + STEP[L]) * 2 + {"bb": -4, "##": 4, "b": -2, "#": 2, "k": -1, "s": 1, "": 0, None: 0}[acc]


def _note_ok(spell, tok):
    """Whether a written note (its spelling, Bk4) is the note asked for (a letter, and its accidental and octave when given)."""
    if tok is None:
        return True
    m = SPELL.fullmatch(spell)
    if not m:
        return False
    L, acc, o = tok
    return m.group(1) == L and (acc is None or (m.group(2) or "") == acc) and (o is None or int(m.group(3)) == o)


def find_melody(query_text, f=None, match="exact", ignore_grace=True, merge_repeats=False, limit=200, group_by=None):
    """Where a melody occurs: notes at their pitch (a note without its octave or accidental matches any; with
    match="transposed", the notes' intervals at any pitch), intervals, or a contour, optionally within a quarter tone
    (match="close"); * any note or step. Only places are returned (book, gusheh, page, system), never the notes around
    them. With group_by, how often it occurs in each group (per 1,000 notes)."""
    es, matched = select(entries(), f)
    gb = check_group(group_by)
    kind, steps = _parse_query(query_text)
    n_notes = len(steps) if kind == "notes" else len(steps) + 1
    if not 2 <= n_notes <= SEARCH_LEN[1]:
        raise Bad(f"A melody of 2 to {SEARCH_LEN[1]} notes.")
    if match not in ("exact", "close", "transposed"):
        raise Bad("match: exact, close (within a quarter tone) or transposed (notes at any pitch).")
    if kind == "notes" and match != "exact":  # by their intervals: each note's pitch is needed
        qs = [_q_of(t) if t else None for t in steps]
        if any(t and q is None for t, q in zip(steps, qs)):
            raise Bad("For transposed or close, give each note its octave (Ak4), or give intervals.")
        kind, steps = "interval", [None if a is None or b is None else b - a for a, b in zip(qs, qs[1:])]
    tol = 1 if match == "close" else 0
    hits, per_e = [], Counter()
    for e in es:
        idx = _melody(e, ignore_grace)
        q = e.q[idx].astype(int)
        if merge_repeats and len(q):
            keep = np.concatenate([[True], np.diff(q) != 0])
            idx, q = idx[keep], q[keep]
        if kind == "notes":
            L = len(steps)
            sp = [e.spell[int(i)] for i in idx]
            for i in range(len(idx) - L + 1):
                if all(_note_ok(sp[i + j], t) for j, t in enumerate(steps)):
                    hits.append(_place(e, int(idx[i])))
                    per_e[e.id] += 1
            continue
        d = np.diff(q)
        L = len(steps)
        for i in range(len(d) - L + 1):
            w = d[i:i + L]
            ok = True
            for j, st in enumerate(steps):
                if st is None:
                    continue
                if kind == "contour":
                    if np.sign(w[j]) != {"u": 1, "d": -1, "=": 0}[st]:
                        ok = False
                        break
                elif abs(int(w[j]) - st) > tol:
                    ok = False
                    break
            if ok:
                hits.append(_place(e, int(idx[i])))
                per_e[e.id] += 1
    return _found(es, matched, {"kind": kind, "notes": n_notes, "match": match}, hits, per_e, limit, gb)


def _place(e, i):
    pages, pix = e.page
    return {"piece": e.id, "book": e.meta["book"], "mode": e.meta["mode"], "gusheh": e.meta["gusheh"],
            "page": pages[pix[i]] if len(pix) else e.meta["page"], "system": int(e.system[i]), "proofread": e.meta["proofread"]}


def _found(es, matched, query, hits, per_e, limit, gb):
    """A search's answer: how many places, by gusheh, the first places, and with group_by how often per group."""
    per = Counter((h["book"], h["mode"], h["gusheh"]) for h in hits)
    out = {"scope": scope(es, matched), "query": query, "matches": len(hits),
           "by_gusheh": [{"book": b, "mode": m, "gusheh": g, "times": n} for (b, m, g), n in per.most_common(1000)],
           "places": hits[:max(1, min(int(limit or 200), MAX_PLACES))]}
    if gb:
        rows = []
        for key, grp in grouped(es, gb)[:MAX_GROUPS]:
            n = sum(int((~e.grace).sum()) for e in grp)
            k = sum(per_e[e.id] for e in grp)
            rows.append(dict(label(key, gb), pieces=len(grp), pieces_with=sum(per_e[e.id] > 0 for e in grp), matches=k, notes=n,
                             per_1000_notes=round(1000 * k / n, 2) if n else 0))
        out["by_group"] = rows
    return out


def _sign_names(names):
    """A note's signs as they are asked for: riz, tekiyeh, staccato (radif:riz and western:staccato are the same)."""
    return {x.split(":", 1)[1] if x.split(":", 1)[0] in ("radif", "western") else x for x in names}


def find_signs(query_text, f=None, ignore_grace=True, limit=200, group_by=None):
    """Where notes in a row carry these signs: one word a note, a sign's name (tekiyeh, riz, rast, chap, dorrab,
    staccato, trill ...), names joined by | for either (riz|dorrab) and by + for both on one note (tekiyeh+riz), * any
    note, - a note with no sign. "tekiyeh * riz":
    a tekiyeh, any note, then a riz. Only places are returned."""
    es, matched = select(entries(), f)
    gb = check_group(group_by)
    toks = str(query_text or "").replace(",", " ").split()
    if not 1 <= len(toks) <= SEARCH_LEN[1]:
        raise Bad(f"Give 1 to {SEARCH_LEN[1]} notes' signs: tekiyeh riz, rast * chap, riz|dorrab, - (no sign).")
    known = {n for e in es for ss in e.signs.values() for n in _sign_names(ss)}
    pat = []
    for t in toks:
        if t in ("*", "-"):
            pat.append(t)
            continue
        # | either, + both on the same note: riz|dorrab, tekiyeh+riz, tekiyeh+riz|dorrab
        alts = [frozenset(norm(x) for x in a.split("+") if x) for a in t.split("|") if a]
        names = {norm(k) for k in known}
        bad = [x for a in alts for x in a if x not in names]
        if bad:
            raise Bad(f"No sign named {bad[0]!r} in this scope; values(field='sign') lists them.")
        pat.append(alts)
    if all(x in ("*", "-") for x in pat):
        raise Bad("Name one sign at least.")
    hits, per_e = [], Counter()
    for e in es:
        idx = _melody(e, ignore_grace)
        have = [{norm(n) for n in _sign_names(e.signs.get(int(i), ()))} for i in idx]
        for i in range(len(idx) - len(pat) + 1):
            if all(x == "*" or (x == "-" and not have[i + j]) or (isinstance(x, list) and any(a <= have[i + j] for a in x))
                   for j, x in enumerate(pat)):
                hits.append(_place(e, int(idx[i])))
                per_e[e.id] += 1
    return _found(es, matched, {"signs": toks, "notes": len(pat)}, hits, per_e, limit, gb)


RHYTHM_WORDS = {"1": 4, "whole": 4, "2": 2, "half": 2, "4": 1, "quarter": 1, "8": .5, "eighth": .5, "16": .25, "16th": .25,
                "32": .125, "32nd": .125, "64": .0625, "64th": .0625}


def find_rhythm(query_text, f=None, limit=200, group_by=None):
    """Where a rhythm occurs: note values in a row, as numbers (4 a quarter, 8 an eighth, 16 a 16th, 2 a half; a dot
    after one dots it: 8. 16 4) or words (quarter, eighth), * any value. Grace notes are left out; written lengths
    (a tuplet's notes match only *). Only places are returned."""
    es, matched = select(entries(), f)
    gb = check_group(group_by)
    toks = str(query_text or "").replace(",", " ").split()
    if not 2 <= len(toks) <= SEARCH_LEN[1]:
        raise Bad(f"Give 2 to {SEARCH_LEN[1]} note values: 8 16 16 4, 8. 16, quarter eighth eighth.")
    pat = []
    for t in toks:
        if t == "*":
            pat.append(None)
            continue
        m = re.fullmatch(r"([a-z0-9]+)(\.*)", t.lower())
        if not m or m.group(1) not in RHYTHM_WORDS:
            raise Bad(f"Cannot read {t!r}: note values as 4 (quarter), 8, 16, 2, 1, a dot after one dots it (8.), * any.")
        v, d = RHYTHM_WORDS[m.group(1)], len(m.group(2))
        pat.append(v * (2 - 0.5 ** d))
    hits, per_e = [], Counter()
    for e in es:
        idx = _melody(e, True)
        b = e.beats[idx]
        for i in range(len(idx) - len(pat) + 1):
            if all(x is None or abs(float(b[i + j]) - x) < 1e-3 for j, x in enumerate(pat)):
                hits.append(_place(e, int(idx[i])))
                per_e[e.id] += 1
    return _found(es, matched, {"rhythm": toks, "notes": len(pat)}, hits, per_e, limit, gb)


_FA = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ة": "ه", "أ": "ا", "إ": "ا", "آ": "ا", "ؤ": "و", "ۀ": "ه"})


def text_key(t):
    """Text as it is searched: no accents, case, spaces, hyphens or marks; Persian letters in one form (ي ی, ك ک)."""
    t = unicodedata.normalize("NFKD", str(t or "").translate(_FA))
    t = "".join(ch for ch in t if not unicodedata.combining(ch)).lower()
    return "".join(ch for ch in t if ch.isalnum())


_TRANSLIT = (("ġ", "gh"), ("ḡ", "gh"), ("š", "sh"), ("č", "ch"), ("ž", "zh"), ("ʿ", ""), ("ʾ", ""), ("’", ""), ("'", ""))
SKEL_MIN = 3  # a query matches across scripts (by its consonants) only with this many consonants or more


def text_skel(t):
    """Text by its consonants, the same in Persian script and in transliteration (نظر, na zar, nazar: nzr), as gusheh
    names are merged (skeleton): what lets a Persian query find Latin syllables and the other way round."""
    t = str(t or "").lower()
    for a, b in _TRANSLIT:
        t = t.replace(a, b)
    return skeleton(t)


def _runs(items, key):
    """Text pieces joined into one run, and for each of its characters the item it came from."""
    run, owner = "", []
    for n, x in enumerate(items):
        k = key(x)
        run += k
        owner.extend([n] * len(k))
    return run, owner


def _finds(run, q):
    """Where q is in run, without overlaps."""
    out, at = [], run.find(q) if q else -1
    while at >= 0:
        out.append(at)
        at = run.find(q, at + len(q))
    return out


def _text_index(e):
    """A piece's text as it is searched, made once (until the piece changes): its syllables as one run, exact and by
    consonants, with the note each character came from; its words likewise; and its poem lines' two forms."""
    if "text" not in e.feat:
        notes = sorted(e.syl)
        ws = _words(e)
        e.feat["text"] = {
            "notes": notes,
            "syl": {k: _runs(notes, lambda i: f(e.syl[i].rstrip("-"))) for k, f in (("exact", text_key), ("close", text_skel))},
            "words": {k: _runs(ws, lambda w: f(w[0])) for k, f in (("exact", text_key), ("close", text_skel))},
            "poem": {i: (text_key(line), text_skel(line)) for i, line in e.poem.items()}}
    return e.feat["text"]


def _parts(text):
    """A query's parts joined by +, each as it is searched (exact, and by consonants when it has three or more)."""
    out = []
    for x in str(text or "").split("+"):
        k, sk = text_key(x), text_skel(x)
        if k:
            out.append((k, sk if len(sk) >= SKEL_MIN else ""))
    return out


def _lines_of(e, where):
    """A piece's lines: each printed poem line, and the words sung on each printed line of music; (in, its first
    note, exact form, consonants)."""
    tx = _text_index(e) if (e.syl or e.poem) else None
    if not tx:
        return []
    if "lines" not in tx:
        out = [("poem", i, k, sk) for i, (k, sk) in sorted(tx["poem"].items())]
        byline = defaultdict(list)
        for w, i, sy in _words(e):
            byline[sy].append((w, i))
        for sy, xs in sorted(byline.items()):
            t = " ".join(w for w, _ in xs)
            out.append(("sung", xs[0][1], text_key(t), text_skel(t)))
        tx["lines"] = out
    return [x for x in tx["lines"] if where == "both" or x[0] == where]


def find_text(query_text, f=None, where="both", limit=200, group_by=None):
    """Where words of a poem are: in the syllables sung under the notes (written as the book writes them, Persian or
    Latin; a word's syllables are joined, so "beruye" finds be-rū-ye), or in a line of the poem printed under the
    music (where="sung", "poem" or "both"). Accents, spaces and Persian letter forms do not matter. Only places are
    returned, with in: sung or poem. A query of three consonants or more also finds the same words in the other script
    (نظر finds na zar, nazar finds نظر), after the exact matches, each marked close: true. Parts joined by + must all be
    in one line, in any order ("دل + عشق": a printed line, or the words sung on one printed line of music)."""
    es, matched = select(entries(), f)
    gb = check_group(group_by)
    if where not in ("both", "sung", "poem"):
        raise Bad("where: sung, poem or both.")
    q = text_key(query_text)
    if len(q) < 2:
        raise Bad("Give a word or a few (two letters at least).")
    parts = _parts(query_text)
    if len(parts) > 1:  # words + words: a line (printed, or sung on one printed line) that has every part
        hits, per_e = [], Counter()
        for e in es:
            for kind, i, k, sk in _lines_of(e, where):
                ok = [(pk in k) or (ps and ps in sk) for pk, ps in parts]
                if all(ok):
                    hits.append(dict(_place(e, i), **{"in": kind}, **({} if all(pk in k for pk, _ in parts) else {"close": True})))
                    per_e[e.id] += 1
        hits.sort(key=lambda h: bool(h.get("close")))
        return _found(es, matched, {"text": str(query_text), "where": where, "all_of": [str(x) for x in str(query_text).split("+")]}, hits, per_e, limit, gb)
    qs = text_skel(query_text)
    qs = qs if len(qs) >= SKEL_MIN else ""
    hits, close, per_e = [], [], Counter()
    for e in es:
        seen = set()
        if not e.syl and not e.poem:
            continue
        tx = _text_index(e)
        if where in ("both", "sung") and e.syl:
            notes = tx["notes"]
            for kind, q_ in (("exact", q), ("close", qs)):
                if not q_:
                    continue
                run, owner = tx["syl"][kind]
                for at in _finds(run, q_):
                    i = notes[owner[at]]
                    if i in seen:
                        continue
                    seen.add(i)
                    (hits if kind == "exact" else close).append(dict(_place(e, i), **{"in": "sung"}, **({"close": True} if kind == "close" else {})))
                    per_e[e.id] += 1
        if where in ("both", "poem"):
            for i, line in sorted(e.poem.items()):
                key, sk = tx["poem"][i]
                n = key.count(q)
                for _ in range(n):
                    hits.append(dict(_place(e, i), **{"in": "poem"}))
                    per_e[e.id] += 1
                if not n and qs and qs in sk:
                    close.append(dict(_place(e, i), **{"in": "poem", "close": True}))
                    per_e[e.id] += 1
    hits += close
    return _found(es, matched, {"text": str(query_text), "where": where}, hits, per_e, limit, gb)


def _words(e):
    """A piece's sung words, its syllables joined ("na-" "zar" is nazar): [(word, first note, its printed line)]."""
    if "words" not in e.feat:
        out, cur, at = [], "", None
        for i in sorted(e.syl):
            t = e.syl[i]
            if at is None:
                at = i
            if t.endswith("-"):
                cur += t[:-1]
                continue
            out.append((cur + t, at, int(e.system[at])))
            cur, at = "", None
        if cur:
            out.append((cur, at, int(e.system[at])))
        e.feat["words"] = out
    return e.feat["words"]


POEM_PHRASE = 7  # a sung match is shown with the words after it, this many words in all


def poem_lines(query_text=None, f=None, where="both", limit=20):
    """The poems of the corpus, indexed: lines printed under the music and lines sung under the notes (a word's
    syllables joined: na-zar is nazar), the same line in several pieces counted once, with the books and gushehs it is
    in. With a query (a few letters or words, Persian or Latin, accents and spaces aside): the lines that have it, those
    that begin with it first, then those in the most books (a sung match with the words that follow it); without, the
    lines in the most books. A query of three consonants or more also finds lines in the other script (نظر finds na zar),
    after the others, marked close. For the site's autocomplete and for questions such as which verses avazes share."""
    es, matched = select(entries(), f)
    if where not in ("both", "sung", "poem"):
        raise Bad("where: sung, poem or both.")
    q = text_key(query_text) if query_text else ""
    if query_text and len(q) < 2:
        raise Bad("Give two letters at least.")
    qs = text_skel(query_text) if query_text else ""
    qs = qs if len(qs) >= SKEL_MIN else ""
    parts = _parts(query_text) if query_text else []
    lines = {}

    def add(text, kind, e, i, close=False):
        k = text_key(text)
        if not k:
            return
        x = lines.setdefault(k, {"text": text, "in": set(), "pieces": set(), "books": set(), "places": [], "poets": set(), "close": close})
        x["close"] = x["close"] and close
        x["in"].add(kind)
        x["pieces"].add(e.id)
        x["books"].add(e.meta["book"])
        if e.meta.get("poet"):
            x["poets"].add(e.meta["poet"])
        p = _place(e, i)
        key = (p["book"], p["mode"], p["gusheh"])
        if not any((y["book"], y["mode"], y["gusheh"]) == key for y in x["places"]):
            x["places"].append(dict(p, **{"in": kind}))

    for e in es:
        if not e.syl and not e.poem:
            continue
        if len(parts) > 1:  # every part in one line
            for kind, i, k, sk in _lines_of(e, where):
                if all((pk in k) or (ps and ps in sk) for pk, ps in parts):
                    text = e.poem[i] if kind == "poem" else " ".join(w for w, j, _ in _words(e) if int(e.system[j]) == int(e.system[i]))
                    add(text, kind, e, i, close=not all(pk in k for pk, _ in parts))
            continue
        tx = _text_index(e)
        if where in ("both", "poem"):
            for i, line in sorted(e.poem.items()):
                key, sk = tx["poem"][i]
                if not q or q in key:
                    add(line, "poem", e, i)
                elif qs and qs in sk:
                    add(line, "poem", e, i, close=True)
        if where in ("both", "sung") and e.syl:
            ws = _words(e)
            if q:
                for kind, q_, close in (("exact", q, False), ("close", qs, True)):
                    if not q_:
                        continue
                    run, owner = tx["words"][kind]
                    for start in _finds(run, q_):
                        w0, w1 = owner[start], owner[start + len(q_) - 1]
                        add(" ".join(w for w, _, _ in ws[w0:max(w1 + 1, w0 + POEM_PHRASE)]), "sung", e, ws[w0][1], close)
            else:  # each printed line's sung words
                byline = defaultdict(list)
                for w, i, sy in ws:
                    byline[sy].append((w, i))
                for sy, xs in byline.items():
                    add(" ".join(w for w, _ in xs), "sung", e, xs[0][1])
    rows = sorted(lines.items(), key=lambda kv: (kv[1]["close"], not (q and kv[0].startswith(q)), -len(kv[1]["books"]), -len(kv[1]["pieces"]), kv[1]["text"]))
    out = [{"text": x["text"], "in": sorted(x["in"]), "close": x["close"], "books": len(x["books"]), "pieces": len(x["pieces"]),
            "poets": sorted(x["poets"]), "gushehs": x["places"][:60]}
           for _, x in rows[:max(1, min(int(limit or 20), 2000))]]
    return {"scope": scope(es, matched), "query": query_text or "", "lines": len(lines), "found": out}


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
    return {"what": "Printed radifs (Iranian music), transcribed as RadifText and encoded in MEI: each gusheh of each "
                    "book is a piece. Answers are counts, shares and places; no piece's text or notes in order are given.",
            "scope": scope(es), "gushehs": len({(e.meta["mode"], e.meta["gusheh"]) for e in es}),
            "modes": len({e.meta["mode"] for e in es}), "notes": int(sum(int((~e.grace).sum()) for e in es)),
            "fields": list(FIELDS), "filters": sorted(FILTER_KEYS),
            "metrics": list(METRICS) + ["sign:<name>", "sign_rate:<name>", "matching_notes", "matching_share"],
            "piece_metrics": {k: v[1] for k, v in PIECE_METRICS.items()},
            "note_features": NOTE_FEATURES,
            "note_filter": "notes={feature: value or [values], min_beats, max_beats}: note_table, query, correlate and "
                           "difference count only the notes that pass it",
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
    top = max(1, min(int(top or 15), 500))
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


# ---------------------------------------------------------------------------------------------------------------
# lego: every note's features, a note filter, per-piece measures, and generic tools that combine them (a table of
# note features, a pivot, a correlation, a difference with its significance, transitions, name variants)

NOTE_FEATURES = {
    "pitch": "spelled as written (Bk4)",
    "pitch_class": "spelled, without the octave (Bk)",
    "degree": "quarter tones from the piece's ending note (+8 a major third above it)",
    "value": "the written note value (quarter, dotted eighth, 16th ...)",
    "length_rel": "shorter, same or longer than the piece's median note",
    "interval_in": "the interval from the note before, quarter tones (+4, -3; start for the first note)",
    "interval_out": "the interval to the next note (end for the last note)",
    "step_in": "the interval from the note before, named with its direction (down three-quarter tone)",
    "step_out": "the interval to the next note, named",
    "contour_in": "up, down or same from the note before",
    "contour_out": "up, down or same to the next note",
    "sign": "each sign the note carries (several per note; none)",
    "sign_family": "radif, western or unexplained (none)",
    "signed": "yes or no",
    "prev_sign": "the signs on the note before (none)",
    "next_sign": "the signs on the note after (none)",
    "position": "where in the piece, by written length: 1/5 (first fifth) to 5/5",
    "line_place": "the note's place in its printed line: first, middle, last (only for a one-note line)",
    "register": "low, middle or high third of the piece's range",
}
MULTI = {"sign", "sign_family", "prev_sign", "next_sign"}
_SHARED = {}
SEQUENTIAL = {"interval_in", "interval_out", "step_in", "step_out", "contour_in", "contour_out", "prev_sign", "next_sign"}


def _dir_name(d):
    return ("up " if d > 0 else "down " if d < 0 else "") + interval_name(d)


def _signs_at(e, i):
    return tuple(sorted({s.partition(":")[2] for s in e.signs.get(int(i), ())})) or ("none",)


def note_feature(e, name):
    """One feature for each melody note (grace notes apart) of a piece, kept with the piece."""
    if name in e.feat:
        return e.feat[name]
    idx = _melody(e)
    n = len(idx)
    q = e.q[idx].astype(int)
    b = e.beats[idx].astype(float)
    d = np.diff(q)
    if name == "pitch":
        v = [e.spell[i] for i in idx]
    elif name == "pitch_class":
        v = [re.sub(r"-?\d+$", "", e.spell[i]) for i in idx]
    elif name == "degree":
        f = final_q(e)
        v = [f"{int(x) - f:+d}" for x in q] if f is not None else ["?"] * n
    elif name == "value":
        v = [_value_name(float(x), False) for x in b]
    elif name == "length_rel":
        med = float(np.median(b)) if n else 0
        v = ["shorter" if x < med - 1e-6 else "longer" if x > med + 1e-6 else "same" for x in b]
    elif name in ("interval_in", "step_in", "contour_in"):
        fn = {"interval_in": lambda x: f"{int(x):+d}", "step_in": _dir_name,
              "contour_in": lambda x: "up" if x > 0 else "down" if x < 0 else "same"}[name]
        v = (["start"] + [fn(x) for x in d]) if n else []
    elif name in ("interval_out", "step_out", "contour_out"):
        fn = {"interval_out": lambda x: f"{int(x):+d}", "step_out": _dir_name,
              "contour_out": lambda x: "up" if x > 0 else "down" if x < 0 else "same"}[name]
        v = ([fn(x) for x in d] + ["end"]) if n else []
    elif name == "sign":
        v = [_signs_at(e, i) for i in idx]
    elif name == "sign_family":
        v = [tuple(sorted({sign_family(s)[0] for s in e.signs.get(int(i), ())})) or ("none",) for i in idx]
    elif name == "signed":
        v = ["yes" if e.signs.get(int(i)) else "no" for i in idx]
    elif name == "prev_sign":
        s = note_feature(e, "sign")
        v = [("none",)] + s[:-1] if n else []
    elif name == "next_sign":
        s = note_feature(e, "sign")
        v = s[1:] + [("none",)] if n else []
    elif name == "position":
        tot = b.sum()
        start = (np.concatenate([[0], np.cumsum(b)[:-1]]) / tot) if tot > 0 else (np.arange(n) / max(1, n))
        v = [f"{min(4, int(x * 5)) + 1}/5" for x in start]
    elif name == "line_place":
        sysn, pg = e.system[idx], e.page[1][idx] if len(e.page[1]) else np.zeros(n, dtype=np.int16)
        v = []
        for k in range(n):
            first = k == 0 or sysn[k - 1] != sysn[k] or pg[k - 1] != pg[k]
            last = k == n - 1 or sysn[k + 1] != sysn[k] or pg[k + 1] != pg[k]
            v.append("only" if first and last else "first" if first else "last" if last else "middle")
    elif name == "register":
        lo, hi = (int(q.min()), int(q.max())) if n else (0, 0)
        span = hi - lo
        v = ["middle" if span == 0 else "low" if x < lo + span / 3 else "high" if x > hi - span / 3 else "middle" for x in q]
    else:
        raise Bad(f"Unknown note feature {name!r}; features: {sorted(NOTE_FEATURES)}.")
    v = [_SHARED.setdefault(x, x) for x in v]  # one object per distinct value: the cache stays small
    e.feat[name] = v
    return v


def _feat_key(name, v):
    v = str(v).strip()
    if name in ("degree", "interval_in", "interval_out") and re.fullmatch(r"\d+", v):
        return "+" + v
    if name in ("sign", "prev_sign", "next_sign"):
        return norm(v)
    return v.lower()


def check_notes(notes):
    """A note filter: {feature: value or [values], ..., "min_beats": x, "max_beats": y}; a note passes when each
    feature has one of the values (for a sign feature: carries one of them)."""
    if not notes:
        return None
    if not isinstance(notes, dict):
        raise Bad("notes: an object such as {\"sign\": \"tekiyeh\", \"contour_in\": \"down\"}.")
    out = {}
    for k, v in notes.items():
        if k in ("min_beats", "max_beats"):
            try:
                out[k] = float(v)
            except (TypeError, ValueError):
                raise Bad(f"{k}: a number of quarter notes.")
        elif k in NOTE_FEATURES:
            out[k] = {_feat_key(k, x) for x in _as_list(v)}
        else:
            raise Bad(f"Unknown note feature {k!r}; features: {sorted(NOTE_FEATURES)} and min_beats, max_beats.")
    return out


def note_rows(e, nf):
    """The melody positions (0 .. notes-1) of a piece's notes that pass a checked note filter."""
    n = len(_melody(e))
    keep = np.ones(n, dtype=bool)
    if not nf:
        return np.flatnonzero(keep)
    b = e.beats[_melody(e)]
    if "min_beats" in nf:
        keep &= b >= nf["min_beats"] - 1e-6
    if "max_beats" in nf:
        keep &= b <= nf["max_beats"] + 1e-6
    for k, want in nf.items():
        if k in ("min_beats", "max_beats"):
            continue
        vals = note_feature(e, k)
        if k in MULTI:
            keep &= np.array([any(_feat_key(k, x) in want for x in vs) for vs in vals], dtype=bool) if n else keep
        else:
            keep &= np.array([_feat_key(k, x) in want for x in vals], dtype=bool) if n else keep
    return np.flatnonzero(keep)


def _cells(e, name, rows):
    vals = note_feature(e, name)
    return [(vals[k] if name in MULTI else (vals[k],)) for k in rows]


def note_table(f=None, by=None, notes=None, group_by=None, top=20):
    """The general question about notes: how the notes that pass `notes` are spread over one note feature (each
    value's notes and share), or two (a cross-table: counts, each row's shares, and lift, how much more often the
    pair occurs than if the two were unrelated; Cramér's V for the strength of the link). A note with several signs
    counts once under each. In a cross-table of two features, a cell found in one piece only is folded into
    "other"."""
    es, matched = select(entries(), f)
    gb = check_group(group_by)
    feats = _as_list(by)
    if not 1 <= len(feats) <= 2 or any(x not in NOTE_FEATURES for x in feats):
        raise Bad(f"by: one or two note features of {sorted(NOTE_FEATURES)}.")
    nf = check_notes(notes)
    top = max(1, min(int(top or 20), 500))
    out = []
    for key, grp in grouped(es, gb)[:MAX_GROUPS]:
        c, pieces, matched_notes = Counter(), defaultdict(set), 0
        for e in grp:
            rows = note_rows(e, nf)
            matched_notes += len(rows)
            if len(feats) == 1:
                for vs in _cells(e, feats[0], rows):
                    for v in vs:
                        c[v] += 1
            else:
                for a, bb in zip(_cells(e, feats[0], rows), _cells(e, feats[1], rows)):
                    for x in a:
                        for y in bb:
                            c[(x, y)] += 1
                            pieces[(x, y)].add(e.id)
        g = dict(label(key, gb), pieces=len(grp), notes=matched_notes)
        if len(feats) == 1:
            tot = sum(c.values()) or 1
            g["values"] = [{"value": v, "notes": n, "share": round(n / tot, 4)} for v, n in c.most_common(top)]
            g["other_values"] = max(0, len(c) - top)
        else:
            folded = Counter()
            for (x, y), n in c.items():
                if len(pieces[(x, y)]) < MOTIF_MIN_PIECES:
                    folded[("other", y)] += n
                else:
                    folded[(x, y)] += n
            rt, ct = Counter(), Counter()
            for (x, y), n in folded.items():
                rt[x] += n
                ct[y] += n
            R = [x for x, _ in rt.most_common(top) if x != "other"] + (["other"] if rt.get("other") else [])
            C = [y for y, _ in ct.most_common(12)]
            tot = sum(folded.values()) or 1
            M = [[folded.get((x, y), 0) for y in C] for x in R]
            g.update(rows=R, cols=C, counts=M,
                     row_share=[[round(v / (rt[x] or 1), 3) for v in row] for x, row in zip(R, M)],
                     lift=[[round(v * tot / ((rt[x] or 1) * (ct[y] or 1)), 2) if v else 0 for y, v in zip(C, row)]
                           for x, row in zip(R, M)],
                     row_totals=[rt[x] for x in R], col_totals=[ct[y] for y in C], cramers_v=_cramers_v(folded))
        out.append(g)
    return {"scope": scope(es, matched), "by": feats, "notes": notes or {}, "groups": out}


def _cramers_v(cells):
    rs, cs = sorted({x for x, _ in cells}), sorted({y for _, y in cells})
    if len(rs) < 2 or len(cs) < 2:
        return None
    M = np.array([[cells.get((x, y), 0) for y in cs] for x in rs], dtype=float)
    n = M.sum()
    if not n:
        return None
    E = M.sum(1, keepdims=True) @ M.sum(0, keepdims=True) / n
    chi2 = float(((M - E) ** 2 / np.where(E > 0, E, 1)).sum())
    return round(float((chi2 / (n * (min(M.shape) - 1))) ** 0.5), 3)


# per-piece measures (each piece one number), for query (a group's mean), correlate and difference

def _mel(e):
    idx = _melody(e)
    return idx, e.q[idx].astype(int), e.beats[idx].astype(float)


def _peak_position(e):
    idx, q, b = _mel(e)
    if not len(q) or b.sum() <= 0:
        return None
    k = int(np.argmax(q))
    return round(float(b[:k].sum() / b.sum()), 3)


def _shares(e, test):
    idx, q, b = _mel(e)
    d = np.diff(q)
    return round(float(np.mean(test(np.abs(d)))), 4) if len(d) else None


def _on(e, suffix):
    idx, q, b = _mel(e)
    if b.sum() <= 0:
        return None
    w = sum(float(b[k]) for k, i in enumerate(idx) if re.sub(r"-?\d+$", "", e.spell[i]).endswith(suffix))
    return round(w / float(b.sum()), 4)


PIECE_METRICS = {
    "year": (lambda e: e.meta["year"], "the book's year"),
    "peak_position": (_peak_position, "where the highest note first comes, by written length (0 start, 1 end)"),
    "first_degree": (lambda e: (int(_mel(e)[1][0]) - final_q(e)) if len(_mel(e)[1]) else None,
                     "the first note, in quarter tones from the ending note"),
    "mean_degree": (lambda e: (round(float((_mel(e)[1] * _mel(e)[2]).sum() / _mel(e)[2].sum()) - final_q(e), 2)
                               if _mel(e)[2].sum() > 0 else None), "the mean pitch by length, from the ending note"),
    "pitch_classes": (lambda e: len({re.sub(r"-?\d+$", "", e.spell[i]) for i in _melody(e)}) or None,
                      "how many pitch classes"),
    "koron_share": (lambda e: _on(e, "k"), "share of the length on koron notes"),
    "sori_share": (lambda e: _on(e, "s"), "share of the length on sori notes"),
    "step_share": (lambda e: _shares(e, lambda a: (a > 0) & (a <= 4)), "share of moves by a whole tone or less"),
    "leap_share": (lambda e: _shares(e, lambda a: a > 4), "share of moves wider than a whole tone"),
    "repeat_share": (lambda e: _shares(e, lambda a: a == 0), "share of moves that repeat the note"),
    "notes_per_beat": (lambda e: (round(int((~e.grace).sum()) / float(e.beats.sum()), 3) if e.beats.sum() > 0 else None),
                       "notes per quarter-note beat"),
    "grace_share": (lambda e: (round(int(e.grace.sum()) / len(e.q), 4) if len(e.q) else None), "share of grace notes"),
    "distinct_signs": (lambda e: len({s for ss in e.signs.values() for s in ss}), "how many different signs"),
}
NOT_NUMERIC = {"lowest", "highest", "final_notes", "pieces", "gushehs", "modes", "books", "proofread_pieces"}


def check_metric(m):
    if m in METRICS or m in PIECE_METRICS or m in ("matching_notes", "matching_share") \
            or re.match(r"^sign(_rate)?:[a-z0-9.\-]+$", m):
        return m
    raise Bad(f"Unknown metric {m!r}; metrics: {list(METRICS) + list(PIECE_METRICS)}, sign:<name>, sign_rate:<name>, "
              "and with a note filter matching_notes, matching_share.")


def piece_value(e, m, nf=None):
    """One piece's number for a metric."""
    check_metric(m)
    if m in NOT_NUMERIC:
        raise Bad(f"{m} is not a number per piece: use a measure such as notes, signs_per_100_notes, sign_rate:riz, "
                  f"{', '.join(list(PIECE_METRICS)[:4])} ...")
    if m in PIECE_METRICS:
        return PIECE_METRICS[m][0](e)
    if m in ("matching_notes", "matching_share"):
        k, n = len(note_rows(e, nf)), int((~e.grace).sum())
        return k if m == "matching_notes" else (k / n if n else None)
    x = features(e)
    n = x["notes"]
    if m == "timed_pieces":
        return x["timed"]
    if m in x and not isinstance(x[m], Counter):
        return x[m]
    if m == "signs_per_100_notes":
        return 100 * x["signs"] / n if n else None
    if m == "signed_notes_share":
        return x["signed_notes"] / n if n else None
    kind, _, name = m.partition(":")
    c = sum(x["sign_counts"].get(s, 0) for s in (f"radif:{name}", f"western:{name}"))
    return c if kind == "sign" else (100 * c / n if n else None)


def _piece_label(e):
    return f'{e.meta["book"]} / {e.meta["mode"]} / {e.meta["gusheh"]} (p. {e.meta["page"]})'


def _rank(x):
    o = np.argsort(x, kind="mergesort")
    r = np.empty(len(x))
    r[o] = np.arange(len(x))
    xs = np.asarray(x)[o]
    i = 0
    while i < len(xs):  # ties share their mean rank
        j = i
        while j + 1 < len(xs) and xs[j + 1] == xs[i]:
            j += 1
        r[o[i:j + 1]] = (i + j) / 2
        i = j + 1
    return r


def _pearson(x, y):
    if len(x) < 3 or np.std(x) == 0 or np.std(y) == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def correlate(f=None, x=None, y=None, by=None, notes=None):
    """Whether two measures go together: over pieces (by none), or over groups (by book, gusheh, year ...; each
    group's value as query gives it). Pearson's r, Spearman's rho, a permutation p for rho (how often shuffled data
    does as well), the slope, and the points (for groups) or the pieces at either end."""
    es, matched = select(entries(), f)
    nf = check_notes(notes)
    if not x or not y:
        raise Bad("Name two measures, x and y (e.g. x=\"year\", y=\"signs_per_100_notes\").")
    gb = check_group(by)
    if gb == ["piece"]:
        gb = []
    if not gb:
        pts = []
        for e in es:
            a, b = piece_value(e, x, nf), piece_value(e, y, nf)
            if a is not None and b is not None:
                pts.append((float(a), float(b), _piece_label(e)))
    else:
        for m in (x, y):
            if m in NOT_NUMERIC and m not in ("pieces", "gushehs", "modes", "books"):
                raise Bad(f"{m} is not a number.")
        rows = query(f, gb, [x, y], limit=MAX_GROUPS, notes=notes)["rows"]
        num = lambda v: v.get("mean") if isinstance(v, dict) else v
        pts = [(float(num(r[x])), float(num(r[y])), " / ".join(str(r[g]) for g in gb)) for r in rows
               if num(r.get(x)) is not None and num(r.get(y)) is not None]
    if len(pts) < 3:
        raise Bad(f"{len(pts)} points: at least three are needed.")
    X, Y = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
    r = _pearson(X, Y)
    rx, ry = _rank(X), _rank(Y)
    rho = _pearson(rx, ry)
    p = None
    if rho is not None:
        rng = np.random.default_rng(0)
        hits = sum(abs(_pearson(rx, rng.permutation(ry)) or 0) >= abs(rho) - 1e-12 for _ in range(999))
        p = round((hits + 1) / 1000, 3)
    slope = float(np.polyfit(X, Y, 1)[0]) if np.std(X) > 0 else None
    out = {"scope": scope(es, matched), "x": x, "y": y, "by": gb or "piece", "n": len(pts),
           "pearson_r": round(r, 3) if r is not None else None, "spearman_rho": round(rho, 3) if rho is not None else None,
           "p_rho": p, "slope": round(slope, 4) if slope is not None else None}
    if gb and len(pts) <= 60:
        out["points"] = [{"group": lab, x: round(a, 3), y: round(b, 3)} for a, b, lab in sorted(pts)]
    else:
        srt = sorted(pts, key=lambda t: t[1])
        out["lowest_y"] = [{"piece": lab, x: round(a, 3), y: round(b, 3)} for a, b, lab in srt[:5]]
        out["highest_y"] = [{"piece": lab, x: round(a, 3), y: round(b, 3)} for a, b, lab in srt[-5:][::-1]]
    return out


def difference(a=None, b=None, metric=None, notes=None):
    """Whether a measure differs between two selections (two filters), each piece counting once: each side's mean,
    median and spread, the difference of the means with a 95% bootstrap interval, a permutation p (how often
    shuffling the pieces between the sides gives as large a difference), Cliff's delta (-1 to 1: how often a piece
    of a is above one of b, less the other way), and the pooled value of each side as query gives it."""
    if not metric:
        raise Bad("Name a measure: metric (e.g. \"sign_rate:tekiyeh\", \"leap_share\", \"length_beats\").")
    nf = check_notes(notes)
    ea, ma = select(entries(), a)
    eb, mb = select(entries(), b)
    va = np.array([v for v in (piece_value(e, metric, nf) for e in ea) if v is not None], dtype=float)
    vb = np.array([v for v in (piece_value(e, metric, nf) for e in eb) if v is not None], dtype=float)
    if len(va) < 2 or len(vb) < 2:
        raise Bad("Each side needs at least two pieces with a value: check the names with values().")
    rng = np.random.default_rng(0)
    diff = float(va.mean() - vb.mean())
    boots = [rng.choice(va, len(va)).mean() - rng.choice(vb, len(vb)).mean() for _ in range(2000)]
    allv = np.concatenate([va, vb])
    hits = 0
    for _ in range(1999):
        p_ = rng.permutation(allv)
        hits += abs(p_[:len(va)].mean() - p_[len(va):].mean()) >= abs(diff) - 1e-12
    gt = (va[:, None] > vb[None, :]).sum()
    lt = (va[:, None] < vb[None, :]).sum()
    side = lambda v: {"pieces": len(v), "mean": round(float(v.mean()), 4), "median": round(float(np.median(v)), 4),
                      "sd": round(float(v.std(ddof=1)), 4)}
    pooled = {}
    if metric not in PIECE_METRICS:
        for k, flt in (("a", a), ("b", b)):
            row = query(flt, [], [metric], notes=notes)["rows"][0]
            pooled[k] = row.get(metric)
    shared = len({e.id for e in ea} & {e.id for e in eb})
    out = {"a": scope(ea, ma), "b": scope(eb, mb), "metric": metric, "side_a": side(va), "side_b": side(vb),
           "difference": round(diff, 4), "ci95": [round(float(np.percentile(boots, 2.5)), 4),
                                                  round(float(np.percentile(boots, 97.5)), 4)],
           "p": round((hits + 1) / 2000, 4), "cliffs_delta": round(float((gt - lt) / (len(va) * len(vb))), 3)}
    if pooled:
        out["pooled"] = pooled
    if shared:
        out["shared_pieces"] = shared
    return out


def pivot(f=None, rows="gusheh", cols="book", metric="pieces", notes=None, limit=60):
    """Any metric laid out as a table, one field down and one across (gushehs by books, books by dastgahs ...):
    the cells as query gives them, blank where a pair has no pieces."""
    if rows == cols:
        raise Bad("rows and cols: two different fields.")
    check_group([rows, cols])
    res = query(f, [rows, cols], [metric], notes=notes, _all=True)
    R, C, cell = [], [], {}
    for r in res["rows"]:
        if r[rows] not in R:
            R.append(r[rows])
        if r[cols] not in C:
            C.append(r[cols])
        v = r[metric]
        cell[(r[rows], r[cols])] = v.get("mean") if isinstance(v, dict) else v
    C = sorted(C, key=lambda x: str(x))
    lim = max(1, min(int(limit or 60), 5000))
    return {"scope": res["scope"], "rows": rows, "cols": cols, "metric": metric, "row_values": len(R), "col_values": len(C),
            "header": C[:40], "table": [{"row": x, "cells": [cell.get((x, y)) for y in C[:40]]} for x in R[:lim]]}


def transitions(f=None, group_by=None, pitch="degree", top=12):
    """Which note follows which: for each of the commonest notes, the notes the melody goes to next and how often
    (a share of that note's moves), and how often it stays. Only moves found in two or more pieces are counted."""
    es, matched = select(entries(), f)
    gb = check_group(group_by)
    if pitch not in ("degree", "pitch_class", "pitch"):
        raise Bad("pitch: degree (from the ending note), pitch_class or pitch (spelled).")
    top = max(1, min(int(top or 12), 500))
    out = []
    for key, grp in grouped(es, gb)[:MAX_GROUPS]:
        c, pieces = Counter(), defaultdict(set)
        for e in grp:
            v = note_feature(e, pitch)
            for x, y in zip(v, v[1:]):
                c[(x, y)] += 1
                pieces[(x, y)].add(e.id)
        c = Counter({k: n for k, n in c.items() if len(pieces[k]) >= MOTIF_MIN_PIECES})
        src = Counter()
        for (x, _), n in c.items():
            src[x] += n
        rows = []
        for x, n in src.most_common(top):
            to = Counter({y: m for (xx, y), m in c.items() if xx == x})
            rows.append({"from": x, "moves": n, "stays": round(to.pop(x, 0) / n, 3),
                         "to": {y: round(m / n, 3) for y, m in to.most_common(6)}})
        inc = Counter()
        for (x, y), n in c.items():
            if x != y:
                inc[y] += n
        out.append(dict(label(key, gb), pieces=len(grp), moves=sum(c.values()), notes=rows,
                        most_arrived_at={y: n for y, n in inc.most_common(6)}))
    return {"scope": scope(es, matched), "pitch": pitch, "groups": out}


FA = {"ب": "b", "پ": "p", "ت": "t", "ث": "s", "ج": "j", "چ": "ch", "ح": "h", "خ": "kh", "د": "d", "ذ": "z", "ر": "r",
      "ز": "z", "ژ": "zh", "س": "s", "ش": "sh", "ص": "s", "ض": "z", "ط": "t", "ظ": "z", "غ": "gh", "ف": "f", "ق": "gh",
      "ک": "k", "ك": "k", "گ": "g", "ل": "l", "م": "m", "ن": "n", "ه": "h", "ة": "h"}


def skeleton(s):
    """A name's consonants, the same for its Persian spelling and its transliterations (مخالف, Mokhalef, Moxālef:
    mkhlf): Persian letters to Latin, then vowels, alef, vav, ye, ain and hamza dropped (they are written or not), and
    a word's final he, which transliterations write or leave out (کرشمه, Kereshmeh, Kereshme: krshm; شاه, Shah: sh)."""
    s = "".join(c for c in unicodedata.normalize("NFKD", str(s or "")) if not unicodedata.combining(c)).lower()
    words = re.findall(r"[^\W\d_]+", s)
    if any("\u0600" <= c <= "\u06ff" for c in s):
        words = [w for w in words if any("\u0600" <= c <= "\u06ff" for c in w)]
        return "".join(FA.get(c, "") for w in words for c in (w[:-1] if len(w) > 1 and w[-1] in "هة" else w))
    out = ""
    for w in words:
        w = re.sub(r"(?<=[^sckgz])h$", "", w).replace("x", "kh").replace("q", "gh").replace("w", "v")
        out += re.sub(r"[^a-z]|[aeiouvy]", "", w)
    return out


def gusheh_key(name):
    """A gusheh's name merged across spellings and scripts: its consonants (Mokhalef, Moxālef, مخالف: mkhlf), or the
    plain name when it has none (a number)."""
    k = skeleton(name)
    return k if k else "=" + norm(name)


def name_variants(field="gusheh", name=None, f=None, min_score=0.75, limit=40):
    """Names that may be one name spelled differently, in Latin letters or across Persian and Latin script (by their
    consonants: مخالف and Mokhalef). With `name`: the closest values of the field to it. Without: pairs of similar
    values (gushehs within one dastgah), first those never in the same book (likely one name, two spellings), with
    the books each is in. A match by consonants is a lead to check, not a proof."""
    from difflib import SequenceMatcher
    if field not in ("book", "mode", "gusheh", "instrument", "school"):
        raise Bad("field: gusheh, mode, book, instrument or school.")
    es, matched = select(entries(), f)
    books, modes, pieces = defaultdict(set), defaultdict(set), Counter()
    for e in es:
        v = e.meta[field]
        books[v].add(e.meta["book"])
        modes[v].add(e.meta["mode"])
        pieces[v] += 1
    sk = {}

    def sim(u, v):
        """(score, how): by spelling, or (across Persian and Latin script) by consonants."""
        a = SequenceMatcher(None, norm(u), norm(v)).ratio()
        su, sv = sk.setdefault(u, skeleton(u)), sk.setdefault(v, skeleton(v))
        if min(len(su), len(sv)) >= 3:
            b = SequenceMatcher(None, su, sv).ratio()
            if b > a:
                return b, "consonants"
        return a, "spelling"
    lim = max(1, min(int(limit or 40), 5000))
    if name:
        cands = sorted(((sim(name, v), v) for v in pieces), key=lambda t: -t[0][0])[:lim]
        return {"scope": scope(es, matched), "field": field, "name": name,
                "closest": [{"value": v, "score": round(sc, 3), "by": how, "pieces": pieces[v], "books": len(books[v]),
                             "in": sorted(modes[v])[:6]} for (sc, how), v in cands]}
    vals = list(pieces)
    pairs = []
    for i in range(len(vals)):
        for j in range(i + 1, len(vals)):
            u, v = vals[i], vals[j]
            if field == "gusheh" and not (modes[u] & modes[v]):
                continue
            sc, how = sim(u, v)
            if sc >= float(min_score or 0.75):
                pairs.append({"a": u, "b": v, "score": round(sc, 3), "by": how, "same_book": len(books[u] & books[v]),
                              "books_a": len(books[u]), "books_b": len(books[v]),
                              "in": sorted(modes[u] & modes[v])[:4] if field == "gusheh" else None})
    pairs.sort(key=lambda p: (p["same_book"] > 0, -p["score"]))
    return {"scope": scope(es, matched), "field": field, "pairs": len(pairs), "variants": pairs[:lim]}


# ---------------------------------------------------------------------------------------------------------------
# the pieces themselves: what and where (never their text)

def pieces(f=None, limit=50, offset=0):
    """The pieces a filter keeps: each one's book, dastgah, gusheh, page, number, whether it is proofread, how many
    notes and systems it has, and where to see it (its page on the site, if it is public). Never its text."""
    from .models import Piece
    es, matched = select(entries(), f)
    limit, offset = max(1, min(int(limit or 50), 5000)), max(0, int(offset or 0))
    es = sorted(es, key=lambda e: (e.meta["book"], e.meta["mode"], e.meta["place"] or 0, e.id))
    part = es[offset:offset + limit]
    info = {p["id"]: p for p in Piece.objects.filter(id__in=[e.id for e in part]).values(
        "id", "title", "status", "book__key", "span_first_page", "span_last_page")}
    out = []
    for e in part:
        p = info.get(e.id, {})
        public = p.get("status") == Piece.PUBLIC
        out.append({"id": e.id, "title": p.get("title", ""), "book": e.meta["book"], "mode": e.meta["mode"],
                    "gusheh": e.meta["gusheh"], "number": e.meta["number"], "page": e.meta["page"],
                    "pages": [p.get("span_first_page"), p.get("span_last_page")] if p.get("span_first_page") else None,
                    "proofread": e.meta["proofread"], "notes": int((~e.grace).sum()), "systems": e.systems,
                    "public": public, "url": f"/p/{e.id}/" if public else None})
    return {"scope": scope(es, matched), "total": len(es), "offset": offset, "pieces": out,
            "more": offset + limit < len(es)}
