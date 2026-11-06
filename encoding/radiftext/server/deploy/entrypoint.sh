#!/bin/sh
# Bring the database up to date, then start the server (the CMD).
set -e
python manage.py migrate --noinput
python manage.py createcachetable
python manage.py load_examples || echo "Examples not loaded yet (no superuser): run load_examples after making one."
python manage.py reindex
exec "$@"
