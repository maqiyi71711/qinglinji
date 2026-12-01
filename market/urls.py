
from django.urls import path
from django.http import HttpResponse
from django.views.decorators.http import require_POST

from . import views_catalog

app_name = "market"


def placeholder(request, **kwargs):
    return HttpResponse("商品功能正在开发中", status=501)


def product_detail(request, id):
    return views_catalog.product_detail(request, pk=id)


urlpatterns = [
    path("", views_catalog.product_list, name="list"),
    path(
        "textbooks/",
        views_catalog.textbook_list,
        name="textbook_list",
    ),
    path("new/", placeholder, name="publish"),
    path("mine/", placeholder, name="mine"),
    path("<int:id>/", product_detail, name="detail"),
    path("<int:id>/edit/", placeholder, name="edit"),
    path(
        "<int:id>/off-shelf/",
        require_POST(placeholder),
        name="off_shelf",
    ),
]