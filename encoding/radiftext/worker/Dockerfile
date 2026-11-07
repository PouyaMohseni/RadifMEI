# The Radif detection workers: one Kubernetes Job per page or recording, started by the server. Two images:
#   onsets  madmom (CNN, RNN) + Basic Pitch, CPU only, small        docker build --target onsets -t radif-worker-onsets .
#   page    homr's segmentation network, CUDA when GPU=1            docker build --target page --build-arg GPU=1 -t radif-worker-page .
# (madmom needs NumPy 1 and homr NumPy 2: each image holds one of them.)

FROM python:3.11-slim AS onsets
# numba's compiled code is kept in the image for a generic x86 processor: compiled for the build machine's own model, it
# would be thrown away and compiled again in every job on the cluster's (older) processors
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 NUMBA_CACHE_DIR=/opt/numba-cache NUMBA_CPU_NAME=generic PY_ONSETS=/opt/onsets/bin/python
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 build-essential git && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements-onsets.txt ./
# madmom from a fixed commit (its last release does not build on current Python); Basic Pitch without its TensorFlow
# dependency (only its ONNX model is used)
RUN python -m venv /opt/onsets \
    && /opt/onsets/bin/pip install -r requirements-onsets.txt \
    && /opt/onsets/bin/pip install --no-build-isolation "madmom @ git+https://github.com/CPJKU/madmom.git@27f032e8947204902c675e5e341a3faf5dc86dae" \
    && /opt/onsets/bin/pip install --no-deps basic-pitch==0.4.0 \
    && apt-get purge -y build-essential git && apt-get autoremove -y && rm -rf /var/lib/apt/lists/* /root/.cache
COPY worker.py run_one.py onsets_vote.py align_job.py ./
# compile once, here: numba (librosa, resampy) otherwise compiles in every job, which takes minutes on a small node
RUN mkdir -p /opt/numba-cache && /opt/onsets/bin/python -c "import numpy as np, soundfile as sf; t=np.arange(44100*3)/44100; x=np.zeros_like(t); [x.__setitem__(slice(int(s*44100), int(s*44100)+4410), np.sin(2*np.pi*220*t[:4410])*np.exp(-t[:4410]*30)) for s in (0.5, 1.2, 2.0)]; sf.write('/tmp/warm.wav', x, 44100, subtype='PCM_16')" \
    && /opt/onsets/bin/python run_one.py onsets /tmp/warm.wav '{}' \
    && /opt/onsets/bin/python run_one.py align /tmp/warm.wav '{"notes": [{"id": "a", "cents": 5700, "beats": 1}, {"id": "b", "cents": 5700, "beats": 1}, {"id": "c", "cents": 5700, "beats": 1}]}' \
    && rm /tmp/warm.wav && chmod -R a+rwX /opt/numba-cache
RUN useradd --uid 10002 --create-home radif
USER 10002
ENTRYPOINT ["python", "worker.py"]

FROM python:3.11-slim AS page
ARG GPU=0
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PY_PAGE=/opt/page/bin/python
WORKDIR /app
COPY requirements-page.txt ./
# homr; with GPU=1 its ONNX runtime is the CUDA one, with CUDA and cuDNN from pip; the network's weights in the image
RUN python -m venv /opt/page \
    && /opt/page/bin/pip install -r requirements-page.txt \
    && if [ "$GPU" = "1" ]; then /opt/page/bin/pip uninstall -y onnxruntime && /opt/page/bin/pip install "onnxruntime-gpu[cuda,cudnn]>=1.24.1,<2"; fi \
    && /opt/page/bin/python -c "import homr.main as M; M.download_weights(False, False, False); M.download_weights(True, False, False)" \
    && /opt/page/bin/python -c "import onnxruntime as o; print('page ok', o.get_available_providers())" \
    && rm -rf /root/.cache
COPY worker.py run_one.py page_detect.py ./
RUN useradd --uid 10002 --create-home radif
USER 10002
ENTRYPOINT ["python", "worker.py"]
