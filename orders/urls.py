
from django.urls import path
from django.http import HttpResponse
from django.views.decorators.http import require_POST

app_name = "orders"


def placeholder(request, **kwargs):
    return HttpResponse("订单功能正在开发中", status=501)


urlpatterns = [
    path("", placeholder, name="list"),
    path(
        "create/<int:product_id>/",
        placeholder,
        name="create",
    ),
    path("<int:id>/", placeholder, name="detail"),
    path(
        "<int:id>/confirm/",
        require_POST(placeholder),
        name="confirm",
    ),
    path(
        "<int:id>/complete/",
        require_POST(placeholder),
        name="complete",
    ),
    path(
        "<int:id>/cancel/",
        require_POST(placeholder),
        name="cancel",
    ),
]