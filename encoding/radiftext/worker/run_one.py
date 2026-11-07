"""Run one detection in this Python and print its result as JSON (called by worker.py): run_one.py KIND FILE PARAMS"""
import json
import sys
import time

kind, path, params = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
if kind == "onsets":
    from onsets_vote import find_onsets
    t0 = time.time()
    found, dur, counts = find_onsets(path, params.get("start") or 0.0, params.get("end"))
    out = {"onsets": found, "seconds": round(dur, 3), "took": round(time.time() - t0, 2), "methods": counts, "gpu": False}
elif kind == "align":
    from align_job import align
    t0 = time.time()
    times, shift, dur, n_on = align(path, params.get("notes") or [], params.get("start") or 0.0, params.get("end"))
    out = {"times": times, "shift_cents": shift, "seconds": round(dur, 3), "onsets": n_on, "took": round(time.time() - t0, 2), "gpu": False}
else:
    import onnxruntime as ort
    from page_detect import detect_page
    gpu = "CUDAExecutionProvider" in ort.get_available_providers()
    out = detect_page(path, int(params.get("key") or 0), gpu=gpu)
    out["gpu"] = gpu
print(json.dumps(out))
