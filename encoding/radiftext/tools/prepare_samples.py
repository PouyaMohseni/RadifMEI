#!/usr/bin/env python3
"""Make the editor's tar samples from the Berklee Intersectional Soundbox Archive's Persian Tar Sample Pack.

  samples/berklee-bisa-persian-tar/*.wav   the one-shots as downloaded (48 kHz, 24-bit stereo)
  samples/tar/<kind>-<pitch>.wav           what the player loads: mono, from just before the pluck, 24 kHz 16-bit,
                                           a fade at the end, peak at -1 dB; and samples/tar/manifest.json

The pitch of each is measured here (YIN): the pack's names are right except "G4 String", which sounds G3.
License: CC BY (Berklee Intersectional Soundbox Archive; Erfan Hessampour, tar; Yangyang Hua, engineer;
Shuyi Xiong, editor). Run: python tools/prepare_samples.py
"""
import json
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, resample_poly, sosfilt

HERE = Path(__file__).resolve().parent.parent
RAW = HERE / "samples" / "berklee-bisa-persian-tar"
OUT = HERE / "samples" / "tar"
SR = 24000
# file, kind, sounding pitch (MIDI), length kept in seconds. Single plucks only: riz and dorrāb are written out in
# gestures.json and struck stroke by stroke (the pack's "Dor" files are recorded three-stroke dorrāb gestures, not used)
SET = [
    ("PersianTar_OneShot_Forte_C3.wav", "pluck", 48, 2.6),
    ("PersianTar_OneShot_Forte_F3.wav", "pluck", 53, 2.6),
    ("PersianTar_OneShot_G4_String_2302.wav", "pluck", 55, 2.3),
    ("PersianTar_OneShot_Forte_Bb3.wav", "pluck", 58, 2.6),
    ("PersianTar_OneShot_OpenString_Forte_C4.wav", "pluck", 60, 2.6),
    ("PersianTar_OneShot_Forte_Eb4.wav", "pluck", 63, 2.6),
    ("PersianTar_OneShot_Forte_Ab4.wav", "pluck", 68, 2.6),
    ("PersianTar_OneShot_Forte_Db5.wav", "pluck", 73, 2.6),
    ("PersianTar_OneShot_Forte_Gb5.wav", "pluck", 78, 1.2),  # after ~1.5 s the open C4 and G4 ring louder than the note
]
NAMES = "C Db D Eb E F Gb G Ab A Bb B".split()


def load(f):
    w = wave.open(str(f))
    sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
    b = np.frombuffer(w.readframes(n), dtype=np.uint8).reshape(-1, 3)
    a = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
    a = np.where(a >= 1 << 23, a - (1 << 24), a).astype(np.float64) / (1 << 23)
    return a.reshape(-1, ch).mean(axis=1), sr


def yin(x, sr, fmin=70, fmax=1000, th=0.12):
    W = len(x) // 2
    d = np.array([1.0] + [np.sum((x[:W] - x[t:t + W]) ** 2) for t in range(1, int(sr / fmin))])
    c = np.cumsum(d[1:])
    dp = np.ones_like(d)
    dp[1:] = d[1:] * np.arange(1, len(d)) / np.where(c == 0, 1, c)
    lo = int(sr / fmax)
    for t in range(lo, len(dp) - 1):
        if dp[t] < th and dp[t] <= dp[t + 1]:
            a, b, c2 = dp[t - 1], dp[t], dp[t + 1]
            off = 0.5 * (a - c2) / (a - 2 * b + c2) if (a - 2 * b + c2) else 0
            return sr / (t + off)
    return sr / (lo + np.argmin(dp[lo:]))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for name, kind, midi, keep in SET:
        a, sr = load(RAW / name)
        env = np.abs(a)
        on = max(0, int(np.argmax(env > env.max() * 0.1)) - int(0.004 * sr))
        x = a[on:on + int(keep * sr)]
        # rumble below the tar's lowest note (energy under 70 Hz in every file): a high-pass at 80 Hz, 24 dB/octave
        x = sosfilt(butter(4, 80, "highpass", fs=sr, output="sos"), x)
        # its exact pitch, in cents from the named note: the median over the sustained part (0.15-1.0 s), not the
        # attack, which runs a few cents sharp (an octave error of the detector is folded back)
        ref = 440 * 2 ** ((midi - 69) / 12)
        fr = [yin(x[i:i + 4096][::2], sr / 2) for i in range(int(0.15 * sr), int(1.0 * sr) - 4096, int(0.05 * sr))]
        cents = float(np.median([(1200 * np.log2(f / ref) + 600) % 1200 - 600 for f in fr]))
        y = resample_poly(x, SR, sr)
        fade = int(min(0.35, keep / 4) * SR)
        y[-fade:] *= np.linspace(1, 0, fade) ** 2
        y[:int(0.002 * SR)] *= np.linspace(0, 1, int(0.002 * SR))
        y *= 0.89 / np.max(np.abs(y))
        file = f"{kind}-{NAMES[midi % 12]}{midi // 12 - 1}.wav"
        with wave.open(str(OUT / file), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
        manifest.append({"file": file, "kind": kind, "cents": round(midi * 100 + cents, 1)})
        print(f"{file:16s} {midi * 100 + cents:8.1f}  ({cents:+.0f}c)  {len(y) / SR:.2f}s")
    (OUT / "manifest.json").write_text(json.dumps({
        "about": "Persian tar one-shots, Berklee Intersectional Soundbox Archive (BISA), Persian Tar Sample Pack: Erfan Hessampour (tar), Yangyang Hua (engineer), Shuyi Xiong (editor). CC BY. https://remix.berklee.edu/bisa-persian-tar/ Prepared by tools/prepare_samples.py; cents = the sounding pitch, MIDI x 100.",
        "samples": manifest}, indent=1))


if __name__ == "__main__":
    main()
