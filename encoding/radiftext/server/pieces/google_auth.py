"""Sign in with Google: the editor gets an ID token from Google Identity Services and sends it here; Google's own
tokeninfo endpoint checks its signature and expiry, and we check it was made for our client, by Google, for a verified
address. Nothing is stored but the account's Google id (sub)."""
import json
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings

TOKENINFO = "https://oauth2.googleapis.com/tokeninfo?id_token="
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


class GoogleError(Exception):
    pass


def google_identity(credential):
    """The verified identity in a Google ID token: {sub, email, name}; GoogleError if it is not one of ours."""
    if not settings.GOOGLE_CLIENT_ID:
        raise GoogleError("Google sign-in is not set up on this server.")
    if not credential or len(credential) > 4096:
        raise GoogleError("No Google credential.")
    try:
        with urllib.request.urlopen(TOKENINFO + urllib.parse.quote(credential), timeout=10) as r:
            info = json.loads(r.read().decode())
    except urllib.error.HTTPError:
        raise GoogleError("Google did not accept this sign-in: try again.")
    except (urllib.error.URLError, OSError, ValueError):
        raise GoogleError("Google could not be reached: try again.")
    if info.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise GoogleError("This sign-in was made for another site.")
    if info.get("iss") not in ISSUERS:
        raise GoogleError("This sign-in was not made by Google.")
    if str(info.get("email_verified")).lower() != "true" or not info.get("email"):
        raise GoogleError("Google has not verified this address.")
    try:
        if int(info.get("exp", 0)) < time.time():
            raise GoogleError("This sign-in has expired: try again.")
    except (TypeError, ValueError):
        raise GoogleError("This sign-in has no expiry.")
    return {"sub": str(info["sub"]), "email": info["email"].strip().lower(), "name": (info.get("name") or "").strip()[:80]}
