
from django.contrib import admin
from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

from market import views_catalog


urlpatterns = [
    path('admin/', admin.site.urls),

    # 4 号：商品展示（列表 / 教材专区 / 详情），挂载到 /products/
    path('products/', include('market.urls_catalog')),

    # 青邻集首页：改为展示数据库中的真实商品
    path('', views_catalog.home, name='home'),
]

# 开发环境中访问上传图片
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )
