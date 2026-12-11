# The Radif Editor server as an image. Built from encoding/radiftext (the context), so the site's examples come along:
#   docker build -f server/Dockerfile -t radif-server encoding/radiftext
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 \
    DB_PATH=/data/db.sqlite3

# ffmpeg reads every audio format for the onsets; libsndfile is the fallback; node indexes the notes (radiftext.js)
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libsndfile1 nodejs \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY server/requirements.txt server/requirements-image.txt ./
RUN pip install -r requirements.txt -r requirements-image.txt

COPY server/ ./
COPY examples/ ./examples/
COPY radiftext.js radiftext-data.js ./
# the research MCP server (run as its own deployment: deploy/k8s/mcp.yaml)
COPY research-mcp/ /opt/research-mcp/
RUN pip install /opt/research-mcp
RUN rm -f .env db.sqlite3 radif-server.zip \
    && SECRET_KEY=build-only python manage.py collectstatic --noinput -v0 \
    && useradd --uid 10001 --create-home radif && mkdir -p /data && chown radif /data

USER 10001
EXPOSE 8000
VOLUME ["/data"]
ENTRYPOINT ["/app/deploy/entrypoint.sh"]
CMD ["gunicorn", "radif_server.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "300", "--access-logfile", "-"]
