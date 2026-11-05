# PythonAnywhere's WSGI file for the Radif Editor server (Web tab > WSGI configuration file): replace its contents
# with this file.
import os
import sys

APP = os.path.expanduser("~/radif-server")
if APP not in sys.path:
    sys.path.insert(0, APP)
os.chdir(APP)
os.environ["DJANGO_SETTINGS_MODULE"] = "radif_server.settings"

from django.core.wsgi import get_wsgi_application  # noqa: E402

application = get_wsgi_application()
