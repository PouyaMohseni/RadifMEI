"""One detection job, run as a Kubernetes Job by the Radif server: fetch the input, detect, send the result back.

Environment (set by the server when it starts the Job):
  RADIF_SERVER  the server inside the cluster, e.g. http://radif-server.radif.svc.cluster.local
  JOB_ID        the job's id
  JOB_TOKEN     the job's own secret (the server accepts the input and result calls only with it)
  JOB_KIND      onsets | page
  JOB_PARAMS    JSON: onsets {start, end}; page {key}

python worker.py  (or, by hand: python worker.py onsets FILE [start end] | python worker.py page FILE [key])
"""
import json
import os
import subprocess
import sys
import tempfile
import traceback
import urllib.request


# each kind in its own Python (madmom needs NumPy 1, homr NumPy 2)
PY = {"onsets": os.environ.get("PY_ONSETS", "/opt/onsets/bin/python"), "page": os.environ.get("PY_PAGE", "/opt/page/bin/python")}
PY["align"] = PY["onsets"]
HERE = os.path.dirname(os.path.abspath(__file__))


def run(kind, path, params):
    if kind not in PY:
        raise ValueError(f"Unknown job kind: {kind}")
    r = subprocess.run([PY[kind], os.path.join(HERE, "run_one.py"), kind, path, json.dumps(params)], capture_output=True, text=True, timeout=1800)
    sys.stderr.write(r.stderr[-4000:])
    if r.returncode:
        lines = [l for l in r.stderr.strip().splitlines() if l.strip()]
        raise RuntimeError(lines[-1] if lines else f"{kind} failed")
    return json.loads(r.stdout.strip().splitlines()[-1])


def call(method, url, token, body=None, ctype="application/json"):
    req = urllib.request.Request(url, data=body, method=method, headers={"X-Job-Token": token, **({"Content-Type": ctype} if body else {})})
    with urllib.request.urlopen(req, timeout=300) as r:
        return r.read()


def main():
    if len(sys.argv) > 2:  # by hand
        kind, path = sys.argv[1], sys.argv[2]
        params = {"start": float(sys.argv[3]), "end": float(sys.argv[4])} if kind == "onsets" and len(sys.argv) > 4 else ({"key": int(sys.argv[3])} if kind == "page" and len(sys.argv) > 3 else {})
        print(json.dumps(run(kind, path, params)))
        return
    base, jid, tok = os.environ["RADIF_SERVER"].rstrip("/"), os.environ["JOB_ID"], os.environ["JOB_TOKEN"]
    kind, params = os.environ["JOB_KIND"], json.loads(os.environ.get("JOB_PARAMS") or "{}")
    url = f"{base}/api/jobs/{jid}"
    try:
        data = call("GET", url + "/input", tok)
        path = os.path.join(tempfile.mkdtemp(), "input")
        with open(path, "wb") as f:
            f.write(data)
        out = run(kind, path, params)
        call("POST", url + "/result", tok, json.dumps({"ok": True, "result": out}).encode())
    except Exception as e:
        traceback.print_exc()
        try:
            call("POST", url + "/result", tok, json.dumps({"ok": False, "error": str(e)[:500]}).encode())
        except Exception:
            traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
