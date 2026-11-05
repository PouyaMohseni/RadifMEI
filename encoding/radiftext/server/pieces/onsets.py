"""Finding onsets (the moments a sound begins) in an audio file, on the server.

The file is read once, at 22 050 Hz in one channel, and only the range asked for. An onset is a peak of the spectral
flux (how much the spectrum rises from one frame to the next, 60 Hz – 8 kHz, on a log scale) that stands above the
running median around it. Ten minutes of audio take about a second.

Reading: ffmpeg when the server has it (every format), otherwise libsndfile (wav, flac, ogg, mp3).
"""
import shutil
import subprocess
import tempfile

import numpy as np

SR = 22050
N_FFT, HOP = 1024, 256  # 46 ms frames every 11.6 ms
LATENCY = 0.032  # a sound starting in frame i peaks the flux about this much after the frame starts (measured)


class AudioError(Exception):
    pass


def read_audio(path, start=0.0, end=None):
    """Mono float32 samples at SR from start to end (seconds)."""
    start = max(0.0, float(start or 0))
    ff = shutil.which("ffmpeg")
    if ff:
        cmd = [ff, "-v", "error", "-nostdin", "-ss", f"{start:.3f}", "-i", path]
        if end is not None:
            cmd += ["-t", f"{max(0.0, float(end) - start):.3f}"]
        cmd += ["-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
        r = subprocess.run(cmd, capture_output=True, timeout=240)
        if r.returncode == 0 and r.stdout:
            return np.frombuffer(r.stdout, dtype=np.float32)
    try:
        import soundfile as sf
    except ImportError as e:
        raise AudioError("The server cannot read audio (no ffmpeg, no soundfile).") from e
    try:
        info = sf.info(path)
        a = int(start * info.samplerate)
        b = None if end is None else int(float(end) * info.samplerate)
        x, sr = sf.read(path, start=a, stop=b, dtype="float32", always_2d=True)
    except Exception as e:  # libsndfile's own errors
        raise AudioError("This file could not be read: send wav, flac, ogg or mp3.") from e
    x = x.mean(axis=1)
    if sr != SR and len(x):
        t = np.arange(0, len(x) / sr, 1 / SR)
        x = np.interp(t, np.arange(len(x)) / sr, x).astype(np.float32)
    return x


def flux(x):
    if len(x) < N_FFT:
        return np.zeros(0, dtype=np.float32)
    n = 1 + (len(x) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n)[:, None]
    win = np.hanning(N_FFT).astype(np.float32)
    lo, hi = int(60 * N_FFT / SR), int(8000 * N_FFT / SR)
    out = np.empty(n, dtype=np.float32)
    prev = None
    for s in range(0, n, 4096):  # in blocks: ten minutes never sits in memory as one big spectrogram
        frames = x[idx[s:s + 4096]] * win
        mag = np.log1p(100 * np.abs(np.fft.rfft(frames, axis=1))[:, lo:hi])
        d = np.diff(mag, axis=0, prepend=mag[:1] if prev is None else prev[None, :])
        out[s:s + len(mag)] = np.maximum(d, 0).sum(axis=1)
        prev = mag[-1]
    return out


def running_median(f, w):
    if len(f) == 0:
        return f
    pad = np.pad(f, w, mode="edge")
    view = np.lib.stride_tricks.sliding_window_view(pad, 2 * w + 1)
    return np.median(view, axis=1)


def find_onsets(x, offset=0.0, min_gap=0.06, sensitivity=1.0):
    """Times (seconds, plus offset) where a sound begins."""
    f = flux(x)
    if len(f) < 5:
        return []
    med = running_median(f, 20)
    thr = med * (1.0 + 0.6 / max(0.2, sensitivity)) + f.max() * 0.03 / max(0.2, sensitivity)
    peak = (f[2:-2] >= f[1:-3]) & (f[2:-2] >= f[3:-1]) & (f[2:-2] >= f[:-4]) & (f[2:-2] >= f[4:]) & (f[2:-2] > thr[2:-2])
    idx = np.nonzero(peak)[0] + 2
    out, last_i = [], None
    for i in idx:
        t = i * HOP / SR + LATENCY
        if out and t - out[-1] < min_gap:
            if f[i] > f[last_i]:
                out[-1], last_i = t, i
            continue
        out.append(t)
        last_i = i
    return [round(offset + t, 3) for t in out]


def onsets_of_file(fileobj, start=0.0, end=None, sensitivity=1.0):
    """(onsets, seconds of audio read) for an uploaded file."""
    with tempfile.NamedTemporaryFile(suffix=".audio") as tmp:
        for chunk in fileobj.chunks() if hasattr(fileobj, "chunks") else [fileobj.read()]:
            tmp.write(chunk)
        tmp.flush()
        x = read_audio(tmp.name, start, end)
    if len(x) < SR // 10:
        raise AudioError("No sound in this range of the file.")
    return find_onsets(x, offset=float(start or 0), sensitivity=sensitivity), len(x) / SR
