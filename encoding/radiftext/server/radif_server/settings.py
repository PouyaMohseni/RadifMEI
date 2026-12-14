"""Radif Editor's server: accounts and saved pieces, for the editor at radif.music.

Everything that differs between a computer and a server comes from the environment (or a .env file beside
manage.py): see .env.example.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env(path):
    """KEY=value lines (no export, no quotes needed); the real environment wins."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_env(BASE_DIR / ".env")
env = os.environ.get


def env_list(name, default=""):
    return [x.strip() for x in env(name, default).split(",") if x.strip()]


DEBUG = env("DEBUG", "0") == "1"
SECRET_KEY = env("SECRET_KEY") or ("dev-only-not-secret" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("Set SECRET_KEY (see .env.example).")
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "pieces",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.gzip.GZipMiddleware",  # the corpus is 18 MB of JSON, about 1 MB compressed
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# in the image, the app serves its own static files (PythonAnywhere serves them itself)
try:
    import whitenoise  # noqa: F401
    MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")
except ImportError:
    pass

ROOT_URLCONF = "radif_server.urls"
WSGI_APPLICATION = "radif_server.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# SQLite in WAL mode with synchronous=NORMAL: a commit appends to the log instead of waiting on the disk (a save took ~5 s on
# the cluster's volume, ~1 s per commit); safe on the local-path volume, and the nightly backup uses SQLite's backup API.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": env("DB_PATH", str(BASE_DIR / "db.sqlite3")),
                         "OPTIONS": {"init_command": "PRAGMA journal_mode=WAL; PRAGMA synchronous=NORMAL; PRAGMA busy_timeout=5000;",
                                     "transaction_mode": "IMMEDIATE"}}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "en"
TIME_ZONE = "UTC"
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "static"

# a piece's text and alignment arrive as one JSON body: room for a page image or two inside it
DATA_UPLOAD_MAX_MEMORY_SIZE = 16_000_000  # a save may carry page images (taken out into files)

# the editor (another site) calls the API with a token in a header: no cookies cross sites
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "https://radif.music,https://radif.simssa.ca,http://127.0.0.1:8765,http://localhost:8765")
CORS_ALLOW_HEADERS = ["authorization", "content-type"]
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")

# the editor's address (in the e-mails to superusers, when e-mail is set up)
EDITOR_URL = env("EDITOR_URL", "https://radif.music/")
# the site's own addresses: an e-mailed link opens at the one the request came to
SITE_HOSTS = env_list("SITE_HOSTS", "radif.music,radif.simssa.ca")
API_URL = env("API_URL", "").rstrip("/")  # the server's public address (page image files); else taken from the request

# e-mail: printed in the terminal on a computer; a real server sets EMAIL_HOST (Gmail, SES …)
if env("EMAIL_HOST"):
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_HOST = env("EMAIL_HOST")
    EMAIL_PORT = int(env("EMAIL_PORT", "587"))
    EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
    EMAIL_USE_TLS = env("EMAIL_USE_TLS", "1") == "1"
else:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "Radif Editor <no-reply@localhost>")

CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "radif_cache"}}

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True

LOGGING = {"version": 1, "disable_existing_loggers": False,
           "handlers": {"console": {"class": "logging.StreamHandler"}},
           "root": {"handlers": ["console"], "level": "WARNING"}}

# the research API: calls a token may make (a research token can be given lower limits of its own), and how many
# research tokens a person may hold
RESEARCH_PER_MINUTE = int(env("RESEARCH_PER_MINUTE", "20"))
RESEARCH_PER_DAY = int(env("RESEARCH_PER_DAY", "500"))
# the site's pages without a sign-in (Analysis): the counting tools only, per address
RESEARCH_PUBLIC_PER_MINUTE = int(env("RESEARCH_PUBLIC_PER_MINUTE", "60"))
RESEARCH_PUBLIC_PER_DAY = int(env("RESEARCH_PUBLIC_PER_DAY", "3000"))
RESEARCH_TOKENS_PER_USER = int(env("RESEARCH_TOKENS_PER_USER", "5"))
OAUTH_ISSUER = env("OAUTH_ISSUER", "https://radif.simssa.ca")  # the address apps sign in at (OAuth, for the MCP server)
LOGGING["loggers"] = {"research": {"handlers": ["console"], "level": "INFO", "propagate": False}}

# Sign in with Google: the OAuth client id (Google Cloud Console, a "Web application" client whose authorized JavaScript
# origins are the editor's).
GOOGLE_CLIENT_ID = env("GOOGLE_CLIENT_ID", "")
# New accounts: with Google (its address checked by Google), or with an e-mail address and a password (PASSWORD_SIGNUP),
# the account opening when the link e-mailed to the address is opened. Signing in sends no e-mail. A forgotten password:
# a link to set a new one, e-mailed on asking. The links work once, within PASSWORD_RESET_TIMEOUT.
PASSWORD_SIGNUP = env("PASSWORD_SIGNUP", "1") == "1"
PASSWORD_RESET_TIMEOUT = int(env("LINK_HOURS", "24")) * 3600

