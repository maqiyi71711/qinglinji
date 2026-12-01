from django.urls import path
from .sync_views import snapshot
urlpatterns = [
    path("<str:kind>/", snapshot, name="sync-page"),
    path("<str:kind>/<int:id>/", snapshot, name="sync-object"),
]
