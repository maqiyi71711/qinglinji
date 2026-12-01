"""Shared compatibility names; delegate to A's real catalog and seller views."""
from functools import wraps
from django.urls import path
from . import views_catalog, views_manage

app_name = "market"


def by_id(view):
    @wraps(view)
    def wrapped(request, id):
        return view(request, pk=id)
    return wrapped


urlpatterns = [
    path("", views_catalog.product_list, name="list"),
    path("textbooks/", views_catalog.textbook_list, name="textbook_list"),
    path("new/", views_manage.product_create, name="publish"),
    path("mine/", views_manage.product_mine, name="mine"),
    path("<int:id>/", by_id(views_catalog.product_detail), name="detail"),
    path("<int:id>/edit/", by_id(views_manage.product_edit), name="edit"),
    path("<int:id>/off-shelf/", by_id(views_manage.product_off_shelf), name="off_shelf"),
    path("<int:id>/relist/", by_id(views_manage.product_relist), name="relist"),
]
