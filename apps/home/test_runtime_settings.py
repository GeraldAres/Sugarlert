from django.conf import settings
from django.test import SimpleTestCase


class RuntimeSettingsTests(SimpleTestCase):
    def test_test_database_engine_is_sqlite(self):
        self.assertEqual(
            settings.DATABASES["default"]["ENGINE"],
            "django.db.backends.sqlite3",
        )
