from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.home.models import UserProfile


class UserSettingsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="settings-member")
        self.profile = UserProfile.objects.get(user=self.user)
        self.profile.onboarding_completed = True
        self.profile.daily_sugar_limit_g = 37
        self.profile.save(update_fields=("onboarding_completed", "daily_sugar_limit_g"))
        self.client.force_login(self.user)
        self.url = reverse("user_settings:settings")

    def test_settings_displays_and_updates_real_sugar_limit(self):
        response = self.client.get(self.url)

        self.assertContains(response, 'value="37"')
        self.assertContains(response, "Coming soon")
        self.assertNotContains(response, "25g sugar")

        updated = self.client.post(self.url, {"daily_sugar_limit_g": "42"})

        self.assertRedirects(updated, self.url, fetch_redirect_response=False)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.daily_sugar_limit_g, 42)

    def test_settings_rejects_out_of_range_sugar_limit(self):
        response = self.client.post(self.url, {"daily_sugar_limit_g": "501"})

        self.assertEqual(response.status_code, 200)
        self.assertIn("daily_sugar_limit_g", response.context["form"].errors)
        self.profile.refresh_from_db()
        self.assertEqual(self.profile.daily_sugar_limit_g, 37)
