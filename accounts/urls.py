from django.urls import path

from . import community, views

app_name = "accounts"

urlpatterns = [
    path("people/", community.search_members, name="search"),
    path("people/<int:pk>/", community.public_profile, name="public"),
    path("register/", views.register, name="register"),
    path("login/", views.AccountLoginView.as_view(), name="login"),
    path("logout/", views.AccountLogoutView.as_view(), name="logout"),
    path("profile/", views.profile, name="profile"),
    path("profile/edit/", community.edit, name="profile_edit"),
    path("password/change/", views.AccountPasswordView.as_view(), name="password_change"),
]
