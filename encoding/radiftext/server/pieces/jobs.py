"""Detection jobs on the cluster: one Kubernetes Job per page image or recording, in the server's own namespace.

The worker image (encoding/radiftext/worker) fetches its input from the server and posts the result back, both with the
job's own token. Page jobs ask for a GPU (homr's network, three widths); onset jobs run on a CPU node (madmom's
networks and Basic Pitch are fast on a CPU). A page job still waiting for a GPU after GPU_WAIT seconds is started again
without one. Outside a cluster (no service-account token) there are no jobs, and the editor keeps its own detection.

Settings (environment): WORKER_IMAGE_PAGE and WORKER_IMAGE_ONSETS (or one WORKER_IMAGE for both), WORKER_PULL_SECRET
(ghcr), JOB_SERVER_URL (how a job reaches this server), JOB_GPU_KINDS (page), JOB_GPU_WAIT (120), JOB_GPU_NODE (the one GPU node to use, by name; any GPU node when empty).

prepull() fetches the images onto the nodes ahead of time (the page image on every GPU node, the onset image on the
server's node): short Jobs that hold no GPU and exit at once. The server runs it when it starts.
"""
import json
import os
import ssl
import urllib.request

SA = "/var/run/secrets/kubernetes.io/serviceaccount"
API = "https://kubernetes.default.svc"
env = os.environ.get


def image_for(kind):
    """An alignment runs in the onset image (Basic Pitch and the onset vote are there)."""
    k = "onsets" if kind == "align" else kind
    return env(f"WORKER_IMAGE_{k.upper()}") or env("WORKER_IMAGE")


def available():
    return bool(image_for("page") or image_for("onsets")) and os.path.exists(f"{SA}/token")


def _ns():
    try:
        return open(f"{SA}/namespace").read().strip()
    except OSError:
        return "radif"


def _call(method, path, body=None):
    ctx = ssl.create_default_context(cafile=f"{SA}/ca.crt")
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + open(f"{SA}/token").read().strip(), "Content-Type": "application/json"})
    with urllib.request.urlopen(req, context=ctx, timeout=20) as r:
        return json.loads(r.read() or b"{}")


def gpu_for(kind):
    return kind in (env("JOB_GPU_KINDS", "page") or "").split(",")


def launch(job, token, gpu):
    """Start the worker for this job; returns the Kubernetes Job's name."""
    name = f"radif-{job.kind}-{job.id}"[:63] + ("" if gpu else "-cpu")
    cpus = env("JOB_CPU", "4")  # a CPU job (onsets, alignment) gets this many cores, on a node that has them free
    pod = {
        "restartPolicy": "Never",
        "securityContext": {"runAsNonRoot": True, "runAsUser": 10002},
        "imagePullSecrets": [{"name": env("WORKER_PULL_SECRET", "ghcr")}],
        "containers": [{
            "name": "worker", "image": image_for(job.kind), "imagePullPolicy": "Always",  # a new image reaches every node
            "env": [{"name": "RADIF_SERVER", "value": env("JOB_SERVER_URL", "http://radif-server")},
                    {"name": "JOB_ID", "value": job.id}, {"name": "JOB_TOKEN", "value": token},
                    {"name": "JOB_KIND", "value": job.kind}, {"name": "JOB_PARAMS", "value": json.dumps(job.params)}]
                   + ([] if gpu else [{"name": k, "value": cpus} for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")]),
            "resources": {"requests": {"cpu": "1" if gpu else cpus, "memory": "2Gi"}, "limits": {"memory": "6Gi"}},
        }],
    }
    if gpu:
        pod["runtimeClassName"] = "nvidia"
        pod["nodeSelector"] = {"gpu": "true", **({"kubernetes.io/hostname": env("JOB_GPU_NODE")} if env("JOB_GPU_NODE") else {})}
        pod["tolerations"] = [{"key": "nvidia.com/gpu", "operator": "Exists", "effect": "NoSchedule"}]
        pod["containers"][0]["resources"]["limits"]["nvidia.com/gpu"] = 1
    else:  # never on the control plane; away from the server when there is room (the server stays quick, the job
        # gets its cores; the image is pulled in seconds)
        pod["affinity"] = {"nodeAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": [
            {"matchExpressions": [{"key": "kubernetes.io/hostname", "operator": "NotIn", "values": ["k3s-test"]}]}]}},
            "podAntiAffinity": {"preferredDuringSchedulingIgnoredDuringExecution": [{"weight": 100, "podAffinityTerm": {
                "labelSelector": {"matchLabels": {"app": "radif-server"}}, "topologyKey": "kubernetes.io/hostname"}}]}}
    body = {"apiVersion": "batch/v1", "kind": "Job",
            "metadata": {"name": name, "labels": {"app": "radif-worker", "radif-job": job.id}},
            "spec": {"backoffLimit": 0, "activeDeadlineSeconds": 1200, "ttlSecondsAfterFinished": 900,
                     "template": {"metadata": {"labels": {"app": "radif-worker", "radif-job": job.id}}, "spec": pod}}}
    _call("POST", f"/apis/batch/v1/namespaces/{_ns()}/jobs", body)
    return name


def state(name):
    """queued (its pod waiting: for a node, a GPU or its image) | running | failed | gone, and why when it waits."""
    try:
        j = _call("GET", f"/apis/batch/v1/namespaces/{_ns()}/jobs/{name}")
    except urllib.error.HTTPError as e:
        return ("gone", "") if e.code == 404 else ("unknown", str(e))
    st = j.get("status", {})
    if st.get("failed"):
        return "failed", "the worker stopped"
    if st.get("active"):
        pods = _call("GET", f"/api/v1/namespaces/{_ns()}/pods?labelSelector=job-name%3D{name}").get("items", [])
        for p in pods:
            if p.get("status", {}).get("phase") == "Pending":
                why = [c.get("reason", "") for c in p["status"].get("conditions", []) if c.get("status") == "False"]
                return "queued", ",".join(w for w in why if w)
        return "running", ""
    return "queued", ""


def delete(name):
    try:
        _call("DELETE", f"/apis/batch/v1/namespaces/{_ns()}/jobs/{name}?propagationPolicy=Background")
    except Exception:
        pass


def prepull():
    """The worker images onto the nodes before anyone waits for them; returns the Jobs started."""
    import time
    stamp, started = time.strftime("%m%d%H%M%S"), []
    near_server = {"podAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": [
        {"labelSelector": {"matchLabels": {"app": "radif-server"}}, "topologyKey": "kubernetes.io/hostname"}]}}
    for kind, n, place in (("page", 1 if env("JOB_GPU_NODE") else 2, "gpu"), ("onsets", 1, "server")):
        img = image_for(kind)
        if not img:
            continue
        name = f"radif-prepull-{kind}-{stamp}"
        pod = {"restartPolicy": "Never", "securityContext": {"runAsNonRoot": True, "runAsUser": 10002},
               "imagePullSecrets": [{"name": env("WORKER_PULL_SECRET", "ghcr")}],
               "containers": [{"name": "pull", "image": img, "imagePullPolicy": "Always", "command": ["python", "-c", "print('ready')"],
                               "resources": {"requests": {"cpu": "10m", "memory": "32Mi"}, "limits": {"memory": "128Mi"}}}]}
        if place == "gpu":  # on the GPU node in use, or one on each (no GPU asked for)
            pod["nodeSelector"] = {"gpu": "true", **({"kubernetes.io/hostname": env("JOB_GPU_NODE")} if env("JOB_GPU_NODE") else {})}
            pod["tolerations"] = [{"key": "nvidia.com/gpu", "operator": "Exists", "effect": "NoSchedule"}]
            pod["affinity"] = {"podAntiAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": [
                {"labelSelector": {"matchLabels": {"radif-prepull": name}}, "topologyKey": "kubernetes.io/hostname"}]}}
        else:
            pod["affinity"] = near_server
        body = {"apiVersion": "batch/v1", "kind": "Job", "metadata": {"name": name, "labels": {"app": "radif-prepull"}},
                "spec": {"completions": n, "parallelism": n, "backoffLimit": 2, "activeDeadlineSeconds": 1800, "ttlSecondsAfterFinished": 600,
                         "template": {"metadata": {"labels": {"app": "radif-prepull", "radif-prepull": name}}, "spec": pod}}}
        try:
            _call("POST", f"/apis/batch/v1/namespaces/{_ns()}/jobs", body)
            started.append(name)
        except Exception as e:
            started.append(f"{name}: {e}")
    return started
