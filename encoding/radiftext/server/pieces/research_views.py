"""The research API's views: /api/research (what the corpus is), /api/research/<tool> (a question, JSON in, JSON
out), and /api/research/tokens (a signed-in person's research tokens: make, list, revoke).

Every call needs a token, a research token or the editor's own, and is counted against that token's limits a minute
and a day (a superuser's own editor token is not limited); the site's own pages may ask the counting tools
(PUBLIC_TOOLS) without one, counted by the asker's address. Each call is logged: who, which tool, with what.
"""
import logging
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from . import research as R
from .models import ApiToken
from .views import Problem, api, need_user

log = logging.getLogger("research")

# tool -> (function, the arguments it takes)
TOOLS = {
    "values": (R.values, ("field", "filters", "limit")),
    "query": (R.query, ("filters", "group_by", "metrics", "sort", "limit", "notes")),
    "pitch_profile": (R.pitch_profile, ("filters", "group_by", "weight", "pitch", "top")),
    "interval_profile": (R.interval_profile, ("filters", "group_by", "ignore_grace")),
    "sign_profile": (R.sign_profile, ("filters", "group_by", "family", "sign", "by_pitch", "pitch", "top")),
    "pitch_signs": (R.pitch_signs, ("filters", "group_by", "pitch", "family", "top")),
    "seyir": (R.seyir, ("filters", "group_by", "parts", "pitch")),
    "motifs": (R.motifs, ("filters", "length", "unit", "top", "min_pieces", "ignore_grace", "merge_repeats")),
    "find_melody": (R.find_melody, ("query", "filters", "match", "ignore_grace", "merge_repeats", "limit", "group_by")),
    "find_signs": (R.find_signs, ("query", "filters", "ignore_grace", "limit", "group_by")),
    "find_rhythm": (R.find_rhythm, ("query", "filters", "limit", "group_by")),
    "find_text": (R.find_text, ("query", "filters", "where", "limit", "group_by")),
    "poem_lines": (R.poem_lines, ("query", "filters", "where", "limit")),
    "compare": (R.compare, ("gusheh", "mode", "books", "pitch")),
    "endings": (R.endings, ("filters", "group_by", "length", "pitch", "top")),
    "pitch_set": (R.pitch_set, ("filters", "group_by", "min_share")),
    "contrast": (R.contrast, ("a", "b", "what", "length", "pitch", "top")),
    "similarity": (R.similarity, ("filters", "group_by", "feature", "length", "pitch")),
    "rhythm_profile": (R.rhythm_profile, ("filters", "group_by")),
    "sign_context": (R.sign_context, ("sign", "filters", "group_by", "pitch")),
    "sign_pairs": (R.sign_pairs, ("filters", "group_by", "family", "top")),
    "dastgah_path": (R.dastgah_path, ("mode", "books")),
    "gusheh_order": (R.gusheh_order, ("mode", "books")),
    "note_table": (R.note_table, ("filters", "by", "notes", "group_by", "top")),
    "pivot": (R.pivot, ("filters", "rows", "cols", "metric", "notes", "limit")),
    "correlate": (R.correlate, ("filters", "x", "y", "by", "notes")),
    "difference": (R.difference, ("a", "b", "metric", "notes")),
    "transitions": (R.transitions, ("filters", "group_by", "pitch", "top")),
    "name_variants": (R.name_variants, ("field", "name", "filters", "min_score", "limit")),
    "pieces": (R.pieces, ("filters", "limit", "offset")),
}
BATCH_MAX = 10
# what the site's pages ask without a sign-in: counts and shares over a scope (Analysis), and where signs, a rhythm or
# words of a poem are (Search: places only, never a piece's notes or text)
PUBLIC_TOOLS = {"values", "query", "pitch_profile", "interval_profile", "sign_profile", "rhythm_profile", "pitch_set", "seyir",
                "find_melody", "find_signs", "find_rhythm", "find_text", "poem_lines"}


def limits(user, tok):
    if tok and tok.scope == ApiToken.RESEARCH:
        return tok.per_minute or settings.RESEARCH_PER_MINUTE, tok.per_day or settings.RESEARCH_PER_DAY
    return settings.RESEARCH_PER_MINUTE, settings.RESEARCH_PER_DAY


def asker(request):
    fwd = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return (fwd.split(",")[0].strip() if fwd else "") or request.META.get("REMOTE_ADDR", "") or "?"


def count_call(request, tool=None):
    """Counts the call against the token's limits (without a sign-in, a counting tool's against the address's);
    429 past either."""
    user, tok = request.api_user, request.api_token
    if not user:
        if tool not in PUBLIC_TOOLS:
            need_user(request)
        per_minute, per_day = settings.RESEARCH_PUBLIC_PER_MINUTE, settings.RESEARCH_PUBLIC_PER_DAY
        key = f"research:ip:{asker(request)}"
    elif user.is_superuser and not (tok and tok.scope == ApiToken.RESEARCH):
        return None
    else:
        per_minute, per_day = limits(user, tok)
        # an app's access tokens turn over every hour: its limits are its connection's
        key = f"research:{('g' + str(tok.grant_id)) if tok and tok.grant_id else tok.pk if tok else 'u' + str(user.pk)}"
    now = timezone.now()
    km, kd = f"{key}:m:{now:%Y%m%d%H%M}", f"{key}:d:{now:%Y%m%d}"
    for k, lim, ttl, what in ((km, per_minute, 120, "minute"), (kd, per_day, 2 * 86400, "day")):
        cache.add(k, 0, ttl)
        try:
            n = cache.incr(k)
        except ValueError:
            cache.set(k, 1, ttl)
            n = 1
        if n > lim:
            raise Problem(f"Too many calls: this token may make {lim} research calls a {what}. "
                          + ("Wait a minute." if what == "minute" else "Try again tomorrow (UTC)."), 429)
    return {"per_minute": per_minute, "per_day": per_day, "used_today": cache.get(kd, 0)}


FINDS = {"find_melody", "find_signs", "find_rhythm", "find_text"}


def compact(out):
    """A search's places as [piece, page, system] (with "poem" or "sung", and 1 when close, for find_text): what the
    site lists, a tenth of the size; the piece's book and gusheh it has already."""
    out["places"] = [[p["piece"], p["page"], p["system"]] + ([p["in"], 1 if p.get("close") else 0] if "in" in p else [])
                     for p in out.get("places", [])]
    out["compact"] = True
    return out


def run(fn, args, data):
    kw = {}
    for a in args:
        if a in data:
            kw["f" if a == "filters" else "query_text" if a == "query" else a] = data[a]
    try:
        return fn(**kw)
    except R.Bad as e:
        raise Problem(str(e))
    except (TypeError, ValueError) as e:
        raise Problem(f"Bad arguments: {e}")


@api("GET", research=True)
def research_about(request):
    usage = count_call(request)
    out = R.about()
    out["tools"] = {name: list(args) for name, (_, args) in TOOLS.items()}
    out["tools"]["batch"] = ["calls"]
    out["limits"] = usage
    return out


def batch(request):
    """Several questions in one request: {"calls": [{"tool": ..., "args": {...}}, ...]} (ten at most), each counted
    against the limits as a call of its own; each answer, or its error, in order."""
    calls = request.data.get("calls")
    if set(request.data) - {"calls"} or not isinstance(calls, list) or not calls:
        raise Problem('batch takes {"calls": [{"tool": "query", "args": {...}}, ...]}.')
    if len(calls) > BATCH_MAX:
        raise Problem(f"A batch holds {BATCH_MAX} calls at most.")
    results, usage = [], None
    for c in calls:
        tool = (c or {}).get("tool") if isinstance(c, dict) else None
        args = (c or {}).get("args") or {} if isinstance(c, dict) else {}
        if tool not in TOOLS or not isinstance(args, dict):
            results.append({"tool": tool, "error": f"No tool {tool!r}; tools: {sorted(TOOLS)}."})
            continue
        unknown = set(args) - set(TOOLS[tool][1])
        if unknown:
            results.append({"tool": tool, "error": f"{tool} takes {list(TOOLS[tool][1])}; not {sorted(unknown)}."})
            continue
        try:
            usage = count_call(request, tool)
        except Problem as e:  # past the limits: the answers so far, and why the rest were not asked
            results.append({"tool": tool, "error": str(e), "status": e.status})
            break
        log.info("research user=%s token=%s tool=%s (batch) args=%s", request.api_user.pk if request.api_user else "ip:" + asker(request),
                 request.api_token.pk if request.api_token else "-", tool, {k: args[k] for k in sorted(args)})
        try:
            results.append({"tool": tool, "answer": run(TOOLS[tool][0], TOOLS[tool][1], args)})
        except Problem as e:
            results.append({"tool": tool, "error": str(e)})
    out = {"results": results}
    if usage:
        out["limits"] = usage
    return out


@api("POST", research=True)
def research_call(request, tool):
    if tool == "batch":
        return batch(request)
    if tool not in TOOLS:
        raise Problem(f"No tool {tool!r}; tools: {sorted(TOOLS) + ['batch']}.", 404)
    usage = count_call(request, tool)
    fn, args = TOOLS[tool]
    data = dict(request.data)
    small = tool in FINDS and bool(data.pop("compact", False))
    unknown = set(data) - set(args)
    if unknown:
        raise Problem(f"{tool} takes {list(args)}; not {sorted(unknown)}.")
    log.info("research user=%s token=%s tool=%s args=%s", request.api_user.pk if request.api_user else "ip:" + asker(request),
             request.api_token.pk if request.api_token else "-", tool, {k: request.data[k] for k in sorted(request.data)})
    out = run(fn, args, data)
    if small:
        out = compact(out)
    if usage:
        out["limits"] = usage
    return out


def token_json(t):
    today = cache.get(f"research:{t.pk}:d:{timezone.now():%Y%m%d}", 0)
    return {"id": t.pk, "name": t.name, "created_at": t.created_at.isoformat(),
            "last_used": t.last_used.isoformat() if t.last_used else None,
            "per_minute": t.per_minute or settings.RESEARCH_PER_MINUTE, "per_day": t.per_day or settings.RESEARCH_PER_DAY,
            "used_today": today}


@api("GET", "POST")
def research_tokens(request):
    """A signed-in person's research tokens. POST {name, per_minute, per_day}: a new one (the key is shown once);
    the limits can be set lower than the server's, not higher (a superuser may set any)."""
    user = need_user(request)
    mine = ApiToken.objects.filter(user=user, scope=ApiToken.RESEARCH, grant__isnull=True).order_by("-created_at")
    if request.method == "GET":
        return {"tokens": [token_json(t) for t in mine],
                "defaults": {"per_minute": settings.RESEARCH_PER_MINUTE, "per_day": settings.RESEARCH_PER_DAY},
                "max_tokens": settings.RESEARCH_TOKENS_PER_USER}
    if mine.count() >= settings.RESEARCH_TOKENS_PER_USER and not user.is_superuser:
        raise Problem(f"You have {settings.RESEARCH_TOKENS_PER_USER} research tokens already: revoke one first.")
    name = str(request.data.get("name") or "").strip()[:80] or "research token"

    def lim(k, default):
        v = request.data.get(k)
        if v in (None, ""):
            return None
        try:
            v = int(v)
        except (TypeError, ValueError):
            raise Problem(f"{k}: a whole number.")
        if v < 1:
            raise Problem(f"{k}: at least 1.")
        return v if user.is_superuser else min(v, default)

    key, tok = ApiToken.issue(user, scope=ApiToken.RESEARCH, name=name,
                              per_minute=lim("per_minute", settings.RESEARCH_PER_MINUTE),
                              per_day=lim("per_day", settings.RESEARCH_PER_DAY))
    return {"token": key, **token_json(tok)}


@api("DELETE")
def research_token(request, tid):
    user = need_user(request)
    n, _ = ApiToken.objects.filter(user=user, scope=ApiToken.RESEARCH, grant__isnull=True, pk=tid).delete()
    if not n:
        raise Problem("No such research token.", 404)
    return {"ok": True}


@api("GET", research=True)
def research_whoami(request):
    """Who a token belongs to, not counted against its limits: for the MCP server, which checks each request's token."""
    user, tok = need_user(request), request.api_token
    return {"user": user.pk, "scope": "research" if tok and tok.scope == ApiToken.RESEARCH else "editor",
            "expires_at": int(tok.expires_at.timestamp()) if tok and tok.expires_at else None,
            "client": tok.grant.client.client_id if tok and tok.grant_id else None}


DOCS_DIR = Path(__file__).resolve().parent.parent / "guides"
TAXONOMY = Path(__file__).resolve().with_name("radif-taxonomy.xml")
RESEARCH_MD = Path(__file__).resolve().parent.parent / "RESEARCH.md"


def docs_list():
    out = {"research": "How to use the research API: its tools, filters and limits (RESEARCH.md).",
           "taxonomy": "The radif taxonomy (MEI classDecls): every sign of the note-level grammar, with what it means.",
           "notation": "General notation read in every book (repeats, endings, 8va, boxes, ...)."}
    for f in sorted(DOCS_DIR.glob("*.md")):
        if f.stem != "notation":
            out["guide/" + f.stem] = f"How {f.stem.replace('-', ' ').title()} writes its signs (the book's own sign guide)."
    return out


@api("GET", research=True)
def research_docs(request, name=None):
    """The documents an agent reads beside the tools (not counted): with no name the list, else one document's text."""
    need_user(request)
    if name is None:
        return {"docs": docs_list()}
    if name == "research":
        f = RESEARCH_MD
    elif name == "taxonomy":
        f = TAXONOMY
    elif name == "notation":
        f = DOCS_DIR / "notation.md"
    elif name.startswith("guide/") and name[6:].replace("-", "").isalnum():
        f = DOCS_DIR / f"{name[6:]}.md"
    else:
        f = None
    if not f or not f.exists():
        raise Problem(f"No document {name!r}; documents: {sorted(docs_list())}.", 404)
    return {"name": name, "type": "application/xml" if f.suffix == ".xml" else "text/markdown", "text": f.read_text()}
