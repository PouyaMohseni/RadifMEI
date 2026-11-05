#!/usr/bin/env python3
"""Make the editor's second recorded tar ("Persa") from the tar presets of Persa.sf2.

  samples/persa-sf2-check/single/tar_*t.wav   single strokes (the soundfont's "tar" preset, upper keys)
  samples/persa-sf2-check/riz/tar_*.wav        riz, 7-19 s of continuous rast and chap on one note (its lower keys)
  samples/persa/<kind>-<pitch>.wav             what the player loads: mono, 24 kHz 16-bit, from the first stroke,
                                               a fade at the end; and samples/persa/manifest.json

Persa.sf2 is from Musical Artifacts (https://musical-artifacts.com/artifacts/940). The file names no author and
no license; the uploader lists the Free Art License. Where the recordings come from is not known. The pitch of
each is measured here (YIN, the median over the sustained part), so the player retunes from what was played.
Run: python tools/prepare_persa.py
"""
import json
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, resample_poly, sosfilt

from prepare_samples import yin

HERE = Path(__file__).resolve().parent.parent
RAW = HERE / "samples" / "persa-sf2-check"
OUT = HERE / "samples" / "persa"
SR = 24000
NAMES = "C Db D Eb E F Gb G Ab A Bb B".split()
KEEP = {"pluck": 2.6, "riz": 5.0}
# riz recordings left out: too uneven to sound like riz (the spread of the time between strokes over its mean,
# against 0.22-0.30 for the good ones); the nearest other riz is retuned instead. G3 sounded "really bad" in
# During's Shur (the user, 2026-10-29).
SKIP = {"tar_G1.wav": "G3, unevenness 0.51"}


def load16(f):
    w = wave.open(str(f))
    sr, n = w.getframerate(), w.getnframes()
    x = np.frombuffer(w.readframes(n), dtype="<i2").astype(np.float64) / 32768
    return x.reshape(-1, w.getnchannels()).mean(axis=1), sr


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.wav"):
        old.unlink()
    manifest = []
    files = [("pluck", f) for f in sorted((RAW / "single").glob("tar_*t.wav"))] + \
            [("riz", f) for f in sorted((RAW / "riz").glob("tar_*.wav"))]
    for kind, f in files:
        if kind == "riz" and f.name in SKIP:
            print(f"{f.name:14s} left out ({SKIP[f.name]})")
            continue
        a, sr = load16(f)
        a = sosfilt(butter(4, 80, "highpass", fs=sr, output="sos"), a)
        env = np.abs(a)
        on = max(0, int(np.argmax(env > env.max() * 0.1)) - int(0.004 * sr))
        x = a[on:on + int(KEEP[kind] * sr)]
        # the pitch: the median of YIN frames from 0.15 s to 1.0 s (riz: to 2.5 s), as a MIDI cent value
        stop = 2.5 if kind == "riz" else 1.0
        fr = [yin(x[i:i + 4096][::2], sr / 2, fmin=90, fmax=1500)
              for i in range(int(0.15 * sr), min(len(x), int(stop * sr)) - 4096, int(0.05 * sr))]
        cents = float(np.median([1200 * np.log2(v / 440) + 6900 for v in fr]))
        midi = int(round(cents / 100))
        y = resample_poly(x, SR, sr)
        fade = int(min(0.35, len(y) / SR / 4) * SR)
        y[-fade:] *= np.linspace(1, 0, fade) ** 2
        y[:int(0.002 * SR)] *= np.linspace(0, 1, int(0.002 * SR))
        y *= 0.89 / np.max(np.abs(y))
        file = f"{kind}-{NAMES[midi % 12]}{midi // 12 - 1}.wav"
        if any(m["file"] == file for m in manifest):  # the soundfont has two G4 riz (its G2 and G3 keys): keep the first
            print(f"{f.name:14s} -> {file:12s} again, skipped")
            continue
        with wave.open(str(OUT / file), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
        manifest.append({"file": file, "kind": kind, "cents": round(cents, 1)})
        print(f"{f.name:14s} -> {file:12s} {cents:8.1f}  ({cents - midi * 100:+.0f}c)  {len(y) / SR:.2f}s")
    (OUT / "manifest.json").write_text(json.dumps({
        "about": "Tar from Persa.sf2 (Musical Artifacts, https://musical-artifacts.com/artifacts/940): author unknown; the uploader lists the Free Art License; source of the recordings unverified. Prepared by tools/prepare_persa.py; cents = the sounding pitch, MIDI x 100. kind riz = a recorded riz (continuous rast and chap).",
        "samples": manifest}, indent=1))


if __name__ == "__main__":
    main()
