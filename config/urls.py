"""Main URL configuration for the SugarLert project."""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", RedirectView.as_view(pattern_name="login:login", permanent=False)),
    path("", include("apps.login.urls")),
    path("register/", include("apps.register.urls")),
    path("home/", include("apps.home.urls")),
    path("log/", include("apps.home.log_urls")),
    path("stats/", include(("apps.home.stats_urls", "stats"), namespace="stats")),
    path(
        "onboarding/",
        include(("apps.profile.onboarding_urls", "onboarding"), namespace="onboarding"),
    ),
    path("profile/", include("apps.profile.urls")),
    path("settings/", include("apps.user_settings.urls")),
    path("chat/", include("apps.chat.urls")),
]
