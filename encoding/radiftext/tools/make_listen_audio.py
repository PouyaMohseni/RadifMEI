#!/usr/bin/env python3
"""Every recording of the Berklee BISA Persian Tar Sample Pack we have, for pages/listen (the label-listening
page): mono, 24 kHz 16-bit, whole, a short fade at the end; and pages/listen/audio/index.json, the files grouped
by the pack's own categories. Run: python tools/make_listen_audio.py"""
import json
import re
import wave
from pathlib import Path

import numpy as np
from scipy.signal import resample_poly

from prepare_samples import load

HERE = Path(__file__).resolve().parent.parent
B = HERE / "samples" / "berklee-bisa-persian-tar"
OUT = HERE / "pages" / "listen" / "audio"
SR = 24000
# the order of the page's first version: single strokes, then gestures, strings, and phrases for context
ORDER = ["Forte", "Down Motion", "Down Motion · Octave", "Down Motion · Piano", "Dor", "Dor · String #03",
         "Forte · String", "String", "Fill", "Loops"]  # the scales are left out (the user, 2026-10-29)
NOTE = {n: i for i, n in enumerate("C Db D Eb E F Gb G Ab A Bb B".split())}


def place(name):
    """The pack's category and a button label, from the file name."""
    m = re.match(r"PersianTar_OneShot_(.*)\.wav", name)
    if m:
        s = m.group(1)
        if s == "G4_String_2302": return "Forte · String", "G4, String #02"
        if s == "Forte_Ab4_String_2303": return "Forte · String", "Ab4, String"
        if s == "OpenString_Forte_C4": return "Forte", "C4"
        kind, pitch = s.split("_", 1)
        return kind, pitch
    s = re.match(r"BISA_PersianTar_(.*)\.wav", name).group(1)
    parts = s.split("_")
    if parts[0] == "DownMotion":
        if len(parts) > 2: return f"Down Motion · {parts[2]}", parts[1]
        return "Down Motion", parts[1]
    if parts[0] == "Dor" and parts[-1] == "String03": return "Dor · String #03", parts[1]
    if parts[0] == "Forte" and parts[-1] == "String03": return "Forte · String", f"{parts[1]}, String #03"
    if parts[0].startswith("String"): return "String", parts[0].replace("String", "#") + (f" ({parts[1]})" if len(parts) > 1 else "")
    if parts[0] == "Scale": return "Scale", parts[1]
    if parts[0] == "Fill": return "Fill", f"{parts[1]} {parts[2]}"
    if parts[0] == "Loop": return "Loops", f"{parts[1]} {parts[2].replace('-', '/')}, {parts[3]} BPM"
    raise ValueError(name)


def pitch_key(label):
    m = re.match(r"([A-G]b?)(\d)", label)
    return (int(m.group(2)) * 12 + NOTE[m.group(1)], label) if m else (999, label)


OUT.mkdir(parents=True, exist_ok=True)
for old in OUT.glob("*.wav"):
    old.unlink()
groups, total = {}, 0
for f in sorted(list(B.glob("*.wav")) + list((B / "more").glob("*.wav"))):
    cat, label = place(f.name)
    if cat not in ORDER:
        continue
    x, sr = load(f)
    on = max(0, int(np.argmax(np.abs(x) > np.abs(x).max() * 0.05)) - int(0.01 * sr))
    y = resample_poly(x[on:], SR, sr)
    fade = int(min(0.3, len(y) / SR / 5) * SR)
    y[-fade:] *= np.linspace(1, 0, fade) ** 2
    y *= 0.89 / max(1e-6, np.abs(y).max())
    out = re.sub(r"[^A-Za-z0-9]+", "-", f.stem).strip("-") + ".wav"
    with wave.open(str(OUT / out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((y * 32767).astype("<i2").tobytes())
    total += (OUT / out).stat().st_size
    groups.setdefault(cat, []).append({"label": label, "file": out, "sec": round(len(y) / SR, 1)})
index = [{"category": c, "files": sorted(groups[c], key=lambda r: pitch_key(r["label"]))} for c in ORDER if c in groups]
assert sum(len(g["files"]) for g in index) == sum(len(v) for v in groups.values())
(OUT / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1))
print(sum(len(g["files"]) for g in index), "files in", len(index), "categories,", round(total / 1e6, 1), "MB")
