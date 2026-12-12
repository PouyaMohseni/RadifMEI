"""OAuth 2.1 for apps that connect to the research API (claude.ai's connectors, and any MCP client that signs in):
the server's metadata (RFC 8414), dynamic client registration (RFC 7591), authorization codes with PKCE (S256 only),
access tokens that end after an hour and refresh tokens that turn over on each use, and revocation (RFC 7009).

The person approves on the site's own page (/authorize/), signed in as on the editor; that page calls
/api/oauth/authorize with their editor token. An app's access token is a research token (the research API alone,
never a piece's text), counted against the limits of its connection, and a connection is shown under Research
access, where it can be disconnected.
"""
import base64
import hashlib
import json
import secrets
from datetime import timedelta
from urllib.parse import urlencode, urlsplit

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import ApiToken, OAuthClient, OAuthCode, OAuthGrant, sha
from .views import Problem, api, need_user

SCOPE = "research"
ACCESS_SECONDS = 3600
REFRESH_DAYS = 60
CODE_MINUTES = 10


def issuer():
    return settings.OAUTH_ISSUER.rstrip("/")


def metadata(request):
    """/.well-known/oauth-authorization-server"""
    i = issuer()
    out = JsonResponse({
        "issuer": i,
        "authorization_endpoint": i + "/authorize/",
        "token_endpoint": i + "/api/oauth/token",
        "registration_endpoint": i + "/api/oauth/register",
        "revocation_endpoint": i + "/api/oauth/revoke",
        "response_types_supported": ["code"],
        "grant_types_supported": ["authorization_code", "refresh_token"],
        "code_challenge_methods_supported": ["S256"],
        "token_endpoint_auth_methods_supported": ["none"],
        "revocation_endpoint_auth_methods_supported": ["none"],
        "scopes_supported": [SCOPE],
        "service_documentation": i + "/RESEARCH.md",
    })
    out["Access-Control-Allow-Origin"] = "*"
    return out


def good_redirect(uri):
    """An app's own address: https anywhere, or http on this computer (a desktop client); no fragment."""
    try:
        u = urlsplit(uri)
    except ValueError:
        return False
    if u.fragment or not u.netloc or len(uri) > 2000:
        return False
    return u.scheme == "https" or (u.scheme == "http" and u.hostname in ("localhost", "127.0.0.1", "::1"))


def oauth_error(error, description, status=400):
    out = JsonResponse({"error": error, "error_description": description}, status=status)
    out["Cache-Control"] = "no-store"
    out["Access-Control-Allow-Origin"] = "*"
    return out


def form(request):
    if request.content_type == "application/json":
        try:
            d = json.loads(request.body or b"{}")
            return d if isinstance(d, dict) else {}
        except ValueError:
            return {}
    return request.POST.dict()


def too_many(request, what, most, seconds=3600):
    ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR", "")
    key = f"oauth-{what}:{ip}"
    n = cache.get_or_set(key, 0, seconds)
    if n >= most:
        return True
    cache.incr(key)
    return False


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def register(request):
    """POST {redirect_uris, client_name}: a new public client (no secret: it must use PKCE)."""
    if request.method == "OPTIONS":
        return cors(JsonResponse({}))
    if too_many(request, "register", 30):
        return oauth_error("invalid_request", "Too many registrations from here: try again in an hour.", 429)
    d = form(request)
    uris = d.get("redirect_uris")
    if not isinstance(uris, list) or not uris or len(uris) > 10 or not all(isinstance(u, str) and good_redirect(u) for u in uris):
        return oauth_error("invalid_redirect_uri", "redirect_uris: one to ten https addresses (or http on localhost).")
    method = d.get("token_endpoint_auth_method") or "none"
    if method != "none":
        return oauth_error("invalid_client_metadata", "Only public clients (token_endpoint_auth_method none, with PKCE).")
    for g in d.get("grant_types") or ["authorization_code"]:
        if g not in ("authorization_code", "refresh_token"):
            return oauth_error("invalid_client_metadata", f"grant type {g!r} is not offered.")
    c = OAuthClient.objects.create(client_id=secrets.token_urlsafe(24), name=str(d.get("client_name") or "")[:120],
                                   redirect_uris=uris)
    return cors(JsonResponse({
        "client_id": c.client_id, "client_id_issued_at": int(c.created_at.timestamp()), "client_name": c.name,
        "redirect_uris": uris, "token_endpoint_auth_method": "none",
        "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"], "scope": SCOPE,
    }, status=201))


def cors(resp):
    resp["Access-Control-Allow-Origin"] = "*"
    resp["Access-Control-Allow-Headers"] = "content-type, authorization"
    resp["Access-Control-Allow-Methods"] = "POST, OPTIONS"
    return resp


def client_of(d):
    c = OAuthClient.objects.filter(client_id=str(d.get("client_id") or "")).first()
    if not c:
        raise Problem("This app is not registered here (an unknown client_id).", 400)
    if d.get("redirect_uri") not in c.redirect_uris:
        raise Problem("The app asked to be sent back to an address it did not register.", 400)
    return c


def back(uri, **params):
    return uri + ("&" if "?" in uri else "?") + urlencode({k: v for k, v in params.items() if v not in (None, "")})


@api("POST")
def authorize(request):
    """The /authorize/ page's call, signed in with the editor's token. {client_id, redirect_uri, code_challenge,
    code_challenge_method, state, scope, resource, decision}: decision "check" says which app asks and whether this
    person approved it before; "allow" gives a code; "deny" refuses. The answer's redirect is where the page goes."""
    user = need_user(request)
    d = request.data
    c = client_of(d)
    decision = d.get("decision") or "check"
    grant = OAuthGrant.objects.filter(user=user, client=c).first()
    if decision == "check":
        return {"app": c.name or "An app", "redirect_host": urlsplit(d["redirect_uri"]).hostname,
                "approved_before": bool(grant), "user": user.get_full_name() or user.email}
    state = d.get("state")
    if decision == "deny":
        return {"redirect": back(d["redirect_uri"], error="access_denied", state=state, iss=issuer())}
    if decision != "allow":
        raise Problem("decision: check, allow or deny.")
    if (d.get("response_type") or "code") != "code":
        return {"redirect": back(d["redirect_uri"], error="unsupported_response_type", state=state, iss=issuer())}
    challenge = str(d.get("code_challenge") or "")
    if d.get("code_challenge_method") != "S256" or not 43 <= len(challenge) <= 128:
        return {"redirect": back(d["redirect_uri"], error="invalid_request", state=state, iss=issuer(),
                                 error_description="PKCE with S256 is required.")}
    scope = d.get("scope") or SCOPE
    if any(s not in (SCOPE,) for s in str(scope).split()):
        return {"redirect": back(d["redirect_uri"], error="invalid_scope", state=state, iss=issuer())}
    if not grant:
        grant = OAuthGrant.objects.create(user=user, client=c, scope=SCOPE)
    code = secrets.token_urlsafe(32)
    OAuthCode.objects.create(code_hash=sha(code), grant=grant, redirect_uri=d["redirect_uri"], challenge=challenge,
                             resource=str(d.get("resource") or "")[:2000],
                             expires_at=timezone.now() + timedelta(minutes=CODE_MINUTES))
    return {"redirect": back(d["redirect_uri"], code=code, state=state, iss=issuer())}


def s256(verifier):
    return base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()


def tokens_for(grant):
    """A new access token and a new refresh token (the old refresh token stops working)."""
    now = timezone.now()
    access, tok = ApiToken.issue(grant.user, scope=ApiToken.RESEARCH, name=(grant.client.name or "app")[:70] + " (app)",
                                 expires_at=now + timedelta(seconds=ACCESS_SECONDS), grant=grant)
    refresh = secrets.token_urlsafe(32)
    grant.refresh_hash, grant.refresh_expires, grant.last_used = sha(refresh), now + timedelta(days=REFRESH_DAYS), now
    grant.save(update_fields=["refresh_hash", "refresh_expires", "last_used"])
    grant.tokens.filter(expires_at__lte=now).delete()
    out = JsonResponse({"access_token": access, "token_type": "Bearer", "expires_in": ACCESS_SECONDS,
                        "refresh_token": refresh, "scope": grant.scope})
    out["Cache-Control"] = "no-store"
    out["Access-Control-Allow-Origin"] = "*"
    return out


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def token(request):
    """The token endpoint: grant_type authorization_code (code, redirect_uri, client_id, code_verifier) or
    refresh_token (refresh_token, client_id)."""
    if request.method == "OPTIONS":
        return cors(JsonResponse({}))
    if too_many(request, "token", 300):
        return oauth_error("invalid_request", "Too many token requests from here: try again later.", 429)
    d = form(request)
    gt = d.get("grant_type")
    c = OAuthClient.objects.filter(client_id=str(d.get("client_id") or "")).first()
    if not c:
        return oauth_error("invalid_client", "Unknown client_id.", 401)
    now = timezone.now()
    if gt == "authorization_code":
        code = OAuthCode.objects.select_related("grant__user", "grant__client").filter(code_hash=sha(str(d.get("code") or ""))).first()
        if not code or code.grant.client_id != c.pk:
            return oauth_error("invalid_grant", "Unknown code.")
        if code.used:  # a code used twice: someone may have copied it; the connection's tokens are cut off
            code.grant.tokens.all().delete()
            OAuthGrant.objects.filter(pk=code.grant_id).update(refresh_hash=None, refresh_expires=None)
            return oauth_error("invalid_grant", "This code was used already.")
        if code.expires_at <= now:
            return oauth_error("invalid_grant", "This code has expired: sign in again.")
        if d.get("redirect_uri") != code.redirect_uri:
            return oauth_error("invalid_grant", "redirect_uri differs from the one the code was given for.")
        if s256(str(d.get("code_verifier") or "")) != code.challenge:
            return oauth_error("invalid_grant", "code_verifier does not match the code_challenge.")
        if not code.grant.user.is_active:
            return oauth_error("invalid_grant", "This account is closed.")
        OAuthCode.objects.filter(pk=code.pk).update(used=True)
        OAuthCode.objects.filter(expires_at__lte=now).delete()
        return tokens_for(code.grant)
    if gt == "refresh_token":
        grant = OAuthGrant.objects.select_related("user", "client").filter(
            refresh_hash=sha(str(d.get("refresh_token") or "")), client=c).first()
        if not grant or not grant.refresh_expires or grant.refresh_expires <= now or not grant.user.is_active:
            return oauth_error("invalid_grant", "This refresh token is not valid (expired, used, or the app was disconnected).")
        return tokens_for(grant)
    return oauth_error("unsupported_grant_type", "grant_type: authorization_code or refresh_token.")


@csrf_exempt
@require_http_methods(["POST", "OPTIONS"])
def revoke(request):
    """RFC 7009: an access token stops; a refresh token ends the whole connection. Always 200."""
    if request.method == "OPTIONS":
        return cors(JsonResponse({}))
    d = form(request)
    t = sha(str(d.get("token") or ""))
    c = OAuthClient.objects.filter(client_id=str(d.get("client_id") or "")).first()
    if c:
        ApiToken.objects.filter(key_hash=t, grant__client=c).delete()
        OAuthGrant.objects.filter(refresh_hash=t, client=c).delete()
    return cors(JsonResponse({}))


def grant_json(g):
    return {"id": g.pk, "app": g.client.name or "An app", "created_at": g.created_at.isoformat(),
            "last_used": g.last_used.isoformat() if g.last_used else None}


@api("GET")
def connections(request):
    """The apps this person has connected (OAuth), for Research access."""
    user = need_user(request)
    return {"connections": [grant_json(g) for g in OAuthGrant.objects.filter(user=user).select_related("client").order_by("-created_at")]}


@api("DELETE")
def connection(request, gid):
    """Disconnect an app: its refresh token and every access token stop at once."""
    user = need_user(request)
    n, _ = OAuthGrant.objects.filter(user=user, pk=gid).delete()
    if not n:
        raise Problem("No such connected app.", 404)
    return {"ok": True}
