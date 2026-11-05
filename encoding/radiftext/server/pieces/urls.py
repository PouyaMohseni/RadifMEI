from django.urls import path

from . import views

urlpatterns = [
    path("health", views.health),
    path("auth/register", views.auth_register),
    path("auth/login", views.auth_login),
    path("auth/logout", views.auth_logout),
    path("me", views.me),
    path("pieces", views.pieces),
    path("pieces/<str:pid>", views.piece),
    path("pieces/<str:pid>/review", views.review),
    path("review", views.review_list),
    path("examples", views.examples),
]
