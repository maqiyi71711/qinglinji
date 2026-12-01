"""4 号路由：商品展示（由 1 号在公共路由中统一挂载）。

挂载方式（指南 7.1）：/products/ 前缀
    path("products/", include("market.urls_catalog")),
首页 / 由公共路由指向 views_catalog.home：
    path("", views_catalog.home, name="home"),
"""

from django.urls import path

from . import views_catalog

app_name = "catalog"

urlpatterns = [
    path("", views_catalog.product_list, name="product_list"),
    path("textbooks/", views_catalog.textbook_list, name="textbook_list"),
    path("<int:pk>/", views_catalog.product_detail, name="product_detail"),
]
