import calendar
import getpass
import os
import random
import sys
from datetime import date, datetime, time
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone

from apps.home.local_dates import MANILA_TIMEZONE, manila_local_date, manila_localtime
from apps.home.models import FoodEntry, UserProfile


DEMO_USERNAME = "userdummy1"
DEMO_EMAIL = "userdummy1@example.com"
DEMO_RANDOM_SEED = 3272026
DEMO_NOTE = "Illustrative demo values only; not nutritional advice."
DEMO_PASSWORD_PLACEHOLDER = "replace-with-a-unique-strong-private-password"
DAY_SLOTS_MINUTES = (7 * 60 + 30, 9 * 60 + 30, 12 * 60 + 30, 15 * 60 + 30, 18 * 60 + 30, 20 * 60 + 30)

# Approximate nutrition values are illustrative demo data, not nutritional advice.
FOODS_BY_MEAL = {
    FoodEntry.MealType.BREAKFAST: (
        ("Pandesal with cheese", 4, 30, 220, FoodEntry.ServingUnit.PIECE),
        ("Champorado", 14, 48, 290, FoodEntry.ServingUnit.CUP),
        ("Sinangag with egg", 2, 45, 390, FoodEntry.ServingUnit.CUP),
        ("Kape with milk", 6, 12, 100, FoodEntry.ServingUnit.CUP),
        ("Oatmeal with banana", 8, 38, 250, FoodEntry.ServingUnit.CUP),
    ),
    FoodEntry.MealType.LUNCH: (
        ("Chicken adobo with rice", 3, 54, 510, FoodEntry.ServingUnit.CUP),
        ("Sinigang na baboy with rice", 4, 58, 560, FoodEntry.ServingUnit.CUP),
        ("Tinola with rice", 2, 50, 470, FoodEntry.ServingUnit.CUP),
        ("Pancit bihon", 5, 48, 430, FoodEntry.ServingUnit.CUP),
        ("Grilled bangus with rice", 2, 52, 490, FoodEntry.ServingUnit.CUP),
    ),
    FoodEntry.MealType.DINNER: (
        ("Pork adobo with rice", 4, 56, 530, FoodEntry.ServingUnit.CUP),
        ("Sinigang na hipon with rice", 3, 53, 480, FoodEntry.ServingUnit.CUP),
        ("Pinakbet with rice", 5, 50, 440, FoodEntry.ServingUnit.CUP),
        ("Chicken inasal with rice", 6, 58, 570, FoodEntry.ServingUnit.CUP),
        ("Ginisang monggo with rice", 3, 49, 420, FoodEntry.ServingUnit.CUP),
    ),
    FoodEntry.MealType.SNACK: (
        ("Halo-halo", 24, 55, 390, FoodEntry.ServingUnit.CUP),
        ("Turon", 16, 42, 250, FoodEntry.ServingUnit.PIECE),
        ("Banana cue", 18, 45, 280, FoodEntry.ServingUnit.PIECE),
        ("Buko juice", 14, 28, 160, FoodEntry.ServingUnit.CUP),
        ("Milk tea", 28, 60, 420, FoodEntry.ServingUnit.CUP),
        ("Boiled saba", 7, 32, 150, FoodEntry.ServingUnit.PIECE),
        ("Piaya", 12, 35, 210, FoodEntry.ServingUnit.PIECE),
    ),
}


class Command(BaseCommand):
    help = "Create or refresh the confirmed userdummy1 demo account and five months of food history."

    def add_arguments(self, parser):
        actions = parser.add_mutually_exclusive_group()
        actions.add_argument(
            "--reset",
            action="store_true",
            help="Replace only userdummy1's food entries.",
        )
        actions.add_argument(
            "--remove",
            action="store_true",
            help="Delete userdummy1 and all data owned by that account.",
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Confirm changes to the database shown by this command.",
        )

    def handle(self, *args, **options):
        engine, masked_host = _database_identity()
        self.stdout.write(f"Database engine: {engine}")
        self.stdout.write(f"Database host: {masked_host}")
        if engine not in {"sqlite", "postgresql"} or masked_host == "unknown":
            raise CommandError("Could not safely identify the active database.")
        if not options["confirm"]:
            raise CommandError("Pass --confirm after verifying the database above.")

        User = get_user_model()
        if options["remove"]:
            deleted_count, _ = User.objects.filter(username=DEMO_USERNAME).delete()
            self.stdout.write(
                self.style.SUCCESS(
                    "Removed userdummy1 and related data."
                    if deleted_count
                    else "userdummy1 does not exist; nothing was removed."
                )
            )
            return

        user = User.objects.filter(username=DEMO_USERNAME).first()
        if (
            user is not None
            and FoodEntry.objects.filter(user=user).exists()
            and not options["reset"]
        ):
            raise CommandError(
                "userdummy1 already has food entries. Pass --reset to replace only that user's entries."
            )

        password = _get_demo_password()
        candidate = user or User(
            username=DEMO_USERNAME,
            email=DEMO_EMAIL,
            first_name="Demo",
            last_name="User",
        )
        try:
            validate_password(password, user=candidate)
        except ValidationError as error:
            raise CommandError(
                "DEMO_USER_PASSWORD does not meet the configured password requirements: "
                + "; ".join(error.messages)
            ) from error

        with transaction.atomic():
            user = user or User(username=DEMO_USERNAME)
            user.email = DEMO_EMAIL
            user.first_name = "Demo"
            user.last_name = "User"
            user.is_active = True
            user.set_password(password)
            user.save()

            profile, _ = UserProfile.objects.get_or_create(user=user)
            _update_demo_profile(profile)
            if options["reset"]:
                FoodEntry.objects.filter(user=user).delete()

            entries = _build_entries(user)
            FoodEntry.objects.bulk_create(entries, batch_size=500)

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo account ready: username={DEMO_USERNAME}, email={DEMO_EMAIL}; "
                f"{len(entries)} food entries created."
            )
        )


def _database_identity():
    settings_dict = connection.settings_dict
    engine = connection.vendor or settings_dict.get("ENGINE", "")
    host = settings_dict.get("HOST")
    if engine == "sqlite":
        masked_host = "local SQLite"
    elif engine == "postgresql" and host:
        parts = str(host).split(".")
        masked_host = "***." + ".".join(parts[-2:]) if len(parts) >= 2 else "***"
    else:
        masked_host = "unknown"
    return engine or "unknown", masked_host


def _get_demo_password():
    password = os.environ.get("DEMO_USER_PASSWORD")
    if password == DEMO_PASSWORD_PLACEHOLDER:
        password = None
    if password is not None:
        if not password:
            raise CommandError("DEMO_USER_PASSWORD must not be empty.")
        return password
    if not sys.stdin.isatty():
        raise CommandError(
            "Set DEMO_USER_PASSWORD or run this command interactively to enter it securely."
        )

    password = getpass.getpass("Demo password (input hidden): ")
    confirmation = getpass.getpass("Confirm demo password: ")
    if not password or password != confirmation:
        raise CommandError("A matching, non-empty demo password is required.")
    return password


def _update_demo_profile(profile):
    today = manila_local_date()
    birth_year = today.year - 32
    birth_day = min(today.day, calendar.monthrange(birth_year, today.month)[1])
    profile.display_name = "Demo User"
    profile.onboarding_completed = True
    profile.onboarding_step = 7
    profile.date_of_birth = date(birth_year, today.month, birth_day)
    profile.sex = UserProfile.Sex.PREFER_NOT_TO_SAY
    profile.height_cm = Decimal("170")
    profile.weight_kg = Decimal("70")
    profile.health_status = UserProfile.HealthStatus.NONE
    profile.year_diagnosed = None
    profile.uses_insulin_or_medication = None
    profile.tracks_blood_glucose = None
    profile.primary_goal = UserProfile.PrimaryGoal.REDUCE_SUGAR
    profile.activity_level = UserProfile.ActivityLevel.MODERATE
    profile.daily_sugar_limit_g = 25
    profile.consent_accepted_at = profile.consent_accepted_at or timezone.now()
    profile.save()


def _build_entries(user):
    today = manila_local_date()
    start_day = _subtract_months(today, 5)
    local_now = manila_localtime(timezone.now())
    day_count = (today - start_day).days + 1
    rng = random.Random(DEMO_RANDOM_SEED)
    entries = []

    for day_index in range(day_count):
        day = start_day.fromordinal(start_day.toordinal() + day_index)
        if rng.random() < 0.05:
            continue

        count = rng.randint(3, 6)
        selected_foods = []
        meal_types = (
            FoodEntry.MealType.BREAKFAST,
            FoodEntry.MealType.LUNCH,
            FoodEntry.MealType.DINNER,
        )
        for index in range(count):
            meal_type = meal_types[index] if index < len(meal_types) else FoodEntry.MealType.SNACK
            food = rng.choice(FOODS_BY_MEAL[meal_type])
            serving_size = Decimal(str(rng.choice((1, 1.0, 1.25, 1.5))))
            selected_foods.append((meal_type, food, serving_size))

        target_sugar = _daily_sugar_target(day, day_index, day_count, rng)
        raw_total = sum(
            (Decimal(food[1]) * serving_size for _, food, serving_size in selected_foods),
            Decimal("0"),
        )
        scale = target_sugar / raw_total
        eaten_times = _eaten_times(day, count, rng, today, local_now)

        for index, (meal_type, food, serving_size) in enumerate(selected_foods):
            name, sugar, carbs, calories, serving_unit = food
            eaten_at = timezone.make_aware(
                datetime.combine(day, eaten_times[index]),
                MANILA_TIMEZONE,
            )
            entries.append(
                FoodEntry(
                    user=user,
                    food_name=name,
                    meal_type=meal_type,
                    serving_size=serving_size,
                    serving_unit=serving_unit,
                    sugar_g=(Decimal(sugar) * serving_size * scale).quantize(
                        Decimal("0.01")
                    ),
                    carbs_g=(Decimal(carbs) * serving_size).quantize(Decimal("0.01")),
                    calories=(Decimal(calories) * serving_size).quantize(
                        Decimal("0.01")
                    ),
                    allergens=[],
                    notes=DEMO_NOTE,
                    eaten_at=eaten_at,
                )
            )
    return entries


def _daily_sugar_target(day, day_index, day_count, rng):
    progress = day_index / max(day_count - 1, 1)
    over_days_per_cycle = max(2, round(7 - 5 * progress))
    cycle_day = day_index % 12
    if cycle_day < over_days_per_cycle:
        lower, upper = 30.0, 42.0
        trend_scale = 1 - 0.15 * progress
    elif cycle_day < over_days_per_cycle + 3:
        lower, upper = 22.0, 24.5
        trend_scale = 1 - 0.08 * progress
    else:
        lower, upper = 12.0, 19.5
        trend_scale = 1 - 0.15 * progress

    sugar = Decimal(str(rng.uniform(lower, upper))) * Decimal(str(trend_scale))
    if day.weekday() >= 5 or day.day in {15, 30}:
        sugar *= Decimal("1.15")
    return sugar.quantize(Decimal("0.01"))


def _eaten_times(day, count, rng, today, local_now):
    slots = sorted(rng.sample(DAY_SLOTS_MINUTES, count))
    if day == today:
        current_minute = local_now.hour * 60 + local_now.minute
        slots = [min(slot, current_minute) for slot in slots]
    return [time(hour=minute // 60, minute=minute % 60) for minute in slots]


def _subtract_months(value, months):
    absolute_month = value.year * 12 + value.month - 1 - months
    year, month_index = divmod(absolute_month, 12)
    month = month_index + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)
