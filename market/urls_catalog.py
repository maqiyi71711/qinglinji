"""4 号路由：商品展示（由 1 号在公共路由中统一挂载）。

挂载方式（指南 7.1）：/products/ 前缀
    path("products/", include("market.urls_catalog")),
首页 / 由公共路由指向 views_catalog.home：
    path("", views_catalog.home, name="home"),
"""

from django.urls import path

from . import views_catalog, views_manage
from .views_price import price_edit

app_name = "catalog"

urlpatterns = [
    path("<int:pk>/sold-visibility/", views_manage.sold_visibility, name="sold_visibility"),
    path("<int:pk>/price/", price_edit, name="product_price"),
    path("new/", views_manage.product_create, name="product_create"),
    path("mine/", views_manage.product_mine, name="product_mine"),
    path("selling/", views_manage.product_selling, name="product_selling"),
    path("<int:pk>/edit/", views_manage.product_edit, name="product_edit"),
    path("<int:pk>/off-shelf/", views_manage.product_off_shelf, name="product_off_shelf"),
    path("<int:pk>/relist/", views_manage.product_relist, name="product_relist"),
    path("", views_catalog.product_list, name="product_list"),
    path("textbooks/", views_catalog.textbook_list, name="textbook_list"),
    path("<int:pk>/", views_catalog.product_detail, name="product_detail"),
]
