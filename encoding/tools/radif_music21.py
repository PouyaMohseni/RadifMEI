"""RadifText (or its MEI) in music21: through the MusicXML that encoding/radiftext/musicxml.js writes.

    from radif_music21 import load, musicxml
    s = load("encoding/radiftext/examples/talai-1995-shur-daramad.rt")   # a music21 Score
    s.show("text"); s.analyze("key"); [n.pitch.ps for n in s.recurse().notes]

    python3 encoding/tools/radif_music21.py piece.rt              a summary: notes, accidentals, signs
    python3 encoding/tools/radif_music21.py piece.rt out.musicxml  the MusicXML file itself

koron and sori come in as music21 microtones: a written koron is Accidental("koron"), one from the key signature
"half-flat"; both are -0.5 semitone (pitch.ps 70.5 for B koron 4), sori +0.5 (MusicXML's convention: the player's
own koron and sori, in cents, are a setting of the editor's Sound panel, not of the score). The radif signs are on
their notes, as ornaments (expressions) and technical marks (articulations) named as in RadifText: tekiyeh, dorrab,
chap, riz … A grand staff (clef: G F) is two PartStaffs. Needs Node (for radiftext.js) and music21.
"""
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
MUSICXML_JS = HERE.parent / "radiftext" / "musicxml.js"


def musicxml(source):
    """The MusicXML of a RadifText or MEI file (a path), or of RadifText / MEI given as text."""
    p = pathlib.Path(source) if isinstance(source, (str, pathlib.Path)) and len(str(source)) < 4096 and "\n" not in str(source) else None
    if p is not None and p.exists():
        r = subprocess.run(["node", str(MUSICXML_JS), str(p)], capture_output=True, text=True)
    else:
        import tempfile
        text = str(source)
        suffix = ".mei" if text.lstrip().startswith("<") else ".rt"
        with tempfile.NamedTemporaryFile("w", suffix=suffix, delete=False) as f:
            f.write(text)
        r = subprocess.run(["node", str(MUSICXML_JS), f.name], capture_output=True, text=True)
        pathlib.Path(f.name).unlink(missing_ok=True)
    if r.returncode:
        raise ValueError(r.stderr.strip() or "radiftext.js could not convert it")
    return r.stdout


def load(source):
    """A music21 Score of a RadifText or MEI file (or text)."""
    import music21
    return music21.converter.parseData(musicxml(source), format="musicxml")


def _summary(s):
    from collections import Counter
    notes = list(s.recurse().notes)
    acc = Counter(p.accidental.name for n in notes for p in n.pitches if p.accidental)
    signs = Counter((getattr(e, "name", None) or type(e).__name__) for n in notes for e in list(n.expressions) + list(n.articulations))
    parts = list(s.parts)
    print(f"{len(parts)} staff/staves, {len(parts[0].getElementsByClass('Measure')) if parts else 0} measures, {len(notes)} notes")
    print("accidentals:", dict(acc))
    print("signs:", dict(signs.most_common(12)))
    print("pitch range:", min(n.pitches[0].ps for n in notes) if notes else "-", "to", max(n.pitches[-1].ps for n in notes) if notes else "-")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if len(sys.argv) > 2:
        pathlib.Path(sys.argv[2]).write_text(musicxml(sys.argv[1]))
        print("wrote", sys.argv[2])
    else:
        _summary(load(sys.argv[1]))
