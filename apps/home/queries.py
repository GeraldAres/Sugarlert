from django.db.models import Avg, OuterRef, Subquery

from .models import FoodEntry

FOOD_LOG_PAGE_SIZE = 25
FOOD_HIGHLIGHTS_PAGE_SIZE = FOOD_LOG_PAGE_SIZE


def food_log_queryset(user):
    return (
        FoodEntry.objects.filter(user=user)
        .select_related("user", "user__profile")
        .only(
            "pk",
            "user_id",
            "food_name",
            "sugar_g",
            "calories",
            "eaten_at",
            "user__id",
            "user__username",
            "user__profile__id",
            "user__profile__user_id",
            "user__profile__display_name",
            "user__profile__daily_sugar_limit_g",
        )
        .order_by("-eaten_at", "-pk")
    )


def food_log_page_queryset(user, page_number):
    start = (page_number - 1) * FOOD_LOG_PAGE_SIZE
    return food_log_queryset(user)[start : start + FOOD_LOG_PAGE_SIZE + 1]


def average_sugar_subquery():
    return (
        FoodEntry.objects.filter(user=OuterRef("user"))
        .values("user")
        .annotate(average_sugar=Avg("sugar_g"))
        .values("average_sugar")
    )


def above_average_queryset(user):
    return (
        FoodEntry.objects.filter(
            user=user,
            sugar_g__gt=Subquery(average_sugar_subquery()),
        )
        .only("pk", "user_id", "food_name", "sugar_g", "eaten_at")
        .order_by("-sugar_g", "-eaten_at", "-pk")
    )


def above_average_page_queryset(user, page_number):
    start = (page_number - 1) * FOOD_HIGHLIGHTS_PAGE_SIZE
    return above_average_queryset(user)[
        start : start + FOOD_HIGHLIGHTS_PAGE_SIZE + 1
    ]
