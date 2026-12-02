
from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

from market import views_catalog
from .public_views import product_image


urlpatterns = [
    path("chat/", include("chat.urls")),
    path("sync/", include("config.urls_sync")),
    # 管理员后台
    path("admin/", admin.site.urls),

    # 用户模块
    path("accounts/", include("accounts.urls")),

    # A 的真实路由优先；market 命名空间保留共享接口别名。
    path("products/", include("market.urls_catalog")),
    path("products/", include("market.urls")),

    # 订单模块
    path("orders/", include("orders.urls")),

    # 网站首页
    path("", views_catalog.home, name="home"),
]

# 开发环境下访问上传图片
if settings.DEBUG:
    urlpatterns += [path("media/products/<path:name>", product_image, {"product_prefix": True})]
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
