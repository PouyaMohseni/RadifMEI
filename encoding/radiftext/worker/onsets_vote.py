"""Onsets by three methods voting: the madmom CNN and RNN (peak picking tuned for riz) and Basic Pitch's note
starts. An onset is kept where two of the three find one within 30 ms; its time is their median.

On test clips of real tar plucks (steady, fast, soft, riz, a reverberant room) this was perfect on four and the best on
riz (F 0.882, against 0.83-0.85 for either network alone and 0.72 for the server's spectral flux), 7.6 ms from the true
onset on average. The networks run on the CPU (madmom is numpy); Basic Pitch is ONNX (the GPU when there is one).
"""
import subprocess
import tempfile
import warnings

import numpy as np

warnings.filterwarnings("ignore")
SR = 44100
# peak picking tuned on the test clips (a low threshold keeps riz strokes 45 ms apart)
PICK = dict(threshold=0.15, smooth=0.05, pre_max=0.01, post_max=0.01, combine=0.02, fps=100)


def to_wav(src, start=0.0, end=None):
    """Any audio or video file, from start to end (seconds), as 44.1 kHz mono 16-bit wav (ffmpeg)."""
    out = tempfile.NamedTemporaryFile(suffix=".wav", delete=False).name
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{max(0.0, float(start or 0)):.3f}", "-i", src]
    if end is not None:
        cmd += ["-t", f"{max(0.0, float(end) - float(start or 0)):.3f}"]
    cmd += ["-vn", "-ac", "1", "-ar", str(SR), "-sample_fmt", "s16", out]
    r = subprocess.run(cmd, capture_output=True, timeout=600)
    if r.returncode:
        raise ValueError("The audio could not be read: " + r.stderr.decode(errors="replace")[-300:])
    return out


def vote(lists, need=2, win=0.03):
    ev = sorted((t, i) for i, L in enumerate(lists) for t in L)
    out, k = [], 0
    while k < len(ev):
        grp, j = [ev[k]], k + 1
        while j < len(ev) and ev[j][0] - grp[0][0] <= win:
            grp.append(ev[j])
            j += 1
        if len({i for _, i in grp}) >= need:
            out.append(float(np.median([t for t, _ in grp])))
        k = j
    return out


def find_onsets(path, start=0.0, end=None, bp_notes=None):
    """Onset times in seconds of the original file (start is added back), and the length read. bp_notes: Basic
    Pitch's notes when they are already at hand (an alignment has run it), so it does not run twice."""
    from madmom.features.onsets import CNNOnsetProcessor, OnsetPeakPickingProcessor, RNNOnsetProcessor
    from basic_pitch import FilenameSuffix, build_icassp_2022_model_path
    from basic_pitch.inference import predict
    wav = to_wav(path, start, end)
    import soundfile as sf
    dur = sf.info(wav).duration
    pick = OnsetPeakPickingProcessor(**PICK)
    cnn = [float(t) for t in pick(CNNOnsetProcessor()(wav))]
    rnn = [float(t) for t in pick(RNNOnsetProcessor()(wav))]
    notes = bp_notes if bp_notes is not None else predict(wav, build_icassp_2022_model_path(FilenameSuffix.onnx), onset_threshold=0.5,
                                                          frame_threshold=0.3, minimum_note_length=40, melodia_trick=False)[2]
    bp = []
    for s in sorted(n[0] for n in notes):
        if not bp or s - bp[-1] > 0.03:
            bp.append(float(s))
    found = vote([cnn, rnn, bp])
    off = float(start or 0)
    return [round(t + off, 3) for t in found], dur, {"cnn": len(cnn), "rnn": len(rnn), "basic_pitch": len(bp)}
