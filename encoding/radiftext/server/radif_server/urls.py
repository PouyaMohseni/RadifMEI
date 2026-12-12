from django.contrib import admin
from django.urls import include, path

from pieces import oauth

admin.site.site_header = "Radif Editor"
admin.site.site_title = "Radif Editor"
admin.site.index_title = "Pieces and accounts"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("pieces.urls")),
    path(".well-known/oauth-authorization-server", oauth.metadata),
]
