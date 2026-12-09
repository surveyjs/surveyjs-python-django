"""Demo only: the Data panel's read-back, GET /demo/stored/<slug>, and records-edit's Start over (demo/views.py)."""

from django.urls import path

from demo import views

urlpatterns = [
    path("demo/stored/<slug:slug>", views.stored),
    path("demo/orders/reset", views.reset_orders),
]
