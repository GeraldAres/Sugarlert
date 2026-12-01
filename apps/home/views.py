from datetime import datetime
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Sum
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_POST

from .forms import FoodEntryForm
from .local_dates import (
    filter_manila_day,
    manila_local_date,
    manila_localtime,
)
from .models import FoodEntry, UserProfile
from .queries import (
    FOOD_HIGHLIGHTS_PAGE_SIZE,
    FOOD_LOG_PAGE_SIZE,
    above_average_page_queryset,
    food_log_page_queryset,
)
from .services import (
    get_chart_statistics,
    get_daily_sugar_limit,
    get_day_totals,
    get_month_calendar,
)

@login_required(login_url="login:login")
def home_view(request):
    form = FoodEntryForm(request.POST if request.method == "POST" else None)
    open_food_modal = request.GET.get("add_food") == "1"

    if request.method == "POST":
        if form.is_valid():
            food_entry = form.save(commit=False)
            food_entry.user = request.user
            food_entry.save()
            messages.success(request, "Food entry saved.")
            return redirect("home:home")
        open_food_modal = True

    today = manila_local_date()
    today_entries = filter_manila_day(
        FoodEntry.objects.filter(user=request.user),
        today,
    )
    totals = today_entries.aggregate(
        sugar=Sum("sugar_g"),
        carbs=Sum("carbs_g"),
    )
    today_sugar = totals["sugar"] or Decimal("0")
    profile = getattr(request, "user_profile", None)
    if profile is None:
        profile, _ = UserProfile.objects.get_or_create(user=request.user)
    daily_sugar_limit = get_daily_sugar_limit(request.user)
    sugar_progress_percent = min(
        100,
        int(today_sugar * 100 / daily_sugar_limit),
    )
    display_name = (
        profile.display_name
        or request.user.get_full_name()
        or request.user.get_username()
    )

    return render(
        request,
        "home/home.html",
        {
            "user": request.user,
            "display_name": display_name,
            "add_food_form": form,
            "food_entries": today_entries,
            "today_sugar": today_sugar,
            "today_carbs": totals["carbs"] or Decimal("0"),
            "today_food_count": today_entries.count(),
            "daily_sugar_limit": daily_sugar_limit,
            "sugar_progress_percent": sugar_progress_percent,
            "open_food_modal": open_food_modal,
        },
    )


@login_required(login_url="login:login")
def food_log_view(request):
    page_number = _validated_page_number(request.GET.get("page"))
    page_queryset = food_log_page_queryset(request.user, page_number)
    fetched_entries = list(page_queryset)
    has_next = len(fetched_entries) > FOOD_LOG_PAGE_SIZE
    entries = fetched_entries[:FOOD_LOG_PAGE_SIZE]

    for entry in entries:
        profile = getattr(entry.user, "profile", None)
        daily_limit = profile.daily_sugar_limit_g if profile else None
        entry.logged_by = (
            (profile.display_name if profile else "")
            or entry.user.get_username()
        )
        entry.daily_sugar_limit = daily_limit
        entry.limit_percentage = (
            entry.sugar_g * Decimal("100") / Decimal(daily_limit)
            if daily_limit is not None and daily_limit > 0
            else None
        )
        entry.local_eaten_at = manila_localtime(entry.eaten_at)

    context = {
        "entries": entries,
        "page_number": page_number,
        "previous_page": page_number - 1 if page_number > 1 else None,
        "next_page": page_number + 1 if has_next else None,
        "has_entries": bool(entries),
    }
    if settings.DEBUG:
        context["generated_sql"] = str(page_queryset.query)

    return render(request, "home/food_log.html", context)


@login_required(login_url="login:login")
def food_highlights_view(request):
    page_number = _validated_page_number(request.GET.get("page"))
    entries_queryset = above_average_page_queryset(request.user, page_number)
    fetched_entries = list(entries_queryset)
    has_next = len(fetched_entries) > FOOD_HIGHLIGHTS_PAGE_SIZE
    entries = fetched_entries[:FOOD_HIGHLIGHTS_PAGE_SIZE]
    average_sugar = FoodEntry.objects.filter(user=request.user).aggregate(
        average=Avg("sugar_g")
    )["average"]

    if average_sugar is not None:
        for entry in entries:
            entry.grams_over_average = entry.sugar_g - average_sugar
            entry.local_eaten_at = manila_localtime(entry.eaten_at)

    context = {
        "entries": entries,
        "average_sugar": average_sugar,
        "has_entries": average_sugar is not None,
        "page_number": page_number,
        "previous_page": page_number - 1 if page_number > 1 else None,
        "next_page": page_number + 1 if has_next else None,
    }
    if settings.DEBUG:
        context["generated_sql"] = str(entries_queryset.query)

    return render(request, "home/food_highlights.html", context)


@login_required(login_url="login:login")
def stats_view(request):
    month_value = request.GET.get("month")
    if month_value is None:
        selected_month = manila_local_date().replace(day=1)
    else:
        try:
            if len(month_value) != 7 or month_value[4] != "-":
                raise ValueError
            selected_month = datetime.strptime(month_value, "%Y-%m").date()
            if selected_month.strftime("%Y-%m") != month_value:
                raise ValueError
        except ValueError:
            raise Http404("Invalid calendar month.")

    calendar_data = get_month_calendar(
        request.user, selected_month.year, selected_month.month
    )
    return render(
        request,
        "stats/stats.html",
        {
            "calendar": calendar_data,
            "calendar_days": calendar_data["weeks"],
            "has_sugar_limit": calendar_data["sugar_limit"] is not None,
            "today": manila_local_date(),
            "has_entries": FoodEntry.objects.filter(user=request.user).exists(),
            "chart_data_url": reverse("stats:data"),
        },
    )


@login_required(login_url="login:login")
def stats_data(request):
    range_value = request.GET.get("range", "7")
    if range_value not in {"7", "30"}:
        return JsonResponse(
            {"error": "The range must be either 7 or 30 days."}, status=400
        )

    days = int(range_value)
    statistics = get_chart_statistics(request.user, days)
    summary = statistics["summary"]
    highest = summary["highest_sugar_day"]
    return JsonResponse(
        {
            "range": days,
            "dates": [item["date"].isoformat() for item in statistics["daily"]],
            "daily_sugar": [float(item["sugar"]) for item in statistics["daily"]],
            "daily_calories": [float(item["calories"]) for item in statistics["daily"]],
            "sugar_limit_g": (
                float(statistics["sugar_limit"])
                if statistics["sugar_limit"] is not None
                else None
            ),
            "summary": {
                "average_sugar_g": float(summary["average_sugar"]),
                "average_calories": float(summary["average_calories"]),
                "highest_sugar_day": (
                    {
                        "date": highest["date"].isoformat(),
                        "sugar_g": float(highest["sugar"]),
                    }
                    if highest
                    else None
                ),
                "total_entries": summary["total_entries"],
                "days_over_limit": summary["days_over_limit"],
            },
        }
    )


@login_required(login_url="login:login")
def stats_day(request, day):
    selected_day = _validated_day(day)

    entries = filter_manila_day(
        FoodEntry.objects.filter(user=request.user),
        selected_day,
    )
    return render(
        request,
        "stats/day.html",
        {
            "day": selected_day,
            "entries": entries,
            "totals": get_day_totals(request.user, selected_day),
        },
    )


@login_required(login_url="login:login")
@require_POST
def delete_food_entry(request, day, entry_id):
    selected_day = _validated_day(day)

    entry = get_object_or_404(
        filter_manila_day(
            FoodEntry.objects.filter(user=request.user),
            selected_day,
        ),
        pk=entry_id,
    )
    entry.delete()
    messages.success(request, "Food entry deleted.")
    return redirect("stats:day", day=selected_day.isoformat())


def _validated_day(value):
    try:
        selected_day = parse_date(value)
    except ValueError as exc:
        raise Http404("Invalid date.") from exc
    if selected_day is None or selected_day.isoformat() != value:
        raise Http404("Invalid date.")
    return selected_day


def _validated_page_number(value):
    try:
        page_number = int(value or 1)
    except (TypeError, ValueError):
        return 1
    return max(1, page_number)
