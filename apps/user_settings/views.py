from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.shortcuts import redirect, render

from apps.home.models import UserProfile
from apps.profile.forms import DailySugarLimitForm

@login_required(login_url="login:login")
def settings_view(request):
    profile = getattr(request, "user_profile", None)
    if profile is None:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)

    form = DailySugarLimitForm(
        request.POST if request.method == "POST" else None,
        instance=profile,
    )
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Daily sugar limit updated.")
        return redirect("user_settings:settings")

    return render(
        request,
        "user_settings/settings.html",
        {"user": request.user, "form": form},
    )
