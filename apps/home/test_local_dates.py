from datetime import date, datetime, timezone as datetime_timezone
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .local_dates import manila_local_date, manila_localtime
from .models import FoodEntry, UserProfile


class ManilaLocalDateTests(TestCase):
    local_day = date(2026, 3, 4)
    next_local_day = date(2026, 3, 5)

    def setUp(self):
        self.user = get_user_model().objects.create_user(username="manila-date-member")
        self.profile = UserProfile.objects.get(user=self.user)
        self.profile.onboarding_completed = True
        self.profile.daily_sugar_limit_g = 10
        self.profile.save(update_fields=("onboarding_completed", "daily_sugar_limit_g"))
        self.client.force_login(self.user)
        self.before_midnight = self.create_entry(
            "Before Manila midnight",
            2,
            datetime(2026, 3, 4, 15, 59, tzinfo=datetime_timezone.utc),
        )
        self.after_midnight = self.create_entry(
            "After Manila midnight",
            8,
            datetime(2026, 3, 4, 16, 1, tzinfo=datetime_timezone.utc),
        )

    def create_entry(self, name, sugar, eaten_at):
        return FoodEntry.objects.create(
            user=self.user,
            food_name=name,
            meal_type=FoodEntry.MealType.SNACK,
            serving_size=1,
            serving_unit=FoodEntry.ServingUnit.PIECE,
            sugar_g=sugar,
            carbs_g=10,
            calories=100,
            eaten_at=eaten_at,
        )

    def test_timezone_helper_assigns_both_sides_of_manila_midnight(self):
        self.assertEqual(manila_local_date(self.before_midnight.eaten_at), self.local_day)
        self.assertEqual(manila_local_date(self.after_midnight.eaten_at), self.next_local_day)
        self.assertEqual(
            manila_localtime(self.before_midnight.eaten_at).strftime("%Y-%m-%d %H:%M"),
            "2026-03-04 23:59",
        )
        self.assertEqual(
            manila_localtime(self.after_midnight.eaten_at).strftime("%Y-%m-%d %H:%M"),
            "2026-03-05 00:01",
        )

    def test_home_and_food_history_use_manila_local_dates(self):
        with patch("apps.home.views.manila_local_date", return_value=self.local_day):
            home = self.client.get(reverse("home:home"))
        self.assertEqual(home.context["today_sugar"], Decimal("2"))
        self.assertEqual(home.context["today_food_count"], 1)

        food_log = self.client.get(reverse("food_log"))
        logged_by_day = {
            entry.food_name: entry.local_eaten_at.date()
            for entry in food_log.context["entries"]
        }
        self.assertEqual(logged_by_day["Before Manila midnight"], self.local_day)
        self.assertEqual(logged_by_day["After Manila midnight"], self.next_local_day)

    def test_statistics_calendar_chart_and_day_detail_share_local_boundaries(self):
        with patch(
            "apps.home.services.manila_local_date",
            return_value=self.next_local_day,
        ):
            chart_response = self.client.get(
                reverse("stats:data"),
                {"range": "7"},
            )
        self.assertEqual(chart_response.status_code, 200)
        chart = chart_response.json()
        date_indexes = {value: index for index, value in enumerate(chart["dates"])}
        self.assertEqual(
            chart["daily_sugar"][date_indexes[self.local_day.isoformat()]],
            2.0,
        )
        self.assertEqual(
            chart["daily_sugar"][date_indexes[self.next_local_day.isoformat()]],
            8.0,
        )
        self.assertEqual(
            chart["summary"]["highest_sugar_day"]["date"],
            self.next_local_day.isoformat(),
        )

        calendar_response = self.client.get(
            reverse("stats:stats"),
            {"month": "2026-03"},
        )
        self.assertEqual(calendar_response.status_code, 200)
        calendar = calendar_response.context["calendar"]
        cells = {
            cell["date"]: cell
            for week in calendar["weeks"]
            for cell in week
            if cell is not None
        }
        self.assertEqual(cells[self.local_day]["sugar"], Decimal("2"))
        self.assertEqual(cells[self.next_local_day]["sugar"], Decimal("8"))

        before_midnight = self.client.get(
            reverse("stats:day", kwargs={"day": self.local_day.isoformat()})
        )
        after_midnight = self.client.get(
            reverse("stats:day", kwargs={"day": self.next_local_day.isoformat()})
        )
        self.assertContains(before_midnight, self.before_midnight.food_name)
        self.assertNotContains(before_midnight, self.after_midnight.food_name)
        self.assertContains(after_midnight, self.after_midnight.food_name)
        self.assertNotContains(after_midnight, self.before_midnight.food_name)

    def test_delete_day_guard_uses_the_same_manila_boundary(self):
        wrong_day_url = reverse(
            "stats:delete_entry",
            kwargs={"day": self.local_day.isoformat(), "entry_id": self.after_midnight.pk},
        )
        correct_day_url = reverse(
            "stats:delete_entry",
            kwargs={
                "day": self.next_local_day.isoformat(),
                "entry_id": self.after_midnight.pk,
            },
        )

        self.assertEqual(self.client.post(wrong_day_url).status_code, 404)
        self.assertTrue(FoodEntry.objects.filter(pk=self.after_midnight.pk).exists())
        self.assertEqual(self.client.post(correct_day_url).status_code, 302)
        self.assertFalse(FoodEntry.objects.filter(pk=self.after_midnight.pk).exists())

    def test_highlights_displays_manila_local_time(self):
        response = self.client.get(reverse("food_highlights"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["entries"]), 1)
        highlighted = response.context["entries"][0]
        self.assertEqual(highlighted.food_name, self.after_midnight.food_name)
        self.assertEqual(highlighted.local_eaten_at.date(), self.next_local_day)
