"""Detection jobs on the cluster: one Kubernetes Job per page image or recording, in the server's own namespace.

The worker image (encoding/radiftext/worker) fetches its input from the server and posts the result back, both with the
job's own token. Page jobs ask for a GPU (homr's network, three widths); onset jobs run on a CPU node (madmom's
networks and Basic Pitch are fast on a CPU). A page job still waiting for a GPU after GPU_WAIT seconds is started again
without one. Outside a cluster (no service-account token) there are no jobs, and the editor keeps its own detection.

Settings (environment): WORKER_IMAGE, WORKER_PULL_SECRET (ghcr), JOB_SERVER_URL (how a job reaches this server),
JOB_GPU_KINDS (page), JOB_GPU_WAIT (120).
"""
import json
import os
import ssl
import urllib.request

SA = "/var/run/secrets/kubernetes.io/serviceaccount"
API = "https://kubernetes.default.svc"
env = os.environ.get


def available():
    return bool(env("WORKER_IMAGE")) and os.path.exists(f"{SA}/token")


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
    pod = {
        "restartPolicy": "Never",
        "securityContext": {"runAsNonRoot": True, "runAsUser": 10002},
        "imagePullSecrets": [{"name": env("WORKER_PULL_SECRET", "ghcr")}],
        "containers": [{
            "name": "worker", "image": env("WORKER_IMAGE"), "imagePullPolicy": "Always",  # a new image reaches every node
            "env": [{"name": "RADIF_SERVER", "value": env("JOB_SERVER_URL", "http://radif-server")},
                    {"name": "JOB_ID", "value": job.id}, {"name": "JOB_TOKEN", "value": token},
                    {"name": "JOB_KIND", "value": job.kind}, {"name": "JOB_PARAMS", "value": json.dumps(job.params)}],
            "resources": {"requests": {"cpu": "1", "memory": "2Gi"}, "limits": {"memory": "6Gi"}},
        }],
    }
    if gpu:
        pod["runtimeClassName"] = "nvidia"
        pod["nodeSelector"] = {"gpu": "true"}
        pod["tolerations"] = [{"key": "nvidia.com/gpu", "operator": "Exists", "effect": "NoSchedule"}]
        pod["containers"][0]["resources"]["limits"]["nvidia.com/gpu"] = 1
    else:  # never on the control plane; beside the server when there is room (its node keeps the image)
        pod["affinity"] = {"nodeAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": [
            {"matchExpressions": [{"key": "kubernetes.io/hostname", "operator": "NotIn", "values": ["k3s-test"]}]}]}},
            "podAffinity": {"preferredDuringSchedulingIgnoredDuringExecution": [{"weight": 100, "podAffinityTerm": {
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
