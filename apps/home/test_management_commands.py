import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import TestCase
from .management.commands.seed_demo_user import DEMO_USERNAME
from .models import FoodEntry, UserProfile


TEST_DEMO_PASSWORD = "SafeTestDemoPassword!743"


class SQLiteManagementCommandTests(TestCase):
    def test_check_db_skips_network_and_checks_sqlite_writability(self):
        output = StringIO()
        with patch(
            "apps.home.management.commands.check_db.socket.getaddrinfo",
            side_effect=AssertionError("SQLite mode must not resolve a hostname."),
        ):
            call_command("check_db", stdout=output)

        self.assertIn("SQLite mode active, skipping network checks.", output.getvalue())
        self.assertIn("SQLite database location is writable:", output.getvalue())

    def test_seed_demo_alias_requires_confirmation_and_secure_password(self):
        with patch.dict(os.environ, {"DEMO_USER_PASSWORD": TEST_DEMO_PASSWORD}):
            with self.assertRaises(CommandError):
                call_command("seed_demo", stdout=StringIO())
            call_command("seed_demo", confirm=True, stdout=StringIO())

        user = get_user_model().objects.get(username=DEMO_USERNAME)
        profile = UserProfile.objects.get(user=user)
        self.assertTrue(profile.onboarding_completed)
        self.assertTrue(user.check_password(TEST_DEMO_PASSWORD))
        self.assertGreater(FoodEntry.objects.filter(user=user).count(), 0)
