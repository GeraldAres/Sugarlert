import os
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .local_dates import manila_local_date, manila_localtime
from .management.commands.seed_demo_user import (
    DEMO_EMAIL,
    DEMO_USERNAME,
    _subtract_months,
)
from .models import FoodEntry, UserProfile
from .services import get_daily_aggregates, get_calendar_day_status


TEST_DEMO_PASSWORD = "SafeTestDemoPassword!743"


class SeedDemoUserCommandTests(TestCase):
    def setUp(self):
        self.User = get_user_model()
        self.other_user = self.User.objects.create_user(username="untouched-user")
        self.other_entry = FoodEntry.objects.create(
            user=self.other_user,
            food_name="Keep this entry",
            meal_type=FoodEntry.MealType.SNACK,
            serving_size=1,
            serving_unit=FoodEntry.ServingUnit.PIECE,
            sugar_g=4,
            eaten_at=timezone.now(),
        )

    def run_seed(self, *args, **kwargs):
        with patch.dict(os.environ, {"DEMO_USER_PASSWORD": TEST_DEMO_PASSWORD}):
            return call_command(
                "seed_demo_user",
                *args,
                confirm=True,
                stdout=StringIO(),
                **kwargs,
            )

    def test_seed_requires_confirmation_and_password_before_creating_user(self):
        output = StringIO()
        with patch.dict(os.environ, {"DEMO_USER_PASSWORD": TEST_DEMO_PASSWORD}):
            with self.assertRaises(CommandError):
                call_command("seed_demo_user", stdout=output)
        self.assertIn("Database engine: sqlite", output.getvalue())
        self.assertIn("Database host: local SQLite", output.getvalue())
        self.assertFalse(self.User.objects.filter(username=DEMO_USERNAME).exists())

        with patch.dict(os.environ, {"DEMO_USER_PASSWORD": ""}):
            with self.assertRaisesMessage(CommandError, "must not be empty"):
                call_command("seed_demo_user", confirm=True, stdout=StringIO())
        self.assertFalse(self.User.objects.filter(username=DEMO_USERNAME).exists())

    def test_seed_creates_complete_account_and_five_months_of_local_data(self):
        self.run_seed()

        user = self.User.objects.get(username=DEMO_USERNAME)
        profile = UserProfile.objects.get(user=user)
        entries = list(FoodEntry.objects.filter(user=user))
        today = manila_local_date()
        start_day = _subtract_months(today, 5)
        local_dates = [manila_local_date(entry.eaten_at) for entry in entries]
        counts_by_day = Counter(local_dates)

        self.assertEqual(user.email, DEMO_EMAIL)
        self.assertTrue(user.check_password(TEST_DEMO_PASSWORD))
        self.assertTrue(profile.onboarding_completed)
        self.assertIsNotNone(profile.consent_accepted_at)
        self.assertEqual(profile.display_name, "Demo User")
        self.assertEqual(profile.daily_sugar_limit_g, 25)
        self.assertEqual(min(local_dates), start_day)
        self.assertEqual(max(local_dates), today)
        self.assertTrue(all(3 <= count <= 6 for count in counts_by_day.values()))
        expected_day_count = (today - start_day).days + 1
        empty_ratio = (expected_day_count - len(counts_by_day)) / expected_day_count
        self.assertGreater(empty_ratio, 0)
        self.assertGreaterEqual(empty_ratio, 0.02)
        self.assertLessEqual(empty_ratio, 0.08)
        self.assertTrue(
            all(
                manila_localtime(entry.eaten_at) <= manila_localtime(timezone.now())
                for entry in entries
            )
        )

        daily = {
            row["day"]: row
            for row in get_daily_aggregates(user, start_day, today)
        }
        statuses = {
            get_calendar_day_status(
                daily[day]["sugar"],
                Decimal("25"),
                daily[day]["entry_count"],
            )[0]
            for day in daily
        }
        statuses.add("no_entries")
        self.assertTrue({"under", "near", "over", "no_entries"}.issubset(statuses))
        first_month = [
            row["sugar"]
            for day, row in daily.items()
            if day < start_day + timedelta(days=30)
        ]
        last_month = [
            row["sugar"]
            for day, row in daily.items()
            if day >= today - timedelta(days=29)
        ]
        self.assertGreater(
            sum(first_month, Decimal("0")) / len(first_month),
            sum(last_month, Decimal("0")) / len(last_month),
        )
        self.assertTrue(FoodEntry.objects.filter(pk=self.other_entry.pk).exists())

    def test_reset_is_deterministic_and_only_replaces_demo_entries(self):
        self.run_seed()
        user = self.User.objects.get(username=DEMO_USERNAME)

        def nutrition_snapshot():
            return list(
                FoodEntry.objects.filter(user=user)
                .order_by("eaten_at", "pk")
                .values_list(
                    "food_name",
                    "meal_type",
                    "serving_size",
                    "sugar_g",
                    "carbs_g",
                    "calories",
                    "notes",
                )
            )

        first_snapshot = nutrition_snapshot()
        with patch.dict(os.environ, {"DEMO_USER_PASSWORD": TEST_DEMO_PASSWORD}):
            with self.assertRaises(CommandError):
                call_command("seed_demo_user", confirm=True, stdout=StringIO())
        self.run_seed(reset=True)

        self.assertEqual(nutrition_snapshot(), first_snapshot)
        self.assertTrue(FoodEntry.objects.filter(pk=self.other_entry.pk).exists())

    def test_remove_requires_confirmation_and_deletes_only_demo_user_data(self):
        self.run_seed()
        user = self.User.objects.get(username=DEMO_USERNAME)

        with self.assertRaises(CommandError):
            call_command("seed_demo_user", remove=True, stdout=StringIO())
        self.assertTrue(self.User.objects.filter(pk=user.pk).exists())

        call_command("seed_demo_user", remove=True, confirm=True, stdout=StringIO())

        self.assertFalse(self.User.objects.filter(username=DEMO_USERNAME).exists())
        self.assertTrue(self.User.objects.filter(pk=self.other_user.pk).exists())
        self.assertTrue(FoodEntry.objects.filter(pk=self.other_entry.pk).exists())

    def test_demo_user_can_render_main_food_and_statistics_pages(self):
        self.run_seed()
        user = self.User.objects.get(username=DEMO_USERNAME)
        self.client.force_login(user)

        for route_name in (
            "home:home",
            "stats:stats",
            "food_log",
            "food_highlights",
        ):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertEqual(response.status_code, 200)
