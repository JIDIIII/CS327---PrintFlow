from django.urls import path

from . import views


app_name = "orders"

urlpatterns = [
    path("", views.order_list, name="list"),
    path("history/", views.order_history, name="history"),
    path("new/", views.order_create, name="create"),
    path("<int:pk>/edit/", views.order_edit, name="edit"),
    path("<int:pk>/", views.order_detail, name="detail"),
]
