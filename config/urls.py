
from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

from market import views_catalog


urlpatterns = [
    # 管理员后台
    path("admin/", admin.site.urls),

    # 用户模块
    path("accounts/", include("accounts.urls")),

    # 商品模块
    path("products/", include("market.urls")),

    # 兼容原商品路由命名
    path("products/", include("market.urls_catalog")),

    # 订单模块
    path("orders/", include("orders.urls")),

    # 网站首页
    path("", views_catalog.home, name="home"),
]

# 开发环境下访问上传图片
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )