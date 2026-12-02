from django.urls import path
from . import views

app_name = "chat"
urlpatterns = [
    path("notices/<int:id>/", views.open_notice, name="open_notice"),
    path("", views.inbox, name="inbox"),
    path("start/<int:product_id>/", views.start, name="start"),
    path("badge/", views.badge, name="badge"),
    path('images/<int:message_id>/<str:variant>/', views.image_file, name='image'),
    path("<int:id>/", views.detail, name="detail"),
    path("<int:id>/send/", views.send, name="send"),
    path("<int:id>/updates/", views.updates, name="updates"),
    path("<int:id>/read/", views.read, name="read"),
]
