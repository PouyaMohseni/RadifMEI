import os
import threading

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "radif_server.settings")
application = get_wsgi_application()


def _warm():
    """The research index built as the server starts (each worker keeps its own), not on the first question asked."""
    try:
        from pieces.research import entries
        entries()
    except Exception:  # the first question builds it then
        pass


if os.environ.get("RESEARCH_WARM", "1") == "1":
    threading.Thread(target=_warm, daemon=True, name="research-warm").start()
