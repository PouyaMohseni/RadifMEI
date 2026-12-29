"""The API the editor calls (JSON in, JSON out). Signed-in requests carry Authorization: Bearer <token>.

  POST   /api/auth/register   {email, password, name?}  a new account → {token, user}
  POST   /api/auth/login      {email, password}    → {token, user}
  POST   /api/auth/logout
  GET    /api/me                                   who is signed in
  PATCH  /api/me              {name} or {old_password, password}
  GET    /api/pieces                               the public pieces (the menu)
  GET    /api/pieces?mine=1                        your own pieces, and the ones assigned to you (editing); &todo=1: not
                              proofread yet (an agent's queue: see AGENTS.md)
  GET    /api/review                               editors and superusers: the submitted pieces
  GET    /api/examples                             the site examples a superuser has replaced
  POST   /api/pieces          {title, folder, rt, align, status, example?}
  GET    /api/pieces/<id>
  PATCH  /api/pieces/<id>     (any of the above; with "base": the version you started from, a save is refused with
                              409 when someone saved after it)
  DELETE /api/pieces/<id>
  POST   /api/pieces/<id>/review {decision: approve | return, note?}   superusers, and the piece's editors
  GET    /api/pieces/<id>/versions                 its saved states, every one kept, with who saved each (superusers and
                              the editors and agents it is assigned to)
  GET    /api/pieces/<id>/versions/<n>             one state, in full
  POST   /api/pieces/<id>/versions/<n>/restore     saves that state again (as a new version)
  GET    /api/corpus                               the pieces you may see (public; yours; submitted, for an editor), with
                              book, dastgah and gusheh; every other piece of the books "closed": its name, tags
                              (public, proofread) and notes only, no text or images
  GET    /api/assignments                         superusers: every piece with its proofreaders; POST {pieces, email,
                              assign} gives pieces to an editor or agent (or takes them away); POST {pieces, status}
                              publishes them (public), shares them by link, or makes them private
  GET    /api/books/<key>/pages                   a book's scanned pages and its pieces on them (a superuser, or an
                              editor of one of its pieces); POST span {piece, first, last}, split {piece, at, gusheh,
                              number?}, add {first, last, mode, gusheh, number?}, join {piece, with}
  GET    /api/order                                the gushehs of each dastgah in the books' order (a consensus)
  GET    /api/catalog                              the books, dastgahs and gushehs, with their pieces
  (onsets and jobs: only for the people a superuser lets run on the server)
  POST   /api/onsets          multipart: audio (a file), start?, end?, sensitivity?, url?  → {onsets, seconds}
  POST   /api/jobs            multipart: kind (page | onsets | align), file, params (JSON: page {key}, onsets {start,
                              end}, align {notes, start, end})
                              → {id, status, result?}: a detection on the cluster (a page's staves and noteheads,
                              a recording's onsets); 503 when the server has no cluster to run it on
  GET    /api/jobs/<id>                            → {id, kind, status, result | error, waiting?}
  GET    /api/jobs/<id>/input                      the worker: the file (X-Job-Token)
  POST   /api/jobs/<id>/result {ok, result | error}   the worker: its answer (X-Job-Token)
"""
import json
import re
from functools import wraps

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, HttpResponseNotModified, JsonResponse
from django.utils.cache import patch_vary_headers
from django.utils import timezone
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from .models import MAX_ALIGN, MAX_PIECES, MAX_RT, ApiToken, Book, OAuthGrant, BookPage, DetectJob, Gusheh, Mode, OnsetRun, Piece, PieceVersion, Profile, can_run, is_agent, is_editor, sha

User = get_user_model()
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class Problem(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def api(*methods, research=False):
    """JSON in and out, the signed-in user from the token, errors as {"error": …}. No cookies: no CSRF. A research
    token opens only the views made with research=True (the research API)."""
    def deco(fn):
        @csrf_exempt
        @require_http_methods(list(methods))
        @wraps(fn)
        def view(request, *a, **kw):
            request.api_user = None
            request.api_token = None
            auth = request.headers.get("Authorization", "")
            if auth.startswith("Bearer "):
                tok = ApiToken.objects.select_related("user").filter(key_hash=sha(auth[7:].strip())).first()
                if tok and tok.expires_at and tok.expires_at <= timezone.now():  # an app's access token, ended
                    tok = None
                if tok and tok.scope == ApiToken.RESEARCH and not research:
                    return JsonResponse({"error": "This token is for the research API only."}, status=403)
                if tok and tok.user.is_active:
                    request.api_user = tok.user
                    request.api_token = tok
                    if not tok.last_used or (timezone.now() - tok.last_used).total_seconds() > 3600:
                        ApiToken.objects.filter(pk=tok.pk).update(last_used=timezone.now())
                        if tok.grant_id:
                            OAuthGrant.objects.filter(pk=tok.grant_id).update(last_used=timezone.now())
            try:
                if request.content_type == "multipart/form-data":
                    request.data = request.POST.dict()
                else:
                    request.data = json.loads(request.body or b"{}") if request.method in ("POST", "PATCH") else {}
                if not isinstance(request.data, dict):
                    raise Problem("Send a JSON object.")
            except ValueError:
                return JsonResponse({"error": "Send JSON."}, status=400)
            try:
                out = fn(request, *a, **kw)
            except Problem as p:
                return JsonResponse({"error": str(p)}, status=p.status)
            return out if isinstance(out, HttpResponse) else JsonResponse(out, safe=False)
        return view
    return deco


def need_user(request):
    if not request.api_user:
        raise Problem("Sign in first.", 401)
    return request.api_user


def need_runner(request):
    """Runs on the server (GPU jobs, onsets) are for the people a superuser lets run them, not every account."""
    u = need_user(request)
    if not can_run(u):
        raise Problem("Runs on the server are open only to the people the admin gives access.", 403)
    return u


def user_json(u):
    prof, _ = Profile.objects.get_or_create(user=u)
    return {"email": u.email, "name": prof.name, "superuser": u.is_superuser, "role": prof.role if prof else "", "agent": is_agent(u),
            "google": bool(prof.google_sub), "has_password": u.has_usable_password(),
            "editor": is_editor(u), "can_run": can_run(u),
            "pieces": u.pieces.count(), "max_pieces": None if u.is_superuser else MAX_PIECES}


def owner_name(p):
    prof = getattr(p.owner, "profile", None)
    return (prof.name if prof else "") or ""


def piece_json(p, user=None, full=True):
    d = {"id": p.id, "title": p.title, "folder": p.folder, "status": p.status, "example": p.example,
         "owner_name": owner_name(p), "updated_at": p.updated_at.isoformat(),
         "mine": bool(user and user.pk == p.owner_id), "review_note": p.review_note if user and user.pk == p.owner_id else ""}
    if user and user.is_authenticated and p.pk:
        d["editing"] = p.edited_by(user)
        d["approvable"] = p.status == Piece.PENDING and p.approvable_by(user)
        d["may_proofread"] = p.approvable_by(user)
        if user.is_superuser or user.pk == p.owner_id:  # who checks it: for its owner and a superuser
            d["editors"] = ([{"email": e[1], "name": e[2]} for e in p._editors] if hasattr(p, "_editors") else
                            [{"email": x.email, "name": getattr(getattr(x, "profile", None), "name", "")} for x in p.editors.all()])
    d["proof"] = proof_json(p, full)
    last_v = p.last_n if hasattr(p, "last_n") else (p.versions.order_by("-n").values_list("n", flat=True).first() if p.pk else None)
    d["version"] = last_v  # the latest version: send it back as "base" when saving, so a newer save is not overwritten
    if full:
        d.update(rt=p.rt, align=align_for(p, p.align, user), editable=p.editable_by(user),
                 span=span_json(p, None, key=p.status != Piece.PUBLIC, systems=True))  # its own systems: for reading and proofreading
    return d


def with_editors(pieces):
    """Each piece's editors as p._editors [(user id, email, name)] and its latest version as p.last_n, for a list: a
    query for all, not one a piece (nor the thousands of objects a prefetch makes)."""
    from django.db.models import Max
    pieces = list(pieces)
    eds, last = {}, {}
    ids = [p.pk for p in pieces]
    for i in range(0, len(ids), 900):  # (SQLite's limit on a query's values)
        rows = (Piece.editors.through.objects.filter(piece_id__in=ids[i:i + 900]).order_by("id")
                .values_list("piece_id", "user_id", "user__email", "user__profile__name"))
        for pid, uid, email, name in rows:
            eds.setdefault(pid, []).append((uid, email, name or ""))
        last.update(PieceVersion.objects.filter(piece_id__in=ids[i:i + 900]).values("piece_id").annotate(m=Max("n")).values_list("piece_id", "m"))
    for p in pieces:
        p._editors, p.last_n = eds.get(p.pk, []), last.get(p.pk)
    return pieces


def proof_json(p, full=True):
    """Proofreading, for anyone who sees the piece: transcriber, proofread (by whom, when), the note and the changes;
    the transcription itself with the full piece."""
    by = p.proofread_by
    d = {"transcriber": p.transcriber, "proofread": p.proofread,
         "by": ((getattr(getattr(by, "profile", None), "name", "") or "") if by else "") or (by.email.split("@")[0] if by else ""),
         "at": p.proofread_at.isoformat() if p.proofread_at else None, "note": p.proof_note, "changes": p.proof_changes}
    if full:
        d["transcription"] = p.transcription
    return d


def apply_proof(p, data, user):
    """Transcriber, transcription and the note: whoever may edit the piece. Proofread: a superuser or an editor assigned to
    the piece (not an agent), who becomes its proofreader (now); once proofread, only a superuser changes it; the model's reading in align.proof follows, so the proofreading tools see it."""
    pd = data.get("proof")
    if not isinstance(pd, dict):
        return
    if "transcriber" in pd:
        p.transcriber = str(pd["transcriber"] or "").strip()[:300]
    if "transcription" in pd:
        t = str(pd["transcription"] or "")
        if len(t) > MAX_RT:
            raise Problem("The transcription is too long.")
        p.transcription = t
    if "note" in pd:
        n = str(pd["note"] or "").strip()
        if len(n) > 200000:  # the readers' notes of a long gusheh run to tens of thousands (Maroufi's Shahr-ashub, 17 pages: 64k)
            raise Problem("The proofreading note is too long (over 200 thousand characters).")
        p.proof_note = n
    if "changes" in pd:
        c = pd["changes"]
        if c is not None and (not isinstance(c, dict) or len(json.dumps(c)) > 20000):
            raise Problem("The changes must be a small JSON object.")
        p.proof_changes = c
    if "proofread" in pd and bool(pd["proofread"]) != p.proofread:
        if not p.approvable_by(user):
            raise Problem("Only a superuser or the piece's editors mark it proofread.", 403)
        p.proofread = bool(pd["proofread"])
        p.proofread_by, p.proofread_at = (user, timezone.now()) if p.proofread else (None, None)
        p._proof_event = "proofread" if p.proofread else "proofread taken back"
        pr = (p.align or {}).get("proof") if isinstance(p.align, dict) else None
        if p.proofread and pr:
            p.transcriber = p.transcriber or (pr.get("reader") or "")[:300]
            p.transcription = p.transcription or pr.get("reading") or ""
        if pr is not None:
            pr = dict(pr, status="approved" if p.proofread else "todo")
            if p.proofread:
                pr.update(by=(getattr(getattr(user, "profile", None), "name", "") or user.email), at=p.proofread_at.isoformat())
            p.align = dict(p.align, proof=pr)


def sees_unapproved(p, user):
    """Who sees a piece's page images before it is approved: its owner, its editors, an editor (a submitted piece),
    a superuser. Anyone else (a link, the public) sees them once it is approved."""
    if not (user and user.is_authenticated):
        return False
    return (user.is_superuser or user.pk == p.owner_id or p.edited_by(user)
            or (p.status == Piece.PENDING and is_editor(user)))


def align_for(p, align, user):
    """The alignment as this person gets it: the server's page images with a key when they may see them before the
    piece is approved."""
    from .images import keyed
    if p.status != Piece.PUBLIC and sees_unapproved(p, user):
        return keyed(align)
    return align


def set_editors(p, data, user):
    """A superuser assigns a piece's editors (people whose role is editor), by e-mail address."""
    if "editors" not in data:
        return
    if not user.is_superuser:
        raise Problem("Only a superuser assigns editors.", 403)
    emails = [str(e).strip().lower() for e in (data["editors"] or []) if str(e).strip()]
    people = list(User.objects.filter(email__in=emails, profile__role=Profile.EDITOR))
    missing = sorted(set(emails) - {x.email.lower() for x in people})
    if missing:
        raise Problem("Not editors here: " + ", ".join(missing) + " (give them the editor role first).")
    p.editors.set(people)


def notify(subject, body, to):
    to = [x for x in to if x]
    if to:
        send_mail(subject, body, None, to, fail_silently=True)


def superuser_emails():
    return list(User.objects.filter(is_superuser=True, is_active=True).exclude(email="").values_list("email", flat=True))


# ---------------------------------------------------------------- signing in: e-mail and password, or Google. E-mail is
# sent twice at most: the link that opens a new account (its address checked), and a link to set a new password, on
# asking. Signing in sends none.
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
    if not settings.PASSWORD_SIGNUP:
        raise Problem("New accounts are made with Google: use Continue with Google.", 403)
    email = (request.data.get("email") or "").strip().lower()
    name = (request.data.get("name") or "").strip()[:80]
    password = request.data.get("password") or ""
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise Problem("That is not an e-mail address.")
    slow_down(request, email)
    old = User.objects.filter(email__iexact=email).first()
    if old and is_pending(old):  # signed up before, not activated: the link again
        send_link(request, old, "activate", "Activate your Radif account", "activate your Radif account", "If you did not sign up, you can ignore this e-mail.")
        return {"sent": True, "email": email}
    if old:
        raise Problem("There is an account with this e-mail already: log in instead.", 409)
    check_password(password, User(username=email[:150], email=email))
    with transaction.atomic():
        user = User.objects.create_user(username=email[:150], email=email, password=password, is_active=False)
        Profile.objects.update_or_create(user=user, defaults={"name": name, "pending": True})
        send_link(request, user, "activate", "Activate your Radif account", "activate your Radif account", "If you did not sign up, you can ignore this e-mail.")
    return {"sent": True, "email": email}


def is_pending(user):
    prof = getattr(user, "profile", None)
    return bool(prof and prof.pending and not user.is_active)


def site_url(request):
    """The site's address the request came to (radif.music or radif.simssa.ca), so that an e-mailed link opens where the
    person signed up; else EDITOR_URL."""
    host = request.get_host().split(":")[0]
    return f"https://{host}/" if host in settings.SITE_HOSTS else settings.EDITOR_URL


def send_link(request, user, kind, subject, what, ignore):
    """E-mails a link that works once (the token changes when the account is activated or its password set)."""
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    link = site_url(request).rstrip("/") + f"/editor/#{kind}={uid}.{default_token_generator.make_token(user)}"
    hours = settings.PASSWORD_RESET_TIMEOUT // 3600
    body = f"Open this link to {what}:\n\n{link}\n\nIt works once, within {hours} hours. {ignore}\n"
    try:
        send_mail(subject, body, None, [user.email], fail_silently=False)
    except Exception:
        raise Problem("The e-mail could not be sent: try again in a few minutes.", 503)


def link_user(request):
    """The account an e-mailed link is for, if the link is still good."""
    uid, _, token = str(request.data.get("link") or "").partition(".")
    try:
        user = User.objects.select_related("profile").get(pk=int(force_str(urlsafe_base64_decode(uid))))
    except (ValueError, TypeError, OverflowError, User.DoesNotExist, Profile.DoesNotExist):
        user = None
    if not user or not default_token_generator.check_token(user, token):
        raise Problem("This link has expired or was used already.", 401)
    return user


def open_account(user):
    """Signs the person in, opening an account not activated yet (its address is checked now)."""
    if is_pending(user):
        user.is_active = True
        user.profile.pending = False
        user.profile.save(update_fields=["pending"])
    elif not user.is_active:
        raise Problem("This account is closed.", 403)
    user.last_login = timezone.now()
    user.save(update_fields=["last_login", "is_active"])
    return {"token": ApiToken.issue(user), "user": user_json(user)}


@api("POST")
def auth_activate(request):
    return open_account(link_user(request))


@api("POST")
def auth_forgot(request):
    """A link to set a new password, e-mailed to the address. The answer is the same whether or not the address has
    an account, so it tells no one who is here."""
    email = (request.data.get("email") or "").strip().lower()
    if not EMAIL_RE.match(email) or len(email) > 254:
        raise Problem("That is not an e-mail address.")
    slow_down(request, email)
    user = User.objects.select_related("profile").filter(email__iexact=email).first()
    if user and (user.is_active or is_pending(user)):
        send_link(request, user, "reset", "A new password for Radif", "set a new password for your Radif account",
                  "If you did not ask for it, you can ignore this e-mail: your password stays as it is.")
    return {"sent": True, "email": email}


@api("POST")
def auth_reset(request):
    user = link_user(request)
    password = request.data.get("password") or ""
    check_password(password, user)
    if not user.is_active and not is_pending(user):
        raise Problem("This account is closed.", 403)
    user.set_password(password)
    user.save()
    ApiToken.objects.filter(user=user).delete()  # signed out everywhere else
    return open_account(user)


@api("POST")
def auth_login(request):
    email = (request.data.get("email") or "").strip().lower()
    password = request.data.get("password") or ""
    slow_down(request, email)
    user = User.objects.filter(email__iexact=email).first()
    if not user or not user.has_usable_password() or not user.check_password(password):
        raise Problem("Wrong e-mail or password.", 401)
    if is_pending(user):
        raise Problem("Activate your account first: open the link e-mailed to you (Sign up again sends it again).", 403)
    if not user.is_active:
        raise Problem("Wrong e-mail or password.", 401)
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return {"token": ApiToken.issue(user), "user": user_json(user)}


@api("GET")
def auth_config(request):
    """What the sign-in dialog offers: Google (its client id) and whether new accounts may use a password."""
    return {"google_client_id": settings.GOOGLE_CLIENT_ID, "password_signup": settings.PASSWORD_SIGNUP}


@api("POST")
def auth_google(request):
    """Sign in with Google (an ID token from Google Identity Services): the account with this Google id, else the
    one with this verified address (now linked to Google), else a new one."""
    from .google_auth import GoogleError, google_identity
    ip = request.META.get("HTTP_X_REAL_IP") or request.META.get("REMOTE_ADDR", "")
    slow_down(request, "google:" + ip)
    try:
        g = google_identity(request.data.get("credential") or "")
    except GoogleError as e:
        raise Problem(str(e), 401)
    prof = Profile.objects.select_related("user").filter(google_sub=g["sub"]).first()
    user = prof.user if prof else User.objects.filter(email__iexact=g["email"]).first()
    if user and is_pending(user):  # signed up with a password, not activated: Google has checked the address
        user.is_active = True
        user.save(update_fields=["is_active"])
        Profile.objects.filter(user=user).update(pending=False)
    if user and not user.is_active:
        raise Problem("This account is closed.", 403)
    if not user:
        user = User.objects.create_user(username=g["email"][:150], email=g["email"])
        user.set_unusable_password()
        user.save()
    prof, _ = Profile.objects.get_or_create(user=user)
    changed = []
    if prof.google_sub != g["sub"]:
        prof.google_sub = g["sub"]
        changed.append("google_sub")
    if not prof.name and g["name"]:
        prof.name = g["name"]
        changed.append("name")
    if changed:
        prof.save(update_fields=changed)
    user.last_login = timezone.now()
    user.save(update_fields=["last_login"])
    return {"token": ApiToken.issue(user), "user": user_json(user)}


@api("POST")
def auth_google_link(request):
    """Connects a Google account to the account signed in now (its address may differ): from then on the person can
    sign in with Google too."""
    from .google_auth import GoogleError, google_identity
    user = need_user(request)
    try:
        g = google_identity(request.data.get("credential") or "")
    except GoogleError as e:
        raise Problem(str(e), 401)
    other = Profile.objects.filter(google_sub=g["sub"]).exclude(user=user).first()
    if other:
        raise Problem("This Google account is connected to another account already.", 409)
    prof, _ = Profile.objects.get_or_create(user=user)
    prof.google_sub = g["sub"]
    prof.save(update_fields=["google_sub"])
    return {"user": user_json(user), "google_email": g["email"]}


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
def api_base(request=None):
    """The server's own address, for the files it keeps (page images)."""
    if settings.API_URL:
        return settings.API_URL
    return request.build_absolute_uri("/").rstrip("/") if request else ""


def apply_fields(p, data, user, creating, base=""):
    """The rules a browser cannot get round."""
    su = user.is_superuser
    if not creating and not su and p.owner_id != user.pk:  # an editor: the music and its alignment (approval: review)
        for k in ("title", "folder", "status", "example"):
            if k in data and str(data[k] or "") != str(getattr(p, k) or ""):
                raise Problem("An editor changes the music and its alignment, and approves it; its owner the rest.", 403)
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
        if a is not None:
            from .images import take_out, unkeyed
            a = unkeyed(a)  # the keys the server handed out are not saved
            if base:
                take_out(a, base)  # page images sent inside it become files
        if a is not None and len(json.dumps(a)) > MAX_ALIGN:
            raise Problem("The alignment is too big.")
        p.align = a
    if "example" in data:
        ex = data["example"] or None
        if ex != p.example and not su:
            raise Problem("Only a superuser edits the site's examples.", 403)
        p.example = ex
    apply_proof(p, data, user)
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
            ed = u.editing.select_related("owner__profile").order_by("-updated_at") if (is_editor(u) or is_agent(u)) else Piece.objects.none()
            if request.GET.get("todo"):  # not proofread yet
                qs, ed = qs.filter(proofread=False), ed.filter(proofread=False)
            qs, ed = qs.select_related("owner__profile", "proofread_by__profile"), ed.select_related("proofread_by__profile")
            withproof = bool(request.GET.get("proof"))  # the Proofread page: each piece's align.proof (its reading left out) in this one answer
            heavy = ("rt", "notes", "transcription", "align")  # a list sends none of them
            qs, ed = qs.defer(*heavy), ed.defer(*heavy)
            if withproof:  # align.proof without its reading, taken out by the database (not each alignment read whole)
                from django.db.models.expressions import RawSQL
                pj = RawSQL("CASE json_type(pieces_piece.align, '$.proof') WHEN 'object' THEN json_remove(json_extract(pieces_piece.align, '$.proof'), '$.reading') END", ())
                qs, ed = qs.annotate(proof_j=pj), ed.annotate(proof_j=pj)

            clip = lambda t: t if not isinstance(t, str) or len(t) <= 240 else t[:240].rstrip() + "…"

            def item(p):
                d = piece_json(p, u, full=False)
                # a list shows each note's first line only: notes in full made the answer megabytes (the piece itself has it all)
                if isinstance(d.get("proof"), dict) and d["proof"].get("note"):
                    d["proof"]["note"] = clip(d["proof"]["note"])
                if withproof:
                    pr = json.loads(p.proof_j) if p.proof_j else None
                    if isinstance(pr, dict) and pr:
                        d["align"] = {"proof": {k: (clip(v) if k == "note" else v) for k, v in pr.items()}}
                return d
            qs, ed = with_editors(qs), with_editors(ed)  # the piece list's editors in one query
            return {"pieces": [item(p) for p in qs], "editing": [item(p) for p in ed], "user": user_json(u)}
        qs = Piece.objects.filter(status=Piece.PUBLIC, example__isnull=True).select_related("owner__profile")
        return {"pieces": [piece_json(p, request.api_user, full=False) for p in qs]}
    u = need_user(request)
    with transaction.atomic():
        if not u.is_superuser and Piece.objects.select_for_update().filter(owner=u).count() >= MAX_PIECES:
            raise Problem(f"You can keep {MAX_PIECES} pieces. Delete one to save another.", 403)
        p = Piece(owner=u)
        apply_fields(p, request.data, u, creating=True, base=api_base(request))
        if p.example and Piece.objects.filter(example=p.example).exists():
            raise Problem("This example is saved already: open it and save over it.", 409)
        p.save(by=u)
        set_editors(p, request.data, u)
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
        raise Problem("Only its owner, its editors or a superuser can change this piece.", 403)
    if request.method == "DELETE":
        p.delete()
        return {"deleted": pid}
    was = p.status
    base = request.data.get("base")
    if base is not None and ("rt" in request.data or "align" in request.data):
        latest, start = p.versions.order_by("-n").first(), p.versions.filter(n=int(base) if str(base).isdigit() else -1).first()
        if latest and start and latest.content_hash != start.content_hash:  # the text changed since that version (a proofread mark alone does not count)
            who = version_json(latest)["saved_by"]
            raise Problem(f"Saved since you opened it: version {latest.n} by {who}. Compare with it, then save again.", 409)
    apply_fields(p, request.data, u, creating=False, base=api_base(request))
    if p.example and Piece.objects.filter(example=p.example).exclude(id=p.id).exists():
        raise Problem("Another piece replaces this example already.", 409)
    p.save(by=u, note=str(request.data.get("note") or "")[:200])
    set_editors(p, request.data, u)
    if p.status == Piece.PENDING and was != Piece.PENDING:
        notify(f"Waiting for approval: {p.title or p.id}", f"{owner_name(p) or p.owner.email} asks to add “{p.title}” to the menu.\n\n"
               f"{settings.EDITOR_URL.split('#')[0]}p/{p.id}", superuser_emails())
    return piece_json(p, u)


@api("POST")
def review(request, pid):
    u = need_user(request)
    p = Piece.objects.select_related("owner").filter(id=pid).first()
    if not p or not p.readable_by(u):
        raise Problem("No such piece.", 404)
    if not p.approvable_by(u):
        raise Problem("Only its editors or a superuser approve this piece.", 403)
    decision, note = request.data.get("decision"), str(request.data.get("note") or "")
    if decision == "approve":
        p.approve(u)
        msg = f"“{p.title}” is in the Radif Editor menu now."
    elif decision == "return":
        p.send_back(u, note)
        msg = f"“{p.title}” was not added to the menu yet." + (f"\n\nThe note: {note}" if note else "") + "\n\nIt is still shared by its link."
    else:
        raise Problem("decision: approve or return.")
    p.save(by=u)
    if p.owner_id != u.pk:
        notify("Radif Editor: your piece", msg + f"\n\n{settings.EDITOR_URL.split('#')[0]}p/{p.id}", [p.owner.email])
    return piece_json(p, u)


@api("GET")
def review_list(request):
    u = need_user(request)  # every submitted piece: for an editor (who approves the ones assigned) and a superuser
    if not is_editor(u):
        raise Problem("Only editors and superusers see the submitted pieces.", 403)
    qs = Piece.objects.filter(status=Piece.PENDING).select_related("owner__profile").order_by("updated_at")
    return {"pieces": [dict(piece_json(p, u, full=False), owner_email=p.owner.email) for p in qs]}


@api("GET")
def examples(request):
    """The site examples a superuser has edited here: the editor shows these instead of its own copies."""
    qs = Piece.objects.filter(example__isnull=False, status=Piece.PUBLIC)
    return {"examples": {p.example: {"id": p.id, "rt": p.rt, "align": p.align, "updated_at": p.updated_at.isoformat()} for p in qs}}


# ---------------------------------------------------------------- versions
def who_name(u):
    return ((getattr(u, "profile", None) and u.profile.name) or u.email) if u else ""


def version_json(v, full=False):
    who = v.saved_by
    d = {"n": v.n, "saved_at": v.saved_at.isoformat(), "note": v.note, "status": v.status, "title": v.title,
         "saved_by": ((getattr(who, "profile", None) and who.profile.name) or who.email) if who else "",
         "size": len(v.rt or ""), "added": v.added, "removed": v.removed, "recordings": len((v.align or {}).get("recordings") or []) if isinstance(v.align, dict) else 0,
         "span": v.span, "crop": v.crop, "crop_by": who_name(v.crop_by), "crop_at": v.crop_at.isoformat() if v.crop_at else None}
    if full:
        d.update(rt=v.rt, align=v.align, folder=v.folder)
    return d


def own_piece(request, pid, restoring=False):
    """A piece's history (every version is kept): superusers, and the editors and agents it is assigned to; going back
    to a version is a save, so it needs the right to change the piece (a proofread one: superusers only)."""
    u = need_user(request)
    p = Piece.objects.filter(id=pid).first()
    if not p:
        raise Problem("No such piece.", 404)
    if not (u.is_superuser or p.edited_by(u)):
        raise Problem("Only a superuser or the piece's proofreaders see its versions.", 403)
    if restoring and not p.editable_by(u):
        raise Problem("A proofread piece: only a superuser changes it.", 403)
    return u, p


@api("GET")
def versions(request, pid):
    u, p = own_piece(request, pid)
    qs = p.versions.select_related("saved_by__profile").order_by("-n")
    h, span = p.content_hash(), p.span_value()
    return {"piece": p.id, "current": h, "versions": [dict(version_json(v), current=v.content_hash == h and (v.span is None or v.span == span)) for v in qs]}


@api("GET")
def version(request, pid, n):
    u, p = own_piece(request, pid)
    v = p.versions.filter(n=n).first()
    if not v:
        raise Problem("No such version.", 404)
    from .images import keyed
    return dict(version_json(v, full=True), align=keyed(v.align))


@api("POST")
def restore(request, pid, n):
    u, p = own_piece(request, pid, restoring=True)
    v = p.versions.filter(n=n).first()
    if not v:
        raise Problem("No such version.", 404)
    apply_fields(p, {"title": v.title, "folder": v.folder, "rt": v.rt, "align": v.align}, u, creating=False, base=api_base(request))
    if v.span is not None:  # its crop too
        p.set_span(v.span)
    p.save(by=u, note=f"restored version {v.n}")
    return piece_json(p, u)


# ---------------------------------------------------------------- the corpus: for comparing and searching
def corpus_json(p, with_text=True, user=None, bp=None, lists=True):
    from .images import keyed_url
    a = {}
    if with_text:  # the light list leaves the alignment unread (megabytes over the corpus)
        a = p.align if isinstance(p.align, dict) else {}
        if a:
            a = align_for(p, a, user)
    key = p.status != Piece.PUBLIC and sees_unapproved(p, user)
    d = {"id": p.id, "example": p.example, "title": p.title, "folder": p.folder, "owner_name": owner_name(p),
         "book": p.book.name if p.book else "", "book_key": p.book.key if p.book else "", "year": p.book.year if p.book else None,
         "school": p.book.school if p.book else "", "instrument": p.book.instrument if p.book else "",
         "mode": p.gusheh.mode.name if p.gusheh else "", "kind": p.gusheh.mode.kind if p.gusheh else "",
         "gusheh": p.gusheh.name if p.gusheh else "", "number": p.number, "page": p.page,
         "updated_at": p.updated_at.isoformat(), "proof": proof_json(p, full=False)}
    if lists:  # its page images and recordings (lists=False: the light list, which shows neither)
        d["pages"] = [keyed_url(x.src) if key else x.src for x in p.pages.all() if x.src]
        d["recordings"] = [{"url": r.url, "performer": r.performer, "instrument": r.instrument, "marks": r.marks} for r in p.recordings.all()]
    if with_text:
        d["span"] = span_json(p, bp, key)
        d["rt"] = p.rt
        # the alignment without page images added from a computer (they can be megabytes)
        if a:
            pg = dict(a.get("page") or {})
            for k in ("image",):
                if isinstance(pg.get(k), str) and pg[k].startswith(("data:", "blob:")):
                    pg.pop(k)
            if pg.get("images"):
                pg["images"] = [x for x in pg["images"] if isinstance(x, str) and not x.startswith(("data:", "blob:"))]
            d["align"] = dict(a, page=pg) if a.get("page") else a
        else:
            d["align"] = None
    return d


def has_span(p):
    return bool(p.span_first_page and p.span_first_sys and p.span_last_page and p.span_last_sys)


def span_of(p):
    return p.span_value()


def book_pages(book_ids):
    """{(book id, n): BookPage} of these books."""
    return {(x.book_id, x.n): x for x in BookPage.objects.filter(book_id__in=set(book_ids))} if book_ids else {}


def page_url(x, key):
    from .images import key_for
    url = f"{api_base()}/api/images/{x.image}"
    return url + "?k=" + key_for(x.image) if key else url


def span_json(p, bp, key=False, systems=False):
    """Where the piece stands in its book's scanned pages, with the part of each page it takes (band: [top, bottom]
    in the image's pixels): from its first system down on its first page, to its last system on its last. None when
    it has no span or the book's pages are not on the server."""
    if not has_span(p) or not p.book_id:
        return None
    bp = book_pages([p.book_id]) if bp is None else bp
    out = []
    for n in range(p.span_first_page, p.span_last_page + 1):
        x = bp.get((p.book_id, n))
        if not x:
            continue
        band = x.band(p.span_first_sys if n == p.span_first_page else None, p.span_last_sys if n == p.span_last_page else None,
                      head=(n == p.span_first_page), tail=(n == p.span_last_page))
        hide = []  # [x0, y0, x1, y1]: a shared system's part before the piece's start, after its end (another piece's)
        if n == p.span_first_page and p.span_first_x:
            t, b = x.band(p.span_first_sys, p.span_first_sys)
            hide.append([0, t, min(p.span_first_x, x.width), b])
        if n == p.span_last_page and p.span_last_x is not None and p.span_last_x < x.width:
            t, b = x.band(p.span_last_sys, p.span_last_sys)
            hide.append([p.span_last_x, t, x.width, b])
        d = {"n": n, "label": x.label, "image": page_url(x, key), "w": x.width, "h": x.height, "band": band, "hide": hide}
        if systems:  # the piece's systems on this page: [system on the page, top, bottom] (the staff's top and bottom lines)
            st = [s for s in (x.staves or []) if isinstance(s, (list, tuple)) and len(s) >= 2]
            k0 = p.span_first_sys if n == p.span_first_page else 1
            k1 = p.span_last_sys if n == p.span_last_page else max(1, len(st))
            d["systems"] = [[k, st[k - 1][0], st[k - 1][1]] if k <= len(st) else [k, 0, x.height] for k in range(k0, k1 + 1)]
        out.append(d)
    return dict(span_of(p), pages=out) if out else None


def public_pieces():
    return (Piece.objects.filter(status=Piece.PUBLIC)
            .select_related("owner__profile", "book", "gusheh__mode", "proofread_by__profile").prefetch_related("pages", "recordings"))


def visible_pieces(user, defer=(), ids=None, head=False, lists=True):
    """What search and compare go through for this person: the public pieces, their own pieces, and for an editor
    every submitted piece and the pieces assigned to them (a superuser: every piece). Each says why it is there
    (access: public, mine, editing, submitted, admin). head: the music left unread but its start (rt_head), where
    the header is. lists=False: without each piece's page images and recordings."""
    from django.db.models.functions import Substr
    pre = ("pages", "recordings") if lists else ()
    rel = ("owner__profile", "book", "gusheh__mode", "proofread_by__profile")  # the proofreader's name: not a query a piece
    if head:
        defer = (*defer, "rt")
    def headed(qs):
        return qs.annotate(rt_head=Substr("rt", 1, RT_HEAD)) if head else qs
    if not (user and user.is_authenticated):
        qs = public_pieces() if lists else public_pieces().prefetch_related(None)
        return [(p, "public") for p in headed(qs if ids is None else qs.filter(id__in=ids)).defer(*defer)]
    if user.is_superuser:
        qs = Piece.objects.all().select_related(*rel).prefetch_related(*pre).defer(*defer)
        if ids is not None:  # the pieces asked for only, not every one read and the rest dropped
            qs = qs.filter(id__in=ids)
    else:
        q = Q(status=Piece.PUBLIC) | Q(owner=user)
        if is_editor(user):
            q |= Q(status=Piece.PENDING) | Q(editors=user)
        qs = Piece.objects.filter(q).distinct().select_related(*rel).prefetch_related(*pre, "editors").defer(*defer)
        if ids is not None:
            qs = qs.filter(id__in=ids)
    qs = headed(qs)
    ed = set(user.editing.values_list("id", flat=True)) if is_editor(user) else set()  # (the access each piece is shown with)
    out = []
    for p in qs:
        access = ("public" if p.status == Piece.PUBLIC else "mine" if p.owner_id == user.pk
                  else "editing" if p.id in ed else "submitted" if p.status == Piece.PENDING else "admin")
        out.append((p, access))
    return out


def tags_of(p):
    return [t for t, on in (("public", p.status == Piece.PUBLIC), ("proofread", p.proofread)) if on]


RT_HEAD = 4000  # the header of a piece's music is in its first lines
FA_HEADING = re.compile(r"^heading:\s*(.*[\u0600-\u06ff].*)$", re.M)


def heading_fa(rt):
    """The piece's heading in Persian script, as the book prints it (its number in front left out)."""
    m = FA_HEADING.search(rt or "")
    return re.sub(r"^[\s\d\u06f0-\u06f9\u0660-\u0669.\-\u2013\u2014)]+", "", m.group(1)).strip() if m else ""


def closed_json(p):
    """A piece this person may not open: its name, place in the book, tags, and its notes without the text (no
    RadifText, alignment, page images or recordings): enough for search to say where a melody is, and for compare."""
    return {"id": p.id, "access": "closed", "tags": tags_of(p), "book": p.book.name if p.book else "",
            "book_key": p.book.key if p.book else "", "year": p.book.year if p.book else None,
            "school": p.book.school if p.book else "", "instrument": p.book.instrument if p.book else "",
            "mode": p.gusheh.mode.name if p.gusheh else "", "kind": p.gusheh.mode.kind if p.gusheh else "",
            "gusheh": p.gusheh.name if p.gusheh else "", "number": p.number, "page": p.page, "notes": p.notes or []}


@api("GET")
def corpus(request):
    """Every piece of the books: the ones this person may open in full (public, their own, assigned to them, ...),
    the others closed (closed_json). Only pieces from a book (book and gusheh in the header) of a superuser's: the
    corpus, not people's own drafts. ?light=1: the list alone (names, places, tags and each piece's Persian heading,
    no text, alignment or notes), for the pages that only list the pieces (Books): a few kilobytes, not megabytes."""
    light = request.GET.get("light") == "1"
    ids = {x for x in (request.GET.get("ids") or "").split(",") if x} or None
    # the same answer as last time (nothing saved since, for this person): "not modified", a few bytes
    tag = corpus_version(request.api_user, light, ids)
    if request.headers.get("If-None-Match", "").replace("W/", "") == tag:
        r = HttpResponseNotModified(); r["ETag"] = tag; r["Cache-Control"] = "private, no-cache"
        patch_vary_headers(r, ("Authorization",))
        return r
    out, seen = [], set()
    vis = visible_pieces(request.api_user, defer=("notes", "transcription", "align") if light else (), ids=ids, head=light, lists=not light)
    bp = {} if light else book_pages({p.book_id for p, _ in vis if has_span(p)})
    for p, access in vis:
        d = corpus_json(p, with_text=not light, user=request.api_user, bp=bp, lists=not light)
        d.update(status=p.status, access=access, tags=tags_of(p))
        if light:
            d["heading_fa"] = heading_fa(p.rt_head)
            pf = d.get("proof")  # a reader's long note (kilobytes each): its start; the Credits box asks for the rest
            if pf and len(pf.get("note") or "") > 200:
                pf["note"], pf["note_more"] = pf["note"][:200].rstrip() + "…", True
        out.append(d)
        seen.add(p.id)
    rest = (Piece.objects.filter(owner__is_superuser=True, book__isnull=False, gusheh__isnull=False).exclude(id__in=seen)
            .select_related("book", "gusheh__mode").defer("rt", "align", "transcription", *(("notes",) if light else ())))
    if ids is not None:
        rest = rest.filter(id__in=ids)
    for p in rest:
        out.append(closed_json_light(p) if light else closed_json(p))
    r = JsonResponse({"pieces": out})
    r["ETag"] = tag; r["Cache-Control"] = "private, no-cache"  # the browser keeps it and asks again with If-None-Match
    patch_vary_headers(r, ("Authorization",))
    return r


def corpus_version(user, light, ids):
    """A tag for what /api/corpus would answer this person: it changes when any piece is saved or added, or the
    person's rights or assignments change."""
    import hashlib
    from django.db.models import Count, Max
    agg = Piece.objects.aggregate(n=Count("id"), t=Max("updated_at"))
    who = "anyone"
    if user and user.is_authenticated:
        ed = ",".join(sorted(user.editing.values_list("id", flat=True))) if is_editor(user) else ""
        who = f"{user.pk}:{int(user.is_superuser)}:{int(is_editor(user))}:{ed}"
    from .images import _day  # the page images' keys change each day
    raw = f"corpus-v4|{_day()}|{int(light)}|{','.join(sorted(ids or ()))}|{who}|{agg['n']}|{agg['t']}|{Book.objects.count()}|{BookPage.objects.count()}"
    return '"' + hashlib.sha1(raw.encode()).hexdigest()[:24] + '"'


def closed_json_light(p):
    return {"id": p.id, "access": "closed", "tags": tags_of(p), "book": p.book.name if p.book else "",
            "book_key": p.book.key if p.book else "", "year": p.book.year if p.book else None,
            "school": p.book.school if p.book else "", "instrument": p.book.instrument if p.book else "",
            "mode": p.gusheh.mode.name if p.gusheh else "", "kind": p.gusheh.mode.kind if p.gusheh else "",
            "gusheh": p.gusheh.name if p.gusheh else "", "number": p.number, "page": p.page}


def gusheh_order(pieces):
    """A consensus order of each dastgah's gushehs across the books: in every book its gushehs are put in the order the
    book gives them (where each first appears), each at its relative place from 0 (first) to 1 (last); a gusheh's
    place is the mean over the books that have it. {dastgah: [{gusheh, place, books}]}, earliest first."""
    rows = ((p.gusheh.mode.name, p.book.name, p.gusheh.name, p.place) for p in pieces
            if p.gusheh_id and p.book_id and p.place is not None)
    return gusheh_order_rows(rows)


def gusheh_order_rows(rows):
    """gusheh_order from (dastgah, book, gusheh, place) rows."""
    by = {}  # dastgah -> book -> gusheh -> first place in the book
    for mode, book, gusheh, place in rows:
        g = by.setdefault(mode, {}).setdefault(book, {})
        g[gusheh] = min(g.get(gusheh, place), place)
    out = {}
    for mode, books in by.items():
        acc = {}
        for gs in books.values():
            ranked = sorted(gs, key=gs.get)
            for i, name in enumerate(ranked):
                acc.setdefault(name, []).append(i / (len(ranked) - 1) if len(ranked) > 1 else 0.0)
        out[mode] = sorted(({"gusheh": g, "place": round(sum(v) / len(v), 3), "books": len(v)} for g, v in acc.items()),
                           key=lambda x: (x["place"], -x["books"], x["gusheh"]))
    return out


@api("GET")
def order(request):
    """The consensus order of the gushehs, from the pieces this person may see."""
    u = request.api_user
    # the four values it needs, read as rows (not every piece as an object: a second for a superuser)
    if not (u and u.is_authenticated):
        qs = Piece.objects.filter(status=Piece.PUBLIC)
    elif u.is_superuser:
        qs = Piece.objects.all()
    else:
        q = Q(status=Piece.PUBLIC) | Q(owner=u)
        if is_editor(u):
            q |= Q(status=Piece.PENDING) | Q(editors=u)
        qs = Piece.objects.filter(q).distinct()
    rows = qs.filter(gusheh__isnull=False, book__isnull=False, place__isnull=False).values_list("pk", "gusheh__mode__name", "book__name", "gusheh__name", "place")
    return {"modes": gusheh_order_rows({r[0]: r[1:] for r in rows}.values())}


@api("GET")
def catalog(request):
    from django.db.models import Count
    out = {"books": [], "modes": []}
    # counted in one query, and the public pieces read once (not a query per book and per gusheh: the Books page waits)
    books = Book.objects.annotate(
        n_public=Count("pieces", filter=Q(pieces__status=Piece.PUBLIC), distinct=True),
        n_corpus=Count("pieces", filter=Q(pieces__status=Piece.PUBLIC) | Q(pieces__owner__is_superuser=True, pieces__gusheh__isnull=False), distinct=True),
        n_proofread=Count("pieces", filter=Q(pieces__proofread=True), distinct=True)).order_by(*(Book._meta.ordering or ["pk"]))
    for b in books:
        out["books"].append({"key": b.key, "name": b.name, "author": b.author, "year": b.year, "instrument": b.instrument,
                             "school": b.school, "pieces": b.n_public,
                             # every piece of the book on the site, open or closed (the Books page lists them)
                             "in_corpus": b.n_corpus,
                             # of those, proofread by a person (the front page lists the books by it)
                             "proofread": b.n_proofread})
    by_g = {}
    for p in public_pieces().filter(gusheh__isnull=False):
        by_g.setdefault(p.gusheh_id, []).append(p)
    for m in Mode.objects.prefetch_related("gushehs"):
        gs = []
        for g in m.gushehs.all():
            ps = [corpus_json(p, with_text=False) for p in by_g.get(g.id, [])]
            if ps:
                gs.append({"name": g.name, "pieces": ps})
        if gs:
            out["modes"].append({"name": m.name, "kind": m.kind, "gushehs": gs})
    return out


# ---------------------------------------------------------------- onsets, found by the server in an audio file
MAX_AUDIO = 80 * 1024 * 1024


@api("POST")
def onsets(request):
    import hashlib
    import time
    from .onsets import AudioError, onsets_of_file
    u = need_runner(request)
    f = request.FILES.get("audio")
    if not f:
        raise Problem("Send the audio file as audio.")
    if f.size > MAX_AUDIO:
        raise Problem("The file is over 80 MB: send a compressed one (mp3, ogg) or a shorter part.")
    key = f"onsets:{u.pk}"
    n = cache.get_or_set(key, 0, 3600)
    if n >= 40 and not u.is_superuser:
        raise Problem("Forty files an hour at most: wait a little.", 429)
    cache.incr(key)
    def num(k, default=None):
        v = request.data.get(k)
        if v in (None, ""):
            return default
        try:
            return float(v)
        except ValueError:
            raise Problem(f"{k} is a number of seconds.")
    start, end, sens = max(0.0, num("start", 0.0)), num("end"), min(3.0, max(0.2, num("sensitivity", 1.0)))
    if end is not None and end <= start:
        raise Problem("end comes after start.")
    h = hashlib.sha256()
    for chunk in f.chunks():
        h.update(chunk)
    f.seek(0)
    digest = h.hexdigest() + (f":{sens}" if sens != 1.0 else "")
    done = OnsetRun.objects.filter(audio_sha=digest, start=start, end=end).first()
    if done:
        return {"onsets": done.onsets, "seconds": done.duration, "took": 0, "cached": True}
    t0 = time.time()
    try:
        found, dur = onsets_of_file(f, start, end, sens)
    except AudioError as e:
        raise Problem(str(e))
    took = round(time.time() - t0, 2)
    OnsetRun.objects.create(audio_sha=digest, start=start, end=end, duration=round(dur, 3), onsets=found,
                            recording_url=str(request.data.get("url") or "")[:500], by=u, seconds=took)
    return {"onsets": found, "seconds": round(dur, 3), "took": took, "cached": False}


def book_for(request, key):
    """The book, and the person, when they may work on its pages: a superuser, or an editor assigned to one of its
    pieces."""
    u = need_user(request)
    b = Book.objects.filter(Q(key=key) | Q(name=key)).first()
    if not b:
        raise Problem("No such book.", 404)
    if not (u.is_superuser or (is_editor(u) and not is_agent(u) and u.editing.filter(book=b).exists())):
        raise Problem("Only the editors of this book's pieces work on its pages.", 403)
    return b, u


def book_piece_json(p, u):
    return {"id": p.id, "title": p.title, "mode": p.gusheh.mode.name if p.gusheh else "", "gusheh": p.gusheh.name if p.gusheh else "",
            "number": p.number, "page": p.page, "place": p.place, "status": p.status, "proofread": p.proofread,
            "span": span_of(p), "editable": p.editable_by(u)}


@api("GET")
def book_scan(request, key):
    """A book's scanned pages, each with its systems, and every piece of the book with where it stands on them."""
    b, u = book_for(request, key)
    pages = [{"n": x.n, "label": x.label, "image": page_url(x, True), "w": x.width, "h": x.height, "staves": x.staves}
             for x in b.scan_pages.all()]
    return dict(book_pieces(b, u), book=b.name, key=b.key, pages=pages)


@api("POST")
def book_span(request, key):
    """Sets where a piece stands in its book's pages: {"piece": id, "first": [page, system], "last": [page, system]}
    (first and last null: none). A system may belong to two pieces."""
    b, u = book_for(request, key)
    p = Piece.objects.filter(id=str(request.data.get("piece") or ""), book=b).select_related("gusheh__mode").first()
    if not p:
        raise Problem("No such piece in this book.", 404)
    if not p.editable_by(u):
        raise Problem("You cannot change this piece.", 403)
    first, last = request.data.get("first"), request.data.get("last")
    if first is None and last is None:
        p.span_first_page = p.span_first_sys = p.span_first_x = p.span_last_page = p.span_last_sys = p.span_last_x = None
    else:
        pages = {x.n: x for x in b.scan_pages.all()}

        (fp, fs, fx), (lp, ls, lx) = book_at_x(first, "first", pages), book_at_x(last, "last", pages)
        if (fp, fs) > (lp, ls) or ((fp, fs) == (lp, ls) and fx is not None and lx is not None and fx >= lx):
            raise Problem("The first system comes after the last.")
        p.span_first_page, p.span_first_sys, p.span_first_x, p.span_last_page, p.span_last_sys, p.span_last_x = fp, fs, fx, lp, ls, lx
    p.save(by=u, update_fields=["span_first_page", "span_first_sys", "span_first_x", "span_last_page", "span_last_sys", "span_last_x", "updated_at"])
    return book_piece_json(p, u)


def book_at_x(v, what, pages):
    """[page, system] or [page, system, x] (x: a cut on that system, in the image's pixels; null: none)."""
    if not (isinstance(v, list) and len(v) in (2, 3) and all(isinstance(x, int) and not isinstance(x, bool) for x in v[:2])
            and (len(v) == 2 or v[2] is None or (isinstance(v[2], int) and not isinstance(v[2], bool)))):
        raise Problem(f"Send {what} as [page, system] or [page, system, x].")
    n, k = v[0], v[1]
    if n not in pages:
        raise Problem(f"The book has no page {n}.")
    if not 1 <= k <= max(1, len(pages[n].staves or [])):
        raise Problem(f"Page {n} has no system {k}.")
    x = v[2] if len(v) == 3 else None
    if x is not None and not 0 < x < pages[n].width:
        raise Problem(f"A cut on page {n} is inside the page: 1 to {pages[n].width - 1}.")
    return n, k, x


@api("POST")
def book_cut(request, key):
    """{"before": id, "after": id, "x": int or null}: the system where one piece ends and the next starts, cut at x (the
    first piece's part on its left, the next's on its right); null: no cut, the whole system in both."""
    b, u = book_for(request, key)
    p, q = editable_in(b, u, request.data.get("before")), editable_in(b, u, request.data.get("after"))
    if not (has_span(p) and has_span(q)) or (p.span_last_page, p.span_last_sys) != (q.span_first_page, q.span_first_sys):
        raise Problem("Cut a system where one piece ends and the next starts.")
    pages = {x.n: x for x in b.scan_pages.all()}
    n, k, x = book_at_x([q.span_first_page, q.span_first_sys, request.data.get("x")], "x", pages)
    if (p.span_first_page, p.span_first_sys) == (n, k) and x is not None and p.span_first_x is not None and p.span_first_x >= x:
        raise Problem("The cut comes before the first piece starts.")
    if (q.span_last_page, q.span_last_sys) == (n, k) and x is not None and q.span_last_x is not None and q.span_last_x <= x:
        raise Problem("The cut comes after the next piece ends.")
    say = f"cut at p. {page_name(pages, n)}, system {k}" if x is not None else f"no cut at p. {page_name(pages, n)}, system {k}"
    with transaction.atomic():
        p.span_last_x, q.span_first_x = x, x
        p.save(by=u, update_fields=["span_last_x", "updated_at"], note=say)
        q.save(by=u, update_fields=["span_first_x", "updated_at"], note=say)
    return book_pieces(b, u)


def crop_change_json(v):
    prev = v.piece.versions.filter(n__lt=v.n).exclude(span=None).order_by("-n").first()
    return {"version": v.pk, "n": v.n, "piece": v.piece_id, "title": v.piece.title, "by": who_name(v.saved_by), "at": v.saved_at.isoformat(),
            "note": v.note, "before": prev.span if prev else None, "after": v.span, "crop": v.crop,
            "reviewed_by": who_name(v.crop_by), "reviewed_at": v.crop_at.isoformat() if v.crop_at else None}


@api("GET")
def book_changes(request, key):
    """The book's crop changes: those waiting for a superuser's approval, then the last ones approved or rejected."""
    b, u = book_for(request, key)
    return changes_of(b, u)


def changes_of(b, u):
    qs = PieceVersion.objects.filter(piece__book=b).exclude(crop="").select_related("piece", "saved_by__profile", "crop_by__profile")
    waiting = [crop_change_json(v) for v in qs.filter(crop=PieceVersion.PENDING).order_by("saved_at", "pk")]
    done = [crop_change_json(v) for v in qs.exclude(crop=PieceVersion.PENDING).order_by("-crop_at", "-pk")[:40]]
    return {"waiting": waiting, "done": done, "may_review": u.is_superuser}


@api("POST")
def book_review(request, key):
    """{"versions": [id, ...], "do": "approve" | "reject"} (a superuser): a crop change kept, or its piece's crop put
    back as it was before it (refused when the crop has changed again since)."""
    b, u = book_for(request, key)
    if not u.is_superuser:
        raise Problem("Only a superuser approves or rejects a crop.", 403)
    do = request.data.get("do")
    if do not in ("approve", "reject"):
        raise Problem('Send "do": "approve" or "reject".')
    ids = request.data.get("versions")
    ids = ids if isinstance(ids, list) else [request.data.get("version")]
    vs = list(PieceVersion.objects.filter(pk__in=[i for i in ids if isinstance(i, int)], piece__book=b, crop=PieceVersion.PENDING).select_related("piece"))
    if not vs:
        raise Problem("No such change waiting.", 404)
    now = timezone.now()
    with transaction.atomic():
        for v in vs:
            if do == "reject":
                p = Piece.objects.get(pk=v.piece_id)
                if p.span_value() != v.span:
                    raise Problem(f"{p.title}: its crop has changed since; decide the later change first.", 409)
                prev = p.versions.filter(n__lt=v.n).exclude(span=None).order_by("-n").first()
                p.set_span(prev.span if prev else None)
                p.save(by=u, note=f"rejected the crop of version {v.n}")
                p.versions.filter(n__gt=v.n, crop=PieceVersion.APPROVED, crop_at__gte=now).update(crop="", crop_by=None, crop_at=None)  # the going back: no change of its own to review
            PieceVersion.objects.filter(pk=v.pk).update(crop=PieceVersion.APPROVED if do == "approve" else PieceVersion.REJECTED, crop_by=u, crop_at=now)
    return dict(changes_of(b, u), **book_pieces(b, u))



# Dividing a book into pieces on its pages: split a piece at a system (the rest a new piece), add a piece over
# systems, join a piece with the next. The music follows the systems: RadifText has one line per printed system.
def rt_parts(rt):
    """(header lines, [each system: the lines before it that are not music (a page turn, a new key, comments), then
    its line], the lines after the last system)."""
    from .index import HEADER_LINE, NOTE_START
    lines, i = (rt or "").splitlines(), 0
    info = lambda l: (lambda b: not b.strip() or (HEADER_LINE.match(b) and not NOTE_START.match(b.strip())))(re.sub(r"%.*", "", l))
    while i < len(lines) and info(lines[i]):
        i += 1
    while i and not HEADER_LINE.match(re.sub(r"%.*", "", lines[i - 1])):  # blank lines and comments before the music: its own
        i -= 1
    systems, lead = [], []
    for l in lines[i:]:
        if info(l):
            lead.append(l)
        else:
            systems.append(lead + [l])
            lead = []
    return lines[:i], systems, lead


def header_set(head, **kv):
    """The header with these keys set (None: taken out; a key given twice in it keeps its first place)."""
    from .index import HEADER_LINE
    out, done = [], set()
    for l in head:
        m = HEADER_LINE.match(re.sub(r"%.*", "", l))
        k = m.group(1).lower() if m else None
        if k in kv:
            if k not in done and kv[k] is not None:
                out.append(f"{k}: {kv[k]}")
            done.add(k)
            continue
        out.append(l)
    j = len(out)
    while j and not out[j - 1].strip():
        j -= 1
    return out[:j] + [f"{k}: {v}" for k, v in kv.items() if k not in done and v is not None] + out[j:]


CARRIED = ("clef", "key", "time")


def carried(head, systems):
    """The clef, key and time in force after these systems."""
    from .index import header, HEADER_LINE
    h = header("\n".join(head))
    out = {k: h[k] for k in CARRIED if h.get(k)}
    for sy in systems:
        for l in sy[:-1]:
            m = HEADER_LINE.match(re.sub(r"%.*", "", l))
            if m and m.group(1).lower() in CARRIED:
                out[m.group(1).lower()] = m.group(2)
    return out


def split_rt(rt, k, **head):
    """The music cut before its system k (from 0): the first k systems, and the rest as a piece of its own with the
    header given (the clef, key and time in force at the cut carried over). None when it has k systems or fewer."""
    from .index import HEADER_LINE
    h, systems, tail = rt_parts(rt)
    if not 0 < k < len(systems):
        return None
    first = h + [l for sy in systems[:k] for l in sy]
    keep = carried(h, systems[:k])
    lead = []
    for l in systems[k][:-1]:  # a page turn or a new key before the cut: the new piece's header
        m = HEADER_LINE.match(re.sub(r"%.*", "", l))
        if m and m.group(1).lower() in CARRIED:
            keep[m.group(1).lower()] = m.group(2)
        elif not (m and m.group(1).lower() == "page"):
            lead.append(l)
    rest = [l for sy in systems[k + 1:] for l in sy] + tail
    while lead and not lead[0].strip():
        lead.pop(0)
    second = header_set(h, **{"heading": None, "order": None, **keep, **head}) + [""] + lead + systems[k][-1:] + rest
    return "\n".join(first) + "\n", "\n".join(second).rstrip("\n") + "\n"


def span_systems(b, first, last, pages=None):
    """The systems from first to last ([page, system] each), page by page (a page with no staves: one system)."""
    pages = pages or {x.n: x for x in b.scan_pages.all()}
    out = []
    for n in range(first[0], last[0] + 1):
        if n not in pages:
            continue
        for k in range(1, max(1, len(pages[n].staves or [])) + 1):
            if tuple(first) <= (n, k) <= tuple(last):
                out.append((n, k))
    return out


def book_at(b, v, what, pages):
    if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in v)):
        raise Problem(f"Send {what} as [page, system].")
    n, k = v
    if n not in pages:
        raise Problem(f"The book has no page {n}.")
    if not 1 <= k <= max(1, len(pages[n].staves or [])):
        raise Problem(f"Page {n} has no system {k}.")
    return n, k


def page_name(pages, n):
    return (pages[n].label or str(n)) if n in pages else str(n)


def order_on(b, at):
    """The piece's order among the pieces that start on its first page (None: the first)."""
    n = Piece.objects.filter(book=b, span_first_page=at[0], span_first_sys__lt=at[1]).count()
    return str(n + 1) if n else None


def book_pieces(b, u):
    ps = Piece.objects.filter(book=b, gusheh__isnull=False).select_related("gusheh__mode").order_by("place", "number")
    return {"pieces": [book_piece_json(p, u) for p in ps]}


def editable_in(b, u, pid):
    p = Piece.objects.filter(id=str(pid or ""), book=b).select_related("gusheh__mode").first()
    if not p:
        raise Problem("No such piece in this book.", 404)
    if not p.editable_by(u):
        raise Problem("You cannot change this piece.", 403)
    return p


def name_fields(data):
    g, num = str(data.get("gusheh") or "").strip()[:120], str(data.get("number") or "").strip()[:20]
    if not g:
        raise Problem("Name the gusheh.")
    return g, num


def waits(p, u):
    """A public piece changed by someone not a superuser waits for approval again."""
    if p.status == Piece.PUBLIC and not u.is_superuser:
        p.status = Piece.PENDING


@api("POST")
def book_split(request, key):
    """{"piece": id, "at": [page, system], "gusheh": name, "number"?}: the piece ends before that system; from it to
    the piece's last system is a new piece, its music the lines of those systems."""
    b, u = book_for(request, key)
    p = editable_in(b, u, request.data.get("piece"))
    g, num = name_fields(request.data)
    pages = {x.n: x for x in b.scan_pages.all()}
    at = book_at(b, request.data.get("at"), "at", pages)
    if not has_span(p):
        raise Problem("The piece is on no pages.")
    first, last = (p.span_first_page, p.span_first_sys), (p.span_last_page, p.span_last_sys)
    sys = span_systems(b, first, last, pages)
    if at not in sys or at == first:
        raise Problem("Split a piece at one of its systems after its first.")
    k, lines = sys.index(at), len(rt_parts(p.rt)[1])
    if lines != len(sys):
        raise Problem(f"Its music has {lines} line{'s' if lines != 1 else ''} for {len(sys)} systems: split it in the editor.")
    head = {"gusheh": g, "number": num or None, "page": page_name(pages, at[0]), "order": order_on(b, at)}
    a, rest = split_rt(p.rt, k, **head)
    tr = split_rt(p.transcription, k, **head) if p.transcription else None
    with transaction.atomic():
        q = Piece(owner_id=p.owner_id, status=p.status, rt=rest, transcriber=p.transcriber, transcription=tr[1] if tr else "",
                  span_first_page=at[0], span_first_sys=at[1], span_last_page=last[0], span_last_sys=last[1], span_last_x=p.span_last_x)
        al = json.loads(json.dumps(p.align)) if isinstance(p.align, dict) else None
        if al:
            if isinstance(al.get("page"), dict):
                al["page"]["notes"] = []  # its pins name the notes of the piece split
            if isinstance(al.get("proof"), dict):
                al["proof"]["note"] = f"Split from {p.title}. " + str(al["proof"].get("note") or "")
        q.align = al
        waits(q, u)
        q.save(by=u, note=f"Split from {p.title}"[:200])
        q.editors.set(p.editors.all())
        prev = sys[k - 1]
        p.rt, p.span_last_page, p.span_last_sys, p.span_last_x = a, prev[0], prev[1], None
        if tr:
            p.transcription = tr[0]
        waits(p, u)
        p.save(by=u, note=f"Split at p. {page_name(pages, at[0])}, system {at[1]}: the rest is {q.title}"[:200])
    return dict(book_pieces(b, u), made=q.id)


@api("POST")
def book_add(request, key):
    """{"first": [page, system], "last": [page, system], "mode": dastgah, "gusheh": name, "number"?}: a new piece of the
    book over those systems, with no music yet; its owner, the people editing it and its clef those of the piece
    before it (the one who adds it among its editors)."""
    b, u = book_for(request, key)
    g, num = name_fields(request.data)
    mode = str(request.data.get("mode") or "").strip()[:80]
    if not mode:
        raise Problem("Name the dastgah.")
    pages = {x.n: x for x in b.scan_pages.all()}
    first, last = book_at(b, request.data.get("first"), "first", pages), book_at(b, request.data.get("last"), "last", pages)
    if first > last:
        raise Problem("The first system comes after the last.")
    ps = Piece.objects.filter(book=b, gusheh__isnull=False, span_first_page__isnull=False)
    before = max((x for x in ps if (x.span_first_page, x.span_first_sys) <= first), key=lambda x: (x.span_first_page, x.span_first_sys), default=None) \
        or Piece.objects.filter(book=b, gusheh__isnull=False).order_by("place").first()
    from .index import header
    clef = header(before.rt).get("clef") if before else None
    rt = "\n".join(header_set([], book=b.name, dastgah=mode, gusheh=g, page=page_name(pages, first[0]), number=num or None,
                              order=order_on(b, first), clef=clef)) + "\n\n"
    shown = [page_url(pages[n], False) for n in range(first[0], last[0] + 1) if n in pages]
    with transaction.atomic():
        q = Piece(owner_id=before.owner_id if before else u.pk, status=Piece.PRIVATE, rt=rt,
                  align={"format": "radif-alignment", "version": "2", "page": {"image": shown[0], "images": shown, "staves": [], "notes": []}},
                  span_first_page=first[0], span_first_sys=first[1], span_last_page=last[0], span_last_sys=last[1])
        q.save(by=u, note="Added on the book's pages")
        eds = list(before.editors.all()) if before else []
        if not u.is_superuser and u.pk != q.owner_id and u not in eds:
            eds.append(u)
        q.editors.set(eds)
    return dict(book_pieces(b, u), made=q.id)


FIRST_NOTE = re.compile(r"(^|\s)([{(~<]*)((?:[A-Ga-g][#bksnx]*\d|r/)[^\s)}\[\]>]*)")


def with_title(line, name):
    """The system's line with the name as a title on its first note (["name"], or put first in the note's signs);
    as it was when the name is on the line already."""
    if not name or f'"{name}"' in line:
        return line
    m = FIRST_NOTE.search(re.sub(r"%.*", "", line))
    if not m:
        return line
    end = m.end(3)
    signs = re.match(r"\s*\[", line[end:])
    if signs:
        return line[:end + signs.end()] + f'"{name}", ' + line[end + signs.end():]
    return line[:end] + f' ["{name}"]' + line[end:]


@api("POST")
def book_join(request, key):
    """{"piece": id, "with": id}: the second piece (it must start where the first ends, or after) becomes the end of
    the first, its music after the first's with its name (its printed heading, else its gusheh) as a title on its first
    note, as the book prints it on that staff; then it is deleted."""
    b, u = book_for(request, key)
    p, q = editable_in(b, u, request.data.get("piece")), editable_in(b, u, request.data.get("with"))
    if p.id == q.id or not (has_span(p) and has_span(q)):
        raise Problem("Join two pieces on the pages.")
    if (q.span_first_page, q.span_first_sys) < (p.span_last_page, p.span_last_sys):
        raise Problem("Join a piece with the one after it.")
    from .index import header

    def joined(a, c):
        h, sys, tail = rt_parts(a)
        h2, sys2, tail2 = rt_parts(c)
        if not sys2:
            return a
        h2v = header("\n".join(h2))
        sys2[0] = sys2[0][:-1] + [with_title(sys2[0][-1], (h2v.get("heading") or [""])[0].strip() or (h2v.get("gusheh") or "").strip())]
        now, then, mid = carried(h, sys), carried(h2, []), []
        if q.span_first_page != p.span_last_page and header("\n".join(h2)).get("page"):
            mid.append("page: " + header("\n".join(h2))["page"])
        mid += [f"{k}: {then[k]}" for k in ("key", "time") if then.get(k) and then[k] != now.get(k)]
        if then.get("clef") in ("G", "F") and then["clef"] != now.get("clef"):  # no clef: line between systems; drawn, [clef: G]
            sys2[0] = sys2[0][:-1] + [f"[clef: {then['clef']}] " + sys2[0][-1].lstrip()]
        body2 = [l for sy in sys2 for l in sy]
        while body2 and not body2[0].strip():
            body2.pop(0)
        return "\n".join(h + [l for sy in sys for l in sy] + tail + mid + body2 + tail2).rstrip("\n") + "\n"
    with transaction.atomic():
        p.rt = joined(p.rt, q.rt)
        if p.transcription and q.transcription:
            p.transcription = joined(p.transcription, q.transcription)
        if (q.span_last_page, q.span_last_sys) > (p.span_last_page, p.span_last_sys):
            p.span_last_page, p.span_last_sys, p.span_last_x = q.span_last_page, q.span_last_sys, q.span_last_x
        waits(p, u)
        p.save(by=u, note=f"Joined with {q.title}"[:200])
        q.delete()
    return book_pieces(b, u)

def image(request, name):
    """A page image kept by the server (pieces/images.py): open once a piece showing it is approved; before that,
    only with the key the server gives the people who may see it."""
    from django.http import FileResponse, Http404
    from .images import NAME, TYPES, images_dir, is_public, key_ok
    if request.method not in ("GET", "HEAD") or not NAME.match(name):
        raise Http404
    path = images_dir() / name
    public = is_public(name)  # a piece showing it is approved
    if not path.exists() or not (public or key_ok(name, request.GET.get("k", ""))):
        raise Http404  # not approved, and no key: as if it were not there
    r = FileResponse(open(path, "rb"), content_type=TYPES[name.rsplit(".", 1)[1]])
    # a file's name is its picture's (it does not change under it): kept 30 days; with a key, as long as the key lasts
    r["Cache-Control"] = "public, max-age=2592000" if public else "private, max-age=172800"
    r["X-Content-Type-Options"] = "nosniff"
    return r


@api("GET")
def health(request):
    return {"ok": True}


# ---------------------------------------------------------------- detection jobs (pieces/jobs.py)
MAX_JOB_FILE = {"page": 20 * 1024 * 1024, "onsets": MAX_AUDIO, "align": MAX_AUDIO}


def jobs_dir():
    from pathlib import Path
    d = Path(settings.DATABASES["default"]["NAME"]).parent / "jobs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def job_json(j, waiting=""):
    out = {"id": j.id, "kind": j.kind, "status": j.status, "gpu": j.gpu}
    if j.status == DetectJob.DONE:
        out["result"] = j.result
    if j.status == DetectJob.FAILED:
        out["error"] = j.error or "The detection failed."
    if waiting:
        out["waiting"] = waiting
    return out


def _start(j):
    """Start the worker; on a cluster error the job fails at once (the editor keeps its own detection)."""
    import secrets as _s
    from . import jobs
    tok = _s.token_urlsafe(24)
    j.token_hash = sha(tok)
    try:
        j.k8s_name = jobs.launch(j, tok, j.gpu)
    except Exception as e:
        j.status, j.error, j.finished_at = DetectJob.FAILED, f"The job could not be started: {e}"[:500], timezone.now()
    j.save()


@api("POST")
def jobs_submit(request):
    import hashlib
    from . import jobs
    u = need_runner(request)
    kind = request.data.get("kind")
    if kind not in MAX_JOB_FILE:
        raise Problem("kind is page, onsets or align.")
    f = request.FILES.get("file")
    if not f:
        raise Problem("Send the file as file.")
    if f.size > MAX_JOB_FILE[kind]:
        raise Problem("The file is too large.")
    try:
        params = json.loads(request.data.get("params") or "{}")
        assert isinstance(params, dict)
    except (ValueError, AssertionError):
        raise Problem("params is a JSON object.")
    params = {k: params[k] for k in ("key", "start", "end", "notes", "video_start", "tab_onsets") if params.get(k) not in (None, "")}
    if kind == "align":  # the score's notes: [{id, cents, beats, grace, rest}]
        ns = params.get("notes")
        if not isinstance(ns, list) or not ns or len(ns) > 5000:
            raise Problem("An alignment needs the score's notes.")
        params["notes"] = [{k: n.get(k) for k in ("id", "cents", "beats", "grace", "rest")} for n in ns if isinstance(n, dict)]
    h = hashlib.sha256()
    for chunk in f.chunks():
        h.update(chunk)
    digest = h.hexdigest()
    done = DetectJob.objects.filter(kind=kind, input_sha=digest, params=params, status=DetectJob.DONE).first()
    if done:
        return job_json(done)
    if not jobs.available():
        return JsonResponse({"error": "Detection on the cluster is not available here.", "jobs": False}, status=503)
    key = f"jobs:{u.pk}"
    n = cache.get_or_set(key, 0, 3600)
    if n >= 60 and not u.is_superuser:
        raise Problem("Sixty detections an hour at most: wait a little.", 429)
    cache.incr(key)
    running = DetectJob.objects.filter(kind=kind, input_sha=digest, params=params, status__in=[DetectJob.QUEUED, DetectJob.RUNNING]).first()
    if running:
        return job_json(running)
    j = DetectJob(kind=kind, by=u, input_sha=digest, params=params, input_name=(f.name or "")[:200], gpu=jobs.gpu_for(kind))
    with open(jobs_dir() / j.id, "wb") as out:
        for chunk in f.chunks():
            out.write(chunk)
    _start(j)
    return job_json(j)


@api("GET")
def job_status(request, jid):
    from . import jobs
    u = need_runner(request)
    j = DetectJob.objects.filter(pk=jid).first()
    if not j or (j.by_id != u.pk and not u.is_superuser):
        raise Problem("No such job.", 404)
    waiting = ""
    if j.status in (DetectJob.QUEUED, DetectJob.RUNNING) and j.k8s_name:
        st, why = jobs.state(j.k8s_name)
        age = (timezone.now() - j.created_at).total_seconds()
        if st == "running" and j.status == DetectJob.QUEUED:
            j.status = DetectJob.RUNNING; j.save(update_fields=["status"])
        elif st in ("failed", "gone") and j.status != DetectJob.DONE:
            j.refresh_from_db()
            if j.status not in (DetectJob.DONE, DetectJob.FAILED):
                j.status, j.error, j.finished_at = DetectJob.FAILED, "The worker stopped without an answer.", timezone.now(); j.save()
        elif st == "queued":
            waiting = "gpu" if j.gpu else "node"
            # a GPU job still waiting for a GPU: the same job on a CPU node instead
            if j.gpu and age > float(jobs.env("JOB_GPU_WAIT", "120")) and "Unschedulable" in why:
                jobs.delete(j.k8s_name)
                j.gpu = False
                _start(j)
                waiting = "node"
        if age > 1500 and j.status in (DetectJob.QUEUED, DetectJob.RUNNING):
            j.status, j.error, j.finished_at = DetectJob.FAILED, "The detection took too long.", timezone.now(); j.save()
    return job_json(j, waiting)


def _worker_job(request, jid):
    j = DetectJob.objects.filter(pk=jid).first()
    tok = request.headers.get("X-Job-Token", "")
    if not j or not tok or sha(tok) != j.token_hash:
        raise Problem("No such job.", 404)
    return j


@csrf_exempt
@require_http_methods(["GET"])
def job_input(request, jid):
    from django.http import FileResponse
    try:
        j = _worker_job(request, jid)
    except Problem as p:
        return JsonResponse({"error": str(p)}, status=p.status)
    path = jobs_dir() / j.id
    if not path.exists():
        return JsonResponse({"error": "The file is gone."}, status=410)
    if j.status == DetectJob.QUEUED:
        DetectJob.objects.filter(pk=j.pk, status=DetectJob.QUEUED).update(status=DetectJob.RUNNING)
    return FileResponse(open(path, "rb"), content_type="application/octet-stream")


@api("POST")
def job_result(request, jid):
    j = _worker_job(request, jid)
    if j.status in (DetectJob.DONE, DetectJob.FAILED):
        return {"ok": True}
    if request.data.get("ok"):
        j.status, j.result = DetectJob.DONE, request.data.get("result")
    else:
        j.status, j.error = DetectJob.FAILED, str(request.data.get("error") or "The detection failed.")[:500]
    j.finished_at = timezone.now()
    j.save()
    # the file is kept 30 days (an alignment's recording is what a better method is tried on); older ones go
    import time as _t
    for f in jobs_dir().iterdir():
        try:
            if _t.time() - f.stat().st_mtime > 30 * 86400:
                f.unlink()
        except OSError:
            pass
    return {"ok": True}


# ---------------------------------------------------------------- who proofreads what (superusers)
def people_json(u):
    prof = getattr(u, "profile", None)
    return {"email": u.email, "name": (prof.name if prof else "") or u.email.split("@")[0], "role": prof.role if prof else ""}


@api("GET", "POST")
def assignments(request):
    """GET: every piece with its book, dastgah and gusheh and the proofreaders (editors and agents) given it, and the
    people who can be given pieces. POST {pieces: [ids], email, assign: true | false}: gives or takes them away."""
    u = need_user(request)
    if not u.is_superuser:
        raise Problem("Only a superuser assigns proofreaders.", 403)
    User = get_user_model()
    if request.method == "POST" and "status" in request.data:  # publishing: {pieces, status: public | link | private}
        ids, st = request.data.get("pieces") or [], request.data.get("status")
        if st not in (Piece.PUBLIC, Piece.LINK, Piece.PRIVATE) or not isinstance(ids, list) or len(ids) > 5000:
            raise Problem("Send a list of piece ids and a status: public, link or private.")
        n = 0
        for p in Piece.objects.filter(id__in=ids).exclude(status=st):
            p.status = st
            if st == Piece.PUBLIC:
                p.reviewed_by, p.reviewed_at, p.review_note = u, timezone.now(), ""
            p.save(by=u, note={"public": "published", "link": "shared by link", "private": "made private"}[st]); n += 1
        return {"changed": n}
    if request.method == "POST":
        ids, email, on = request.data.get("pieces") or [], str(request.data.get("email") or ""), bool(request.data.get("assign"))
        who = User.objects.filter(email=email, profile__role__in=[Profile.EDITOR, Profile.AGENT]).first()
        if not who:
            raise Problem("No editor or agent with that address.")
        if not isinstance(ids, list) or len(ids) > 5000:
            raise Problem("Send a list of piece ids.")
        qs = Piece.objects.filter(id__in=ids)
        for p in qs:
            (p.editors.add if on else p.editors.remove)(who)
        return {"changed": qs.count()}
    people = [people_json(x) for x in User.objects.filter(profile__role__in=[Profile.EDITOR, Profile.AGENT]).select_related("profile").order_by("email")]
    # the values asked for only (not the music), and every piece's proofreaders in one query
    eds = {}
    for pid, email in Piece.editors.through.objects.order_by("id").values_list("piece_id", "user__email"):
        eds.setdefault(pid, []).append(email)
    rows = Piece.objects.filter(book__isnull=False).order_by(*Piece._meta.ordering).values_list(
        "id", "title", "book__name", "gusheh__mode__name", "gusheh__name", "page", "number", "place", "status", "proofread", "transcriber")
    out = [{"id": i, "title": t, "book": b, "mode": m or "", "gusheh": g or "", "page": pg, "number": no, "place": pl,
            "status": st, "proofread": pr, "transcriber": tr, "editors": eds.get(i, [])}
           for i, t, b, m, g, pg, no, pl, st, pr, tr in rows]
    return {"people": people, "pieces": out}
