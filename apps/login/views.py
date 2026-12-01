from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from apps.home.models import UserProfile

from .forms import LoginForm
from .throttling import (
    clear_login_failures,
    login_is_locked,
    record_login_failure,
)


INVALID_CREDENTIALS_MESSAGE = "Invalid email/username or password."


def login_view(request):
    if request.user.is_authenticated:
        return redirect("home:home")

    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            identifier = form.cleaned_data["identifier"]
            password = form.cleaned_data["password"]
            remote_addr = request.META.get("REMOTE_ADDR", "")
            if login_is_locked(identifier, remote_addr):
                form.add_error(None, INVALID_CREDENTIALS_MESSAGE)
            else:
                user = authenticate(request, username=identifier, password=password)
                if user is not None:
                    clear_login_failures(identifier, remote_addr)
                    auth_login(request, user)
                    profile, _ = UserProfile.objects.get_or_create(
                        user=user,
                        defaults={"display_name": user.get_full_name()},
                    )
                    if not profile.onboarding_completed:
                        return redirect("onboarding:start")
                    return redirect("home:home")
                record_login_failure(identifier, remote_addr)
                form.add_error(None, INVALID_CREDENTIALS_MESSAGE)
    else:
        form = LoginForm()

    return render(request, "login/login.html", {"form": form})


@require_POST
def logout_view(request):
    auth_logout(request)
    return redirect("login:login")
