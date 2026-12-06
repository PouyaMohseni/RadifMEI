from django.urls import path

from . import research_views, views

urlpatterns = [
    path("health", views.health),
    path("auth/register", views.auth_register),
    path("auth/login", views.auth_login),
    path("auth/logout", views.auth_logout),
    path("me", views.me),
    path("pieces", views.pieces),
    path("pieces/<str:pid>", views.piece),
    path("pieces/<str:pid>/review", views.review),
    path("pieces/<str:pid>/versions", views.versions),
    path("pieces/<str:pid>/versions/<int:n>", views.version),
    path("pieces/<str:pid>/versions/<int:n>/restore", views.restore),
    path("corpus", views.corpus),
    path("catalog", views.catalog),
    path("order", views.order),
    path("onsets", views.onsets),
    path("jobs", views.jobs_submit),
    path("jobs/<str:jid>", views.job_status),
    path("jobs/<str:jid>/input", views.job_input),
    path("jobs/<str:jid>/result", views.job_result),
    path("review", views.review_list),
    path("assignments", views.assignments),
    path("examples", views.examples),
    path("images/<str:name>", views.image),
    path("research", research_views.research_about),
    path("research/tokens", research_views.research_tokens),
    path("research/tokens/<int:tid>", research_views.research_token),
    path("research/<str:tool>", research_views.research_call),
]
