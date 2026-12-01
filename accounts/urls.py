
from django.urls import path
from django.http import HttpResponse
from django.views.decorators.http import require_POST

app_name = "accounts"


def placeholder(request, **kwargs):
    return HttpResponse("用户功能正在开发中", status=501)


urlpatterns = [
    path("register/", placeholder, name="register"),
    path("login/", placeholder, name="login"),
    path("logout/", require_POST(placeholder), name="logout"),
    path("profile/", placeholder, name="profile"),
]