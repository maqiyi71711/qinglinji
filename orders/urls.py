from django.urls import path
from . import views

app_name = "orders"
urlpatterns = [
    path("", views.order_list, name="list"),
    path("create/<int:product_id>/", views.create, name="create"),
    path("<int:id>/", views.detail, name="detail"),
    path("<int:id>/confirm/", views.confirm, name="confirm"),
    path("<int:id>/complete/", views.complete, name="complete"),
    path("<int:id>/cancel/", views.cancel, name="cancel"),
]
