from django.urls import path

from . import views

app_name = "chat"

urlpatterns = [
    path("ailert/", views.ailert_archive, name="ailert"),
    path("ai/send/", views.ai_send, name="ai_send"),
    path("doctor/send/", views.doctor_send, name="doctor_send"),
    path("<str:kind>/history/", views.history, name="history"),
    path("<str:kind>/clear/", views.clear_history, name="clear_history"),
    path("settings/", views.chat_settings, name="settings"),
    path("settings/update/", views.update_chat_settings, name="update_settings"),
]
