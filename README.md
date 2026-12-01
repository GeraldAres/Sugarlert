# SugarLert (Food Logging & Statistics)

SugarLert helps users log food and review daily sugar and calorie intake.

## Setup

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1

pip install -r requirements.txt

$env:USE_SQLITE = "1"
python manage.py migrate
python manage.py seed_demo_user --confirm
python manage.py runserver
```

Then open http://127.0.0.1:8000/ — it redirects to the Login screen.

### Demo account

`seed_demo_user` creates or updates the `userdummy1` account and five months of
deterministic illustrative food history. It asks for a password with hidden
input unless `DEMO_USER_PASSWORD` is set in the environment. The command prints
the database engine and a masked host before requiring `--confirm`; use only a
database you are authorized to modify, and never seed a public/production
database with a weak password. See [docs/DEMO_ACCOUNT.md](docs/DEMO_ACCOUNT.md).

Sign in with username `userdummy1`; its email is `userdummy1@example.com`.
To switch back to Supabase in PowerShell, remove `USE_SQLITE`; verify the
displayed masked database host before confirming any database-changing command.

## Flow

1. `/login/` — enter the email you registered with (used as your username)
   and your password.
2. `/register/` — create an account with your name and email. You are signed
   in and guided through onboarding.
3. `/onboarding/` — complete the consent, health background, goals, and daily
   sugar limit steps. Progress is saved so you can resume later. Doctor details
   are optional.
4. `/home/` — log food and review today's totals. Users complete onboarding
   before reaching the dashboard.
5. `/chat/ailert/` — chat with AI Assistant or use the doctor-message preview;
   the paginated saved AI conversation history remains below the chat.
6. `/profile/` — review or edit your health profile and optional doctor details.
7. `/stats/` — review 7- or 30-day sugar and calorie trends and browse the
   monthly food-log calendar. Select a date to view its entries and daily
   totals; entries can be deleted from the day detail page.
8. `/logout/` — ends the session and returns to `/login/`.

The Statistics screen loads chart data from `/stats/data/` and uses Chart.js
from a CDN. The calendar and day details use the existing `FoodEntry` records.

Daily totals, charts, calendar dates, and food-entry timestamps use
Asia/Manila local time.

## Cache and test configuration

The local-memory cache is the development default. For multi-worker deployments,
set `CACHE_BACKEND=database` and run `python manage.py createcachetable` once on
the intended database. This shared cache backs chat and login rate limits.
The `python manage.py test` command selects isolated in-memory SQLite settings
unless `DJANGO_SETTINGS_MODULE` is explicitly set.

Production must set a strong `SECRET_KEY`, `DEBUG=False`, exact
`ALLOWED_HOSTS`, and HTTPS `CSRF_TRUSTED_ORIGINS`. Secure cookies, HTTPS
redirect, and a short configurable HSTS duration are enabled when debug is off.
The all-public-schema RLS and grant-revocation script is
[docs/supabase_rls_all.sql](docs/supabase_rls_all.sql). Review it before running
it manually in the Supabase SQL Editor; it is not run by Django or these tests.

## Chat preview and AI Assistant

The floating chat widget is shown after sign-in and completed onboarding.
AILert provides the same chat as a full-page interface and retains the
paginated AI history beneath it. Both interfaces share conversations,
preferences, consent, and endpoints. My Doctor is only a local message
preview; no doctor is connected and no reply is sent. AI Assistant requires
`GEMINI_API_KEY` in the ignored `.env` file and sends conversation text to
Google Gemini only after the user accepts the first-use notice. Review
[the chat security and setup guide](docs/CHAT_SECURITY.md) before enabling it
with real health data. The chat migration is generated but must be reviewed
and applied manually; see the guide for the Supabase RLS SQL.

## Notes

- No custom User model — `django.contrib.auth.models.User` is used as-is.
  The registration form's email is stored as both `email` and `username`.
- Health background and onboarding data extend the existing `UserProfile`
  model in `apps.home`; the profile and onboarding screens live in `apps.profile`.
- `forms.py` was added (not in the original file list) to keep validation
  logic — password match check, duplicate-email check — out of `views.py`.
  `base.html` was also added so the three screens share one stylesheet
  instead of repeating `<head>`/CSS in each template.
- A development-only placeholder `SECRET_KEY` is allowed with `DEBUG=True`;
  production refuses to start without a non-placeholder environment value.
