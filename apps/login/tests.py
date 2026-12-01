from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .forms import RegisterForm


class RegisterPasswordValidationTests(TestCase):
    def test_registration_password_uses_configured_password_validators(self):
        form = RegisterForm(
            {
                "full_name": "Test Member",
                "email": "member@example.test",
                "password": "short",
                "confirm_password": "short",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("password", form.errors)


@override_settings(
    LOGIN_RATE_LIMIT_FAILURES=2,
    LOGIN_RATE_LIMIT_LOCKOUT_SECONDS=900,
)
class LoginThrottlingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user(
            username="login-member@example.test",
            email="login-member@example.test",
            password="SaferPassword123!",
        )
        self.url = reverse("login:login")

    def tearDown(self):
        cache.clear()

    def attempt(self, identifier, password):
        return self.client.post(
            self.url,
            {"identifier": identifier, "password": password},
        )

    def test_username_is_locked_after_configured_failures(self):
        first = self.attempt(self.user.username, "incorrect")
        second = self.attempt(self.user.username, "incorrect")
        locked = self.attempt(self.user.username, "SaferPassword123!")

        self.assertContains(first, "Invalid email/username or password.", status_code=200)
        self.assertContains(second, "Invalid email/username or password.", status_code=200)
        self.assertContains(locked, "Invalid email/username or password.", status_code=200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_ip_limit_applies_across_different_usernames(self):
        self.attempt("first-unknown@example.test", "incorrect")
        self.attempt("second-unknown@example.test", "incorrect")

        locked = self.attempt(self.user.username, "SaferPassword123!")

        self.assertContains(locked, "Invalid email/username or password.", status_code=200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_successful_login_resets_failure_counters(self):
        self.attempt(self.user.username, "incorrect")

        successful = self.attempt(self.user.username, "SaferPassword123!")

        self.assertRedirects(
            successful,
            reverse("onboarding:start"),
            fetch_redirect_response=False,
        )
        self.assertIn("_auth_user_id", self.client.session)
