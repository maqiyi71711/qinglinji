
from django.contrib import admin
from django.urls import path
from django.views.generic import TemplateView
from django.conf import settings
from django.conf.urls.static import static


urlpatterns = [
    path('admin/', admin.site.urls),

    # 青邻集首页
    path(
        '',
        TemplateView.as_view(
            template_name='home.html'
        ),
        name='home'
    ),
]

# 开发环境中访问上传图片
if settings.DEBUG:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT
    )