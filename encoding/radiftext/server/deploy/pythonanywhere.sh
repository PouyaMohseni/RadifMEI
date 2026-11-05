#!/bin/bash
# Set up (or update) the Radif Editor server on PythonAnywhere. Run in a PythonAnywhere Bash console:
#   cd ~ && unzip -o radif-server.zip -d radif-server && bash radif-server/deploy/pythonanywhere.sh
# It keeps .env and db.sqlite3 when run again (an update).
set -euo pipefail
APP="$HOME/radif-server"
HOST="${USER}.pythonanywhere.com"
cd "$APP"

PY=""
for v in 3.13 3.12 3.11 3.10; do command -v "python$v" >/dev/null && { PY="python$v"; break; }; done
[ -n "$PY" ] || { echo "No Python 3.10+ found."; exit 1; }
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q -r requirements.txt

if [ ! -f .env ]; then
  KEY=$(.venv/bin/python -c "import secrets; print(secrets.token_urlsafe(50))")
  cat > .env <<EOF
DEBUG=0
SECRET_KEY=$KEY
ALLOWED_HOSTS=$HOST
CORS_ALLOWED_ORIGINS=https://radif-editor.surge.sh
CSRF_TRUSTED_ORIGINS=https://$HOST
EDITOR_URL=https://radif-editor.surge.sh/

# E-mail to superusers when a piece waits for approval (optional). Free PythonAnywhere accounts can only send
# through Gmail: make an app password at https://myaccount.google.com/apppasswords and fill in the four lines below.
#EMAIL_HOST=smtp.gmail.com
#EMAIL_HOST_USER=youraddress@gmail.com
#EMAIL_HOST_PASSWORD=your-app-password
#DEFAULT_FROM_EMAIL=Radif Editor <youraddress@gmail.com>
EOF
  echo "Wrote .env (a new secret key)."
fi

# the database as it was, before anything changes it (the last 5 kept)
mkdir -p backups && [ -f db.sqlite3 ] && cp db.sqlite3 "backups/db-$(date +%Y%m%d-%H%M).sqlite3" && { ls -1t backups/db-*.sqlite3 | tail -n +6 | xargs -r rm --; }
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py createcachetable
.venv/bin/python manage.py collectstatic --noinput -v0
# the site's examples, for superusers to edit (an example already loaded, maybe edited, is kept)
.venv/bin/python manage.py load_examples || echo "Examples not loaded yet: make a superuser, then run: .venv/bin/python manage.py load_examples"
# the corpus tables (books, gushehs, recordings, pages) and a first version of every piece
.venv/bin/python manage.py reindex
# a copy of the database every time this runs (the last 14 are kept in backups/)
mkdir -p backups && .venv/bin/python manage.py dumpdata --natural-foreign --exclude contenttypes --exclude auth.permission --exclude sessions --exclude pieces.apitoken -o "backups/radif-$(date +%Y%m%d-%H%M).json.gz" && ls -1t backups/*.json.gz | tail -n +15 | xargs -r rm --
.venv/bin/python manage.py check --deploy --fail-level ERROR | tail -3

cat <<EOF

Done. If this is the first time, on the Web tab:
  1. Add a new web app > Manual configuration > the same Python ($PY).
  2. Virtualenv:  $APP/.venv
  3. WSGI configuration file: replace everything with the contents of $APP/deploy/wsgi_pythonanywhere.py
  4. Static files:  URL /static/  Directory $APP/static
  5. Force HTTPS: on.  Then Reload.
Make yourself a superuser:  cd $APP && .venv/bin/python manage.py superuser you@example.org
After an update: Reload on the Web tab.
EOF
