from datetime import datetime, timedelta, timezone as datetime_timezone
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.urls import resolve, reverse
from django.utils import timezone

from .models import FoodEntry, UserProfile
from .queries import (
    above_average_queryset,
    food_log_page_queryset,
)
from .views import food_log_view


class ActivityQueryTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username="activity-owner")
        self.other_user = user_model.objects.create_user(username="other-activity-owner")
        UserProfile.objects.filter(user__in=(self.user, self.other_user)).update(
            onboarding_completed=True
        )
        self.profile = UserProfile.objects.get(user=self.user)
        self.profile.display_name = "Activity Member"
        self.profile.daily_sugar_limit_g = 25
        self.profile.save(update_fields=("display_name", "daily_sugar_limit_g"))

    def create_entry(self, user, name, sugar, eaten_at=None, calories=100):
        return FoodEntry.objects.create(
            user=user,
            food_name=name,
            meal_type=FoodEntry.MealType.SNACK,
            serving_size=1,
            serving_unit=FoodEntry.ServingUnit.PIECE,
            sugar_g=sugar,
            calories=calories,
            eaten_at=eaten_at or timezone.now(),
        )

    def test_both_activity_pages_require_login(self):
        for route_name in ("food_log", "food_highlights"):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))

                self.assertRedirects(
                    response,
                    f"{reverse('login:login')}?next={reverse(route_name)}",
                )

    def test_food_log_page_query_joins_user_and_profile_without_n_plus_one(self):
        self.create_entry(self.user, "My logged food", "8")
        self.create_entry(self.other_user, "Private other food", "99")
        queryset = food_log_page_queryset(self.user, 1)

        with self.assertNumQueries(1):
            entries = list(queryset)
            row_values = [
                (
                    entry.food_name,
                    entry.user.username,
                    entry.user.profile.display_name,
                    entry.user.profile.daily_sugar_limit_g,
                )
                for entry in entries
            ]

        self.assertEqual(
            row_values,
            [("My logged food", "activity-owner", "Activity Member", 25)],
        )
        sql = str(queryset.query).upper()
        self.assertIn("JOIN", sql)
        self.assertIn("AUTH_USER", sql)
        self.assertIn("USER_PROFILE", sql)

    def test_food_log_is_newest_first_and_has_25_rows_per_page(self):
        base_time = timezone.now()
        for index in range(27):
            self.create_entry(
                self.user,
                f"Food {index}",
                index,
                eaten_at=base_time + timedelta(minutes=index),
            )
        self.client.force_login(self.user)

        first_page = self.client.get(reverse("food_log"))
        second_page = self.client.get(reverse("food_log"), {"page": 2})

        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(len(first_page.context["entries"]), 25)
        self.assertEqual(first_page.context["entries"][0].food_name, "Food 26")
        self.assertEqual(first_page.context["entries"][-1].food_name, "Food 2")
        self.assertEqual(first_page.context["next_page"], 2)
        self.assertEqual(len(second_page.context["entries"]), 2)
        self.assertEqual(second_page.context["entries"][0].food_name, "Food 1")
        self.assertIsNone(second_page.context["next_page"])

    def test_food_log_handles_missing_profile_and_zero_limit(self):
        self.create_entry(self.user, "No profile row", "5")
        self.profile.delete()
        request = RequestFactory().get(reverse("food_log"))
        request.user = self.user
        request.session = {}
        request._messages = FallbackStorage(request)
        request.resolver_match = resolve(request.path)

        response = food_log_view(request)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.user.username)
        self.assertContains(response, "Not set")

        UserProfile.objects.create(
            user=self.user,
            onboarding_completed=True,
            daily_sugar_limit_g=0,
        )
        self.client.force_login(self.user)
        response = self.client.get(reverse("food_log"))

        self.assertContains(response, "—")

    def test_food_log_displays_manila_local_time(self):
        eaten_at = datetime(2026, 1, 1, 16, 30, tzinfo=datetime_timezone.utc)
        self.create_entry(self.user, "Evening meal", "4", eaten_at=eaten_at)
        self.client.force_login(self.user)

        response = self.client.get(reverse("food_log"))

        self.assertEqual(
            response.context["entries"][0].local_eaten_at.strftime("%Y-%m-%d %H:%M"),
            "2026-01-02 00:30",
        )

    def test_above_average_subquery_is_scoped_and_returns_only_above_average(self):
        self.create_entry(self.user, "Low", "1")
        self.create_entry(self.user, "Near", "3")
        self.create_entry(self.user, "Above one", "5")
        self.create_entry(self.user, "Above two", "7")
        self.create_entry(self.other_user, "Other user's high entry", "100")
        self.client.force_login(self.user)

        response = self.client.get(reverse("food_highlights"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["average_sugar"], Decimal("4"))
        self.assertEqual(
            [entry.food_name for entry in response.context["entries"]],
            ["Above two", "Above one"],
        )
        self.assertEqual(
            [entry.grams_over_average for entry in response.context["entries"]],
            [Decimal("3"), Decimal("1")],
        )
        self.assertNotContains(response, "Other user")

    def test_above_average_entries_are_paginated_25_per_page(self):
        base_time = timezone.now()
        self.create_entry(self.user, "Below average", "1", eaten_at=base_time)
        for index in range(27):
            self.create_entry(
                self.user,
                f"Above {index}",
                "10",
                eaten_at=base_time + timedelta(minutes=index + 1),
            )
        self.client.force_login(self.user)

        first_page = self.client.get(reverse("food_highlights"))
        second_page = self.client.get(reverse("food_highlights"), {"page": 2})

        self.assertEqual(len(first_page.context["entries"]), 25)
        self.assertEqual(first_page.context["page_number"], 1)
        self.assertIsNone(first_page.context["previous_page"])
        self.assertEqual(first_page.context["next_page"], 2)
        self.assertContains(first_page, "Next page")
        self.assertEqual(len(second_page.context["entries"]), 2)
        self.assertEqual(second_page.context["page_number"], 2)
        self.assertEqual(second_page.context["previous_page"], 1)
        self.assertIsNone(second_page.context["next_page"])
        self.assertContains(second_page, "Previous page")
        self.assertEqual(
            [entry.food_name for entry in second_page.context["entries"]],
            ["Above 1", "Above 0"],
        )

    def test_above_average_sql_has_nested_average_select_in_where(self):
        sql = str(above_average_queryset(self.user).query)

        self.assertRegex(sql.upper(), r">\s*\(SELECT[\s\S]*AVG\(")
        self.assertIn("GROUP BY", sql.upper())

    def test_print_activity_sql_emits_queries_without_fetching_rows(self):
        self.create_entry(self.user, "Must not print row data", "6")
        output = StringIO()

        with self.assertNumQueries(0):
            call_command(
                "print_activity_sql",
                "--user-id",
                str(self.user.pk),
                stdout=output,
            )

        sql_output = output.getvalue().upper()
        self.assertIn("JOIN IMPLEMENTATION SQL", sql_output)
        self.assertIn("INNER JOIN", sql_output)
        self.assertIn("SUBQUERY IMPLEMENTATION SQL", sql_output)
        self.assertIn("AVG(", sql_output)
        self.assertNotIn("MUST NOT PRINT ROW DATA", sql_output)

    def test_above_average_handles_no_entries_and_no_rows_above_average(self):
        self.client.force_login(self.user)

        no_entries = self.client.get(reverse("food_highlights"))
        self.assertIsNone(no_entries.context["average_sugar"])
        self.assertContains(no_entries, "No entries to compare yet")

        self.create_entry(self.user, "Equal one", "4")
        self.create_entry(self.user, "Equal two", "4")
        no_highlights = self.client.get(reverse("food_highlights"))
        self.assertEqual(no_highlights.context["average_sugar"], Decimal("4"))
        self.assertEqual(no_highlights.context["entries"], [])
        self.assertContains(no_highlights, "No entries above average")

    @override_settings(DEBUG=False)
    def test_generated_sql_panels_are_hidden_when_debug_is_false(self):
        self.client.force_login(self.user)

        for route_name in ("food_log", "food_highlights"):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertNotContains(response, "SQL generated by Django ORM")
                self.assertNotIn("generated_sql", response.context)

    @override_settings(DEBUG=True)
    def test_generated_sql_panels_are_shown_when_debug_is_true(self):
        self.create_entry(self.user, "SQL panel sample", "5")
        self.client.force_login(self.user)

        for route_name in ("food_log", "food_highlights"):
            with self.subTest(route_name=route_name):
                response = self.client.get(reverse(route_name))
                self.assertContains(response, "SQL generated by Django ORM")
                expected_sql = "JOIN" if route_name == "food_log" else "SELECT"
                self.assertIn(expected_sql, response.context["generated_sql"].upper())

