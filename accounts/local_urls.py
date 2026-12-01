"""Local preview until the shared URLConf includes accounts.urls."""
from django.urls import include, path

from config.urls import urlpatterns as project_urls

urlpatterns = [path("accounts/", include("accounts.urls")), *project_urls]
