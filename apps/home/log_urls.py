from django.urls import path

from . import views

urlpatterns = [
    path("", views.food_log_view, name="food_log"),
    path("highlights/", views.food_highlights_view, name="food_highlights"),
]
