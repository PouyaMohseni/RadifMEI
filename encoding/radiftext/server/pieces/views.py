"""The API the editor calls (JSON in, JSON out). Signed-in requests carry Authorization: Bearer <token>.

  POST   /api/auth/register   {email, password, name?}  a new account → {token, user}
  POST   /api/auth/login      {email, password}    → {token, user}
  POST   /api/auth/logout
  GET    /api/me                                   who is signed in
  PATCH  /api/me              {name} or {old_password, password}
  GET    /api/pieces                               the public pieces (the menu)
  GET    /api/pieces?mine=1                        your own pieces
  GET    /api/review                               superusers: the pieces waiting for approval
  GET    /api/examples                             the site examples a superuser has replaced
  POST   /api/pieces          {title, folder, rt, align, status, example?}
  GET    /api/pieces/<id>
  PATCH  /api/pieces/<id>     (any of the above)
  DELETE /api/pieces/<id>
  POST   /api/pieces/<id>/review {decision: approve | return, note?}   superusers
"""
import json
import re
from functools import wraps

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import MAX_ALIGN, MAX_PIECES, MAX_RT, ApiToken, Piece, Profile, sha

User = get_user_model()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def api(*methods):
    """JSON in and out, the signed-in user from the token, errors as {"error": …}. No cookies: no CSRF."""
    def deco(fn):
        @csrf_exempt
        @require_http_methods(list(methods))
        @wraps(fn)
        def view(request, *a, **kw):
            request.api_user = None
            auth = request.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                tok = ApiToken.objects.select_related("user").filter(key_hash=sha(auth[7:].strip())).first()
                if tok and tok.user.is_active:
                    request.api_user = tok.user
                    if not tok.last_used or (timezone.now() - tok.last_used).total_seconds() > 3600:
                        ApiToken.objects.filter(pk=tok.pk).update(last_used=timezone.now())
            try:
                request.data = json.loads(request.body or b"{}") if request.method in ("POST", "PATCH") else {}
                if not isinstance(request.data, dict):
                    raise Problem("Send a JSON object.")
            except ValueError:
                return JsonResponse({"error": "Send JSON."}, status=400)
            try:
                out = fn(request, *a, **kw)
            except Problem as p:
                return JsonResponse({"error": str(p)}, status=p.status)
            return out if isinstance(out, JsonResponse) else JsonResponse(out, safe=False)
        return view
    return deco


def need_user(request):
    if not request.api_user:
        raise Problem("Sign in first.", 401)
    return request.api_user


def user_json(u):
    prof, _ = Profile.objects.get_or_create(user=u)
    return {"email": u.email, "name": prof.name, "superuser": u.is_superuser,
            "pieces": u.pieces.count(), "max_pieces": None if u.is_superuser else MAX_PIECES}


def owner_name(p):
    prof = getattr(p.owner, "profile", None)
    return (prof.name if prof else "") or ""


def piece_json(p, user=None, full=True):
    d = {"id": p.id, "title": p.title, "folder": p.folder, "status": p.status, "example": p.example,
         "owner_name": owner_name(p), "updated_at": p.updated_at.isoformat(),
         "mine": bool(user and user.pk == p.owner_id), "review_note": p.review_note if user and user.pk == p.owner_id else ""}
    if full:
        d.update(rt=p.rt, align=p.align, editable=p.editable_by(user))
    return d


def notify(subject, body, to):
    to = [x for x in to if x]
    if to:
        send_mail(subject, body, None, to, fail_silently=True)


def superuser_emails():
    return list(User.objects.filter(is_superuser=True, is_active=True).exclude(email="").values_list("email", flat=True))


# ---------------------------------------------------------------- signing in: e-mail and password (no e-mail is sent;
# a forgotten password is reset by a superuser in /admin/)
def slow_down(request, email):
    """Ten tries an hour for an address, thirty from one place: guessing passwords takes forever."""
    ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR", "")
    for key, most in (("login-mail:" + sha(email), 10), ("login-ip:" + ip, 30)):
        n = cache.get_or_set(key, 0, 3600)
        if n >= most:
            raise Problem("Too many tries: wait an hour, or ask a superuser to reset your password.", 429)
        cache.incr(key)


def check_password(password, user=None):
    try:
        validate_password(password, user)
    except ValidationError as e:
        raise Problem(" ".join(e.messages))


@api("POST")
def auth_register(request):
    email = (request.data.get("email") or "").strip().lower()
    name = (request.data.get("name") or "").strip()[:80]
    password = request.data.get("password") or ""
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise Problem("That is not an e-mail address.")
    slow_down(request, email)
    if User.objects.filter(email__iexact=email).exists():
        raise Problem("There is an account with this e-mail already: sign in instead.", 409)
    check_password(password, User(username=email[:150], email=email))
    user = User.objects.create_user(username=email[:150], email=email, password=password)
    Profile.objects.update_or_create(user=user, defaults={"name": name})
    return {"token": ApiToken.issue(user), "user": user_json(user)}


@api("POST")
def auth_login(request):
    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password") or ""
    slow_down(request, email)
    user = User.objects.filter(email__iexact=email).first()
    if not user or not user.has_usable_password() or not user.check_password(password) or not user.is_active:
        raise Problem("Wrong e-mail or password.", 401)
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return {"token": ApiToken.issue(user), "user": user_json(user)}


@api("POST")
def auth_logout(request):
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        ApiToken.objects.filter(key_hash=sha(auth[7:].strip())).delete()
    return {"ok": True}


@api("GET", "PATCH")
def me(request):
    u = need_user(request)
    if request.method == "PATCH" and "name" in request.data:
        prof, _ = Profile.objects.get_or_create(user=u)
        prof.name = str(request.data["name"]).strip()[:80]
        prof.save()
    if request.method == "PATCH" and "password" in request.data:
        if not u.check_password(request.data.get("old_password") or ""):
            raise Problem("Your current password is not right.", 403)
        check_password(request.data["password"], u)
        u.set_password(request.data["password"])
        u.save()
        ApiToken.objects.filter(user=u).delete()  # signed out everywhere else
        return dict(user_json(u), token=ApiToken.issue(u))
    return user_json(u)


# ---------------------------------------------------------------- pieces
def apply_fields(p, data, user, creating):
    """The rules a browser cannot get round."""
    su = user.is_superuser
    for k, limit in (("title", 200), ("folder", 200)):
        if k in data:
            setattr(p, k, str(data[k] or "").strip()[:limit])
    if "rt" in data:
        rt = str(data["rt"] or "")
        if len(rt) > MAX_RT:
            raise Problem(f"The music text is too long (over {MAX_RT // 1000} thousand characters).")
        p.rt = rt
    if "align" in data:
        a = data["align"]
        if a is not None and not isinstance(a, dict):
            raise Problem("The alignment must be a JSON object.")
        if a is not None and len(json.dumps(a)) > MAX_ALIGN:
            raise Problem("The alignment is too big: a page image added from the computer is probably too large.")
        p.align = a
    if "example" in data:
        ex = data["example"] or None
        if ex != p.example and not su:
            raise Problem("Only a superuser edits the site's examples.", 403)
        p.example = ex
    changed_music = not creating and ("rt" in data or "align" in data)
    if "status" in data:
        st = data["status"]
        if st not in dict(Piece.STATUS):
            raise Problem("Unknown status.")
        if st == Piece.PUBLIC and not su and p.status != Piece.PUBLIC:
            st = Piece.PENDING  # a user's public piece waits for a superuser; a superuser's goes up directly
        if su and st in (Piece.PUBLIC, Piece.LINK) and st != p.status and p.owner_id != user.pk:
            p.reviewed_by, p.reviewed_at = user, timezone.now()
        p.status = st
    elif changed_music and p.status == Piece.PUBLIC and not su:
        p.status = Piece.PENDING  # a public piece changed by its owner waits again
    if p.example and p.status != Piece.PUBLIC and su:
        p.status = Piece.PUBLIC  # a superuser's edit of an example is the example


@api("GET", "POST")
def pieces(request):
    if request.method == "GET":
        if request.GET.get("mine"):
            u = need_user(request)
            qs = Piece.objects.filter(owner=u).order_by("-updated_at")
            return {"pieces": [piece_json(p, u, full=False) for p in qs], "user": user_json(u)}
        qs = Piece.objects.filter(status=Piece.PUBLIC, example__isnull=True).select_related("owner__profile")
        return {"pieces": [piece_json(p, request.api_user, full=False) for p in qs]}
    u = need_user(request)
    with transaction.atomic():
        if not u.is_superuser and Piece.objects.select_for_update().filter(owner=u).count() >= MAX_PIECES:
            raise Problem(f"You can keep {MAX_PIECES} pieces. Delete one to save another.", 403)
        p = Piece(owner=u)
        apply_fields(p, request.data, u, creating=True)
        if p.example and Piece.objects.filter(example=p.example).exists():
            raise Problem("This example is saved already: open it and save over it.", 409)
        p.save()
    if p.status == Piece.PENDING:
        notify(f"Waiting for approval: {p.title or p.id}", f"{owner_name(p) or u.email} asks to add “{p.title}” to the menu.\n\n"
               f"{settings.EDITOR_URL.split('#')[0]}p/{p.id}", superuser_emails())
    return piece_json(p, u)


@api("GET", "PATCH", "DELETE")
def piece(request, pid):
    p = Piece.objects.select_related("owner__profile").filter(id=pid).first()
    u = request.api_user
    if not p or not p.readable_by(u):
        raise Problem("No such piece (or it is private).", 404)
    if request.method == "GET":
        return piece_json(p, u)
    if not p.editable_by(u):
        raise Problem("Only its owner or a superuser can change this piece.", 403)
    if request.method == "DELETE":
        p.delete()
        return {"deleted": pid}
    was = p.status
    apply_fields(p, request.data, u, creating=False)
    if p.example and Piece.objects.filter(example=p.example).exclude(id=p.id).exists():
        raise Problem("Another piece replaces this example already.", 409)
    p.save()
    if p.status == Piece.PENDING and was != Piece.PENDING:
        notify(f"Waiting for approval: {p.title or p.id}", f"{owner_name(p) or p.owner.email} asks to add “{p.title}” to the menu.\n\n"
               f"{settings.EDITOR_URL.split('#')[0]}p/{p.id}", superuser_emails())
    return piece_json(p, u)


@api("POST")
def review(request, pid):
    u = need_user(request)
    if not u.is_superuser:
        raise Problem("Only a superuser approves pieces.", 403)
    p = Piece.objects.select_related("owner").filter(id=pid).first()
    if not p:
        raise Problem("No such piece.", 404)
    decision, note = request.data.get("decision"), str(request.data.get("note") or "")
    if decision == "approve":
        p.approve(u)
        msg = f"“{p.title}” is in the Radif Editor menu now."
    elif decision == "return":
        p.send_back(u, note)
        msg = f"“{p.title}” was not added to the menu yet." + (f"\n\nThe note: {note}" if note else "") + "\n\nIt is still shared by its link."
    else:
        raise Problem("decision: approve or return.")
    p.save()
    if p.owner_id != u.pk:
        notify("Radif Editor: your piece", msg + f"\n\n{settings.EDITOR_URL.split('#')[0]}p/{p.id}", [p.owner.email])
    return piece_json(p, u)


@api("GET")
def review_list(request):
    u = need_user(request)
    if not u.is_superuser:
        raise Problem("Only a superuser approves pieces.", 403)
    qs = Piece.objects.filter(status=Piece.PENDING).select_related("owner__profile").order_by("updated_at")
    return {"pieces": [dict(piece_json(p, u, full=False), owner_email=p.owner.email) for p in qs]}


@api("GET")
def examples(request):
    """The site examples a superuser has edited here: the editor shows these instead of its own copies."""
    qs = Piece.objects.filter(example__isnull=False, status=Piece.PUBLIC)
    return {"examples": {p.example: {"id": p.id, "rt": p.rt, "align": p.align, "updated_at": p.updated_at.isoformat()} for p in qs}}


@api("GET")
def health(request):
    return {"ok": True}
