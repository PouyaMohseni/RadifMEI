"""RadifText: checking a text with the editor's own converter (radiftext.js, run by node), the systems of a piece's text,
and the reference an agent writes by."""
import json
import pathlib
import re
import shutil
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
RADIFTEXT = HERE.parents[1] / "radiftext.js"
AGENTS = HERE.parents[1] / "server" / "AGENTS.md"
HEADER = re.compile(r"^\s*([a-z][a-z-]+)\s*:")  # book:, clef:, key: … (two letters at least: no note is a word)

_NODE = """
const R = require(process.argv[1]);
let t = ''; process.stdin.on('data', d => t += d).on('end', () => {
  const r = R.convert(t);
  console.log(JSON.stringify({errors: r.errors || [], warnings: r.warnings || []}));
});
"""


def check(text: str) -> dict:
    """{"ok", "errors": [{line, col, msg}], "warnings": [...]}: the editor's converter's own verdict."""
    node = shutil.which("node")
    if not node:
        return {"ok": None, "errors": [{"line": 0, "col": 0, "msg": "node is not installed: cannot check"}], "warnings": []}
    r = subprocess.run([node, "-e", _NODE, str(RADIFTEXT)], input=text, capture_output=True, text=True, timeout=60)
    if r.returncode:
        return {"ok": False, "errors": [{"line": 0, "col": 0, "msg": (r.stderr or r.stdout).strip()[:400]}], "warnings": []}
    d = json.loads(r.stdout)
    clean = lambda xs: [{"line": x.get("line"), "col": x.get("col"), "msg": x.get("msg")} for x in xs]
    return {"ok": not d["errors"], "errors": clean(d["errors"]), "warnings": clean(d["warnings"])}


def is_music(line: str) -> bool:
    s = line.strip()
    return bool(s) and not s.startswith("%") and not HEADER.match(s)


def systems(rt: str) -> list[dict]:
    """The text's printed systems, one per music line, with the clef, key and page in force there."""
    out, clef, key, page = [], "", "", None
    for i, line in enumerate(rt.split("\n"), 1):
        s = line.strip()
        m = HEADER.match(s)
        if m:
            name = m.group(1)
            val = s[m.end():].strip()
            if name == "clef":
                clef = val
            elif name == "key":
                key = val
            elif name == "page":
                page = val
            continue
        if is_music(line):
            out.append({"system": len(out) + 1, "line_number": i, "text": line, "clef": clef, "key": key, "page": page})
    return out


def headers(rt: str) -> dict:
    d = {}
    for line in rt.split("\n"):
        m = HEADER.match(line.strip())
        if m:
            d.setdefault(m.group(1), line.strip()[m.end():].strip())
    return d


def replace_system(rt: str, n: int, new_line: str) -> str:
    sy = systems(rt)
    if not 1 <= n <= len(sy):
        raise ValueError(f"system {n}: the text has {len(sy)} systems")
    lines = rt.split("\n")
    lines[sy[n - 1]["line_number"] - 1] = new_line
    return "\n".join(lines)


def _head_end(lines: list[str]) -> int:
    """Where the music starts: the index of the first music line (len: none yet)."""
    return next((i for i, l in enumerate(lines) if is_music(l)), len(lines))


def put_line(rt: str, n: int, line: str, page: str | None = None) -> str:
    """The text with system n's line: replaced when it has one, added when it is the next (a page: line before it when
    it is on a new page); systems are written in order."""
    if not is_music(line) or "\n" in line.strip():
        raise ValueError("one line of music, no headers")
    sy = systems(rt)
    if n <= len(sy):
        return replace_system(rt, n, line.strip())
    if n != len(sy) + 1:
        raise ValueError(f"write the systems in order: the text has {len(sy)}, the next is {len(sy) + 1}")
    lines = rt.rstrip("\n").split("\n") if rt.strip() else []
    now = sy[-1]["page"] if sy else headers(rt).get("page")
    if not sy and lines and lines[-1].strip():
        lines.append("")
    if page is not None and str(page) != str(now or ""):
        if sy:
            lines.append(f"page: {page}")
        else:  # the first line: the header's page
            lines = with_headers("\n".join(lines), page=str(page)).rstrip("\n").split("\n") + [""]
    lines.append(line.strip())
    return "\n".join(lines) + "\n"


def with_headers(rt: str, **vals) -> str:
    """The text with these headers set (in the header block, before the music): replaced where they are, else added
    after the last header; None leaves one as it is, "" writes it empty (key: with no signs)."""
    lines = rt.split("\n")
    end = _head_end(lines)
    for name, val in vals.items():
        if val is None:
            continue
        new = f"{name}: {val}".rstrip()
        at = next((i for i in range(end) if (m := HEADER.match(lines[i].strip())) and m.group(1) == name), None)
        if at is not None:
            lines[at] = new
            continue
        last = max((i for i in range(end) if HEADER.match(lines[i].strip())), default=-1)
        lines.insert(last + 1, new)
        end += 1
    return "\n".join(lines)


def reading(rt: str, lines: list[str], pages: list[str | None]) -> str:
    """A first reading: the text's headers, then one line per system (pages: each system's page, a page: line where it
    changes)."""
    head = rt.split("\n")[:_head_end(rt.split("\n"))]
    out = "\n".join(head).rstrip("\n") + "\n"
    for i, (l, pg) in enumerate(zip(lines, pages), 1):
        out = put_line(out, i, l, pg)
    return out


def signs() -> list[dict]:
    """Every sign name RadifText knows, with its Persian name and its settings."""
    node = shutil.which("node")
    js = "const R=require(process.argv[1]);console.log(JSON.stringify(Object.entries(R.SIGNS).map(([k,v])=>({name:k,fa:v.fa||'',settings:v.set||'',kind:v.type})),null,0))"
    r = subprocess.run([node, "-e", js, str(RADIFTEXT)], capture_output=True, text=True, timeout=60)
    return json.loads(r.stdout) if r.returncode == 0 else []


REFERENCE = """RadifText, in short (the editor's help, https://radif.music, the ? button, has the whole of it).

Headers, one per line at the top: book:, dastgah: (or avaz:), gusheh:, page:, number:, heading: (as printed, its own
script), clef: (G, G8, F), key: (every sign of the signature: key: Bb4 Eb5 Ak4; empty for none), time: 3/4 (or free).
Then one line per printed system.

Notes: letter, accidental, octave, /duration: C4 (quarter by default), Bk4/8 (koron), F#4/16. (sori is s: Fs4; natural n:
Bn4), a chord D3+A3/4, a rest r/4. A tie: C4/8- C4/8. A slashed grace note ~~G4/8, unslashed ~G4/8, a group ~{A4/16 G4}.
Beams { … } exactly as printed; slurs ( … ); tuplets 3{ … }.
Signs after a note, in brackets: C4 [riz], D4 [chap, tekiyeh below], E4 [dorrab 3], F4 [naleh up], G4 [glissando wavy],
A4 [portamento], B4 [down-bow], C5 [f0, f4]. `below` when printed under.
A sign RadifText has no name for: [?name above|below candidate "what you see"] (it shows as a question to the proofreader).
Barlines | || |. -| (dotted or dashed), repeats |: … :|, endings [1 … :| [2 … ], a bar repeat | ./. |; a passage played again as
printed: a bracket and its sign << … >>[repeat bracket] ./. (or /), slashes << … >> / / /, a numbered box << … >>[repeat N]; an octave mark << … >>[8 below], hairpins << … >>[dim] / [cresc]. A comment line: % unsure: …

Agents: change only what the page shows differently; where unsure keep the original and say so in the proof note.
"""
