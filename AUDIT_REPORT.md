# SugarLert Read-Only Audit

**Audit date:** 2026-11-23
**Scope:** Django application, migrations, current tracked working tree and Git history, and read-only Supabase metadata checks.
**Overall status: NOT READY for production health-data use; see the remediation update below.**

The findings below record the 2026-11-23 baseline. No `.env` contents or secret values are included.

## Resolved / Remaining (2026-12-01)

### Resolved in the current working tree

- The default `test` command now selects in-memory SQLite unless
  `DJANGO_SETTINGS_MODULE` is explicitly supplied; a test asserts SQLite.
- Production defaults fail closed for missing/placeholder secrets and configure
  secure cookies, HTTPS redirect, configurable HSTS, proxy trust opt-in,
  `nosniff`, frame denial, and `STATIC_ROOT`.
- Home, Statistics, day detail/deletion, Food Log, Highlights, and chat profile
  totals share Asia/Manila date helpers; boundary tests cover 15:59/16:01 UTC.
- Settings edits the persisted profile sugar limit; unsupported reminders and
  visual preferences are labeled “Coming soon”.
- Registration applies Django password validators and signs new accounts in to
  onboarding; login attempts are throttled by username and IP.
- Local-memory and database cache backends are configurable. The database
  backend is shared by chat and login throttles.
- `seed_demo_user` creates deterministic five-month presentation data only
  after database confirmation and password validation; the legacy `seed_demo`
  command is now a guarded alias with no committed demo password.
- AILert now uses the same full-page chat interface and endpoints as the
  floating widget, with the paginated AI archive retained below it.

### Remaining

- Live Supabase RLS/grants were not rechecked or changed. Review and, if
  approved, run `docs/supabase_rls_all.sql` manually; rerun after migrations
  add public tables.
- Set deployment secrets, host/origin values, and trusted-proxy settings for
  the actual host. A `DEBUG=False` deploy check still reports `security.W005`
  and `security.W021`; HSTS subdomains and preload remain off until every
  relevant subdomain is confirmed HTTPS-only.
- Multi-worker deployments must configure `CACHE_BACKEND=database` and create
  the cache table on the intended database. This audit did not create it on
  Supabase.

### Current remediation verification (2026-12-01)

- `python manage.py test`: 93 tests passed using isolated in-memory SQLite.
- `python manage.py check`: passed; `makemigrations --check --dry-run` reported
  no changes.
- `python -m compileall apps config` and `node --check` on all five JavaScript
  files passed.
- `collectstatic` copied 142 files to a temporary directory, which was removed.
- `check --deploy` with an ephemeral, valid-length key reports only
  `security.W005` and `security.W021`; HSTS subdomains and preload remain
  intentionally disabled pending HTTPS confirmation.
- No Supabase SQL, migrations, or cache-table creation was run.

## Executive summary (2026-11-23 baseline)

### Top five risks

1. **Critical — Supabase `public` schema is exposed to Data API roles without RLS.** All 19 public tables inspected have row-level security disabled, there are no policies, and `anon` and `authenticated` have broad table privileges including read and write operations. If the Supabase Data API exposes `public`, health, account, session, and food-entry data can be read or changed through that API.
2. **High — a database credential was committed in historical `.env.example` revisions and was also previously exposed outside the repository.** Three historical commits contain a credential-bearing PostgreSQL URL. The current example file has placeholders and the current working tree scan found no actual credential-pattern values, but history remains. Rotation cannot be inferred merely from successful connectivity.
3. **High — production settings are unsafe by default.** The current resolved configuration has `DEBUG` enabled and a placeholder/insecure secret key. `check --deploy` reports six security warnings, including missing HSTS, HTTPS redirect, and secure cookies.
4. **Medium — login defenses are incomplete.** No login throttling was found, and registration does not invoke Django's configured password validators.
5. **Medium — daily reporting uses UTC, not Philippine local days.** Home's “today” and Stats day bucketing use the configured timezone (`UTC`), which can put Philippine evening entries on a different calendar day than the user expects.

Other improvements are recommended for sensitive-data lifecycle, database-level validation, query/index scaling, migration rollback, static deployment configuration, and the demo-only static credential.

## Findings (2026-11-23 baseline)

| ID | Area | Severity | Evidence | Impact | Recommended fix | Effort |
|---|---|---|---|---|---|---|
| SEC-01 | Supabase RLS / Data API | **Critical** | Read-only catalog query: all 19 `public` tables had `rowsecurity=false`; `pg_policies` returned no rows. `information_schema.role_table_grants` showed `anon` and `authenticated` grants for SELECT, INSERT, UPDATE, DELETE, TRUNCATE, and other privileges, including `user_profile`, `home_foodentry`, `auth_user`, and `django_session`. | If `public` is exposed through Supabase Data API, unauthenticated or API-authenticated callers may access or mutate sensitive health/account/session tables. Django's own user-scoped ORM filters do not protect the separate PostgREST API. RLS does not constrain TRUNCATE, so broad table privileges are additionally unsafe. | Until reviewed, disable Data API exposure for `public`. Otherwise enable RLS on every Django table, remove `anon`/`authenticated` policies and unnecessary grants (especially TRUNCATE, plus default privileges), and verify Security Advisor. Keep database/service-role credentials server-only. | M |
| SEC-02 | Secret / Git history | **High** | Whole-history scan found credential-bearing PostgreSQL URL additions in `.env.example` at commits `ffd79af68ef845d9f4f1b614e18668e21eaa6650`, `85778243b375069873dae140ffb82bda9be5ac61`, and `79934f5dfeeb447593089d16625972077a6fe1f5`. Current `.env.example` uses placeholders; `.env` is ignored and not tracked. No unredacted Supabase URL password, non-placeholder `SECRET_KEY`, or recognized token was found in the current tree; the intentionally public demo credential is tracked separately in OPS-02. | Anyone able to read those commits may have copied the database credential. Removing it from the current file does not revoke it or remove it from history. | Rotate the Supabase database password first, update local `.env` privately, then coordinate a history scrub if the repository is shared/public. Re-scan Git evidence outputs after any history cleanup. Do not paste credentials into issues, chats, logs, or evidence files. | M |
| SEC-03 | Django production settings | **High** | `config/settings.py:13-15`; resolved `DEBUG` is enabled and current `SECRET_KEY` is a placeholder. `check --deploy` reports `security.W009` and `security.W018`. | Public errors may expose technical tracebacks and request/debug context; a known placeholder key undermines signing, sessions, and other Django protections. | Require a newly generated secret from deployment secrets management; make production `DEBUG=False` by default, with local debug opt-in. Confirm exception responses do not reveal internals. | S |
| SEC-04 | HTTPS / cookies / CSRF origins | **High** | `config/settings.py:15, 105-119`; secure cookie, SSL redirect, HSTS, and trusted-origin configuration are not set in project settings. `check --deploy`: `W004`, `W008`, `W012`, `W016`; resolved secure cookie flags are false and HSTS is zero. | Session/CSRF cookies may be sent over insecure transport; requests may remain on HTTP; deployments behind a custom origin may reject legitimate CSRF posts if origins are not configured. | In the production configuration, enforce HTTPS at Django or the trusted reverse proxy, set secure session and CSRF cookies, configure trusted origins for exact HTTPS origins, and roll out HSTS only after HTTPS is fully validated. | S |
| AUTH-01 | Login abuse / password policy | **Medium** | `apps/login/views.py:10-28`; `apps/register/views.py:14-24`; `apps/login/forms.py:1-46`; validators are declared in `config/settings.py:105-110` but registration does not call `validate_password`; no rate limiter/throttle was found. | Automated password guessing is not throttled at the application layer, and registration can accept passwords that do not meet the configured Django validators. | Add a tested authentication rate limit/lockout strategy and call Django password validation from registration. Monitor failures without logging passwords or health data. | M |
| PRIV-01 | Health-data lifecycle / consent record | **Medium** | `UserProfile` fields at `apps/home/models.py:47-99`; consent text at `apps/profile/forms.py:7-10,165`; consent timestamp set at `apps/profile/views.py:68-75`; profile display at `templates/profile/profile.html:48-94`. | Consent is enforced before progressing and its timestamp is recorded, but the accepted notice/version is not retained. No self-service access export, profile/account deletion route, or retention policy was found. This makes privacy operations and proving which notice was accepted harder. | As an engineering follow-up, version the consent notice, provide a documented access/export and deletion path, and define retention/deletion handling for profiles, food logs, backups, and logs. Review these with the organization's privacy owner; this audit makes no legal conclusion. | M |
| DATA-01 | Health-field constraints | **Medium** | Model validators at `apps/home/models.py:50-98`; corresponding form validation at `apps/profile/forms.py:27-165`. `sqlmigrate home 0003` shows DB checks only for nonnegative positive-field values, not the full 50-250 cm, 20-400 kg, 1-500 g, year >=1900, or non-future DOB rules. | Normal ModelForm submissions are validated, but bulk updates, direct ORM saves, imports, and SQL can bypass form/model validators; invalid health values can enter the database. | Add safe database constraints in a new migration where appropriate and retain form validation. Validate legacy rows before applying constraints; do not edit the applied migration. | M |
| FUNC-01 | Philippine day boundaries | **Medium** | `config/settings.py:113-115` sets `TIME_ZONE="UTC"` and `USE_TZ=True`; `apps/home/views.py:39-40` uses `timezone.localdate()`; `apps/home/services.py:30` truncates with the current timezone. | An entry near UTC midnight may appear under a different day than the user's Asia/Manila calendar day; home totals, calendar cells, and daily charts can disagree with local expectations. | Set the intended product timezone to `Asia/Manila` or introduce a deliberate per-user timezone strategy, and test day boundaries around UTC+8 midnight on both SQLite and PostgreSQL. | S |
| PERF-01 | Food-history scaling | **Medium** | `FoodEntry` has a user FK and `eaten_at`, but no composite index at `apps/home/models.py:273-312`; date filtering is at `apps/home/views.py:38-40,155-158` and `apps/home/services.py:24-37`. `stats_day` returns the full day's queryset without pagination at `apps/home/views.py:151-166`. | The user/date filters may become slower as each user's history grows; a high-volume day can render an unbounded list. | Measure representative query plans and add an index appropriate to `(user, eaten_at)` (or another measured plan). Paginate day details if logs can grow substantially. | M |
| DB-01 | Migration reversibility / duration | **Medium** | `apps/home/migrations/0003_userprofile_onboarding.py:8-22,138-139`; `RunPython` has no reverse callable and loops over all users with per-user `get_or_create`. | The migration is irreversible through Django's normal migration reversal. The row-by-row backfill may hold a migration open for a long time on a large user table. Forward changes use renames and safe defaults; no destructive forward operation was found. | Do not edit the already-applied migration. For future data migrations, use a reverse operation where semantically safe and batch/measure large backfills. Confirm backups and a rollback plan before future production schema changes. | M |
| OPS-01 | Static deployment | **Low** | `.gitignore` covers `.env`, SQLite, and virtualenvs but has no `staticfiles/` rule; `config/settings.py:118` defines `STATICFILES_DIRS` but not `STATIC_ROOT`. | A normal production `collectstatic` needs a configured destination; generated output could also be accidentally staged. The audit's temporary-root `collectstatic` succeeded. | Configure a deployment `STATIC_ROOT` and ignore the generated directory, while keeping source assets under `static/`. | S |
| OPS-02 | Demo credential / debug output | **Low** | A static demo password is defined at `apps/home/management/commands/seed_demo.py:13-15`, documented in `README.md:27-32`, and included in the committed `ARES_FINAL_PROJECT/GIT_ALL_COMMITTED_CHANGES.patch`. The command also requires `DEBUG=True` and SQLite at `seed_demo.py:22-25`. `static/js/login/login.js:2` writes a generic load message to the browser console. | The demo credential is intentionally public and local-only, but could be reused or mistaken for a real account credential if demo data is exposed. The console message is unnecessary diagnostic noise. | Keep the demo account confined to ignored local SQLite data and never reuse its credential. Consider generating a local-only password or requiring explicit operator input; remove the console message in a later approved change. | S |
| OPS-03 | External Chart.js dependency | **Low** | `templates/stats/stats.html:153` loads Chart.js from jsDelivr without Subresource Integrity. | A CDN outage prevents charts from rendering, and the browser has no pinned integrity hash to detect a changed asset. | Pin and verify an SRI hash or serve the approved asset locally; retain the chart fetch error state. | S |
| CLEAN-01 | Unused legacy domain models | **Info** | `apps/home/models.py:135-239` includes `NutritionSettings`, `Food`, `ScanRecord`, and `FoodLog`; current Home/Stats paths use `FoodEntry`. Search found no active application use of those older models outside their definitions/migrations/tests. | Multiple food/nutrition representations can confuse future development and leave unused tables in the public schema. | Confirm no external/admin workflow depends on them, then plan a separate deprecation/removal only after data ownership and migration safety are established. | M |

### Health-data inventory and access

- Stored on `UserProfile`: display name, DOB, sex, height, weight, health status, diagnosis year, insulin/medication use, glucose tracking, goal, activity level, sugar limit, doctor name/clinic/contact, consent timestamp, and onboarding state (`apps/home/models.py:47-99`).
- Displayed in authenticated onboarding/review and profile pages (`templates/profile/onboarding.html:35-91`, `templates/profile/profile.html:48-94`). BMI is derived from height and weight.
- Stats JSON is based on the authenticated user's food entries and returns daily sugar/calories and summary values; it does not return doctor or diagnosis fields (`apps/home/views.py:110-148`).
- No `mark_safe`, `|safe`, `csrf_exempt`, raw SQL in application data views, `.extra()`, or health-value logging was found. The `check_db` diagnostic command uses only `SELECT 1`. Django template autoescaping is used; chart code writes text with `textContent` (`static/js/stats/stats.js:16-44`).
- Profile data is not registered in the Django admin (`apps/home/admin.py:1-3`). It is accessible to the Django server-side database role; Supabase Data API risk is covered by SEC-01.
- Onboarding consent is required server-side and `consent_accepted_at` is set before step 2 (`apps/profile/forms.py:165`, `apps/profile/views.py:68-75`). Values are submitted in POST forms; the step number is the onboarding query parameter, not health data.
- The current user-facing profile has no self-service delete/export workflow. Retention and deletion for database backups and operational logs need an owner decision.

### Supabase RLS verification and owner checks

The audit ran read-only catalog queries against the connected Supabase database. The observed RLS result was **19/19 public tables disabled**, no policies, and explicit broad grants to both `anon` and `authenticated`. The affected list was:

`auth_group`, `auth_group_permissions`, `auth_permission`, `auth_user`, `auth_user_groups`, `auth_user_user_permissions`, `django_admin_log`, `django_content_type`, `django_migrations`, `django_session`, `educational_article`, `food`, `food_log`, `home_foodentry`, `notification`, `nutrition_settings`, `pharmacy`, `scan_record`, `user_profile`.

The Data API's enabled/exposed-schema setting is a project configuration and was not inferred from PostgreSQL metadata. Verify it in the Supabase Dashboard:

1. Open **Security Advisor** and review all API/RLS exposure findings.
2. In **Table Editor**, inspect RLS status for every table listed above, especially `user_profile`, `home_foodentry`, `auth_user`, and `django_session`.
3. In **Project Settings → API / Data API**, confirm whether `public` is an exposed schema. Disable its exposure until grants and policies are intentionally designed.
4. Keep secret/service-role keys out of browser code and public environment variables.

Read-only SQL for the owner to rerun in the Supabase SQL Editor:

```sql
SELECT schemaname, tablename, rowsecurity, forcerowsecurity
FROM pg_tables
WHERE schemaname = 'public'
ORDER BY tablename;

SELECT schemaname, tablename, policyname, roles, cmd
FROM pg_policies
WHERE schemaname = 'public'
ORDER BY tablename, policyname;

SELECT table_name, grantee, privilege_type
FROM information_schema.role_table_grants
WHERE table_schema = 'public'
  AND grantee IN ('anon', 'authenticated')
ORDER BY table_name, grantee, privilege_type;
```

These are inspection queries only. No RLS, grants, or Supabase API settings were changed.

## Database, migration, and configuration results

- Django selected `django.db.backends.postgresql`; `USE_SQLITE=0`. The configured endpoint was verified as a Supabase Session pooler host, port `5432`, with a `postgres.<masked-project-ref>` username format.
- `check_db`: **passed** DNS resolution, TCP connect, and `SELECT 1`. Output is masked; no credentials or project reference are recorded here.
- Connection options: `connect_timeout=10`, `sslmode=require`, `CONN_HEALTH_CHECKS=True`, `CONN_MAX_AGE=600`. Transaction-pooler-only settings were not enabled. The SQLite runtime check confirmed SQLite selection omits PostgreSQL-only connection options. Missing `DATABASE_URL` raises an error rather than falling back.
- `makemigrations --check --dry-run`: **No changes detected**.
- `migrate --plan`: **No planned migration operations** (read-only; no migration was applied by this audit).
- `showmigrations`: all listed migrations are `[X]`, including `home.0001_initial`, `home.0002_foodentry`, and `home.0003_userprofile_onboarding`.
- Required tables `home_foodentry` and `user_profile` exist. Read-only counts: 3 users, 3 profiles, 0 users without profiles; all 3 current profiles have `onboarding_completed=False`. This confirms current coverage/status, while the migration code is the evidence for the backfill behavior.
- `sqlmigrate home 0003` showed field renames, nullable/added fields with safe defaults, and a Python backfill. No forward field deletion was found. Django marks the migration irreversible because its `RunPython` operation has no reverse callable.
- Current `.env.example` contains placeholders only. `.env` is not tracked and is ignored; the local `SECRET_KEY` was classified as a placeholder without printing its value. Git history still contains the historical credential-bearing example revisions listed in SEC-02.
- `.gitignore` covers `.env`, `db.sqlite3`, SQLite journals, `venv`, and Python cache. It does **not** cover `staticfiles/`.

## Django security checks

`python manage.py check` reported no issues. `python manage.py check --deploy` reported six warnings:

| Check | Meaning | Recommendation |
|---|---|---|
| `security.W004` | HSTS duration not configured | Configure after confirming all traffic is HTTPS; roll out carefully. |
| `security.W008` | HTTPS redirect not enabled | Enforce HTTPS in Django or a trusted reverse proxy. |
| `security.W009` | Secret key is insecure/placeholder | Replace with a strong deployment secret; do not store it in Git. |
| `security.W012` | Session cookie is not secure-only | Enable secure session cookies in production. |
| `security.W016` | CSRF cookie is not secure-only | Enable secure CSRF cookies in production. |
| `security.W018` | `DEBUG` is enabled | Production must set `DEBUG=False`. |

These are production blockers, not changes made by the audit. `ALLOWED_HOSTS` is environment-driven. `CSRF_TRUSTED_ORIGINS` is not explicitly configured in this project; set exact HTTPS origins if the deployed proxy/domain requires them. No custom session expiry or login throttling was found.

## Functional correctness and performance

- Named URLs used by templates/views were reversed successfully for login/logout/register, home, Stats/data/day/delete, onboarding, profile/edit, and settings. Existing tests cover registration to onboarding, incomplete-user redirects, completed-user access, and onboarding-to-profile redirect; no redirect loop was observed.
- Middleware excludes onboarding, login, logout, register, static, media, and admin (`apps/profile/middleware.py:22-34`). Authenticated incomplete users are redirected to onboarding; completed users continue normally.
- Private Home, Stats, and Profile views require authentication. Food and profile querysets are scoped to `request.user`; delete checks entry ID, owner, and day (`apps/home/views.py:24-40,151-181`, `apps/profile/views.py:47-163`). Delete/logout are POST-only and forms include CSRF; the CSRF-enforced end-to-end test passes.
- Empty Home aggregates use `or Decimal("0")`; Stats range accepts only 7 or 30 and returns 400 for other values; invalid days/months return 404. Calendar year-boundary behavior is tested.
- Aggregation uses ORM `TruncDate`, `Sum`, and `Count`, scoped by user (`apps/home/services.py:24-37`). Range calculations fill only 7/30 chart buckets and month calendar cells.
- Health form validation covers future DOB, height/weight limits, diagnosis-year ordering/range, required consent, and sugar-limit range in code. Tests explicitly cover future DOB, impossible height/weight, and missing consent; see test gaps below.
- Django template autoescaping is retained, no unsafe template filters were found. Profile fields are rendered only to the authenticated user. CSS includes reduced-motion support (`static/css/profile/profile.css:522`).
- Day-detail entries are not paginated. `FoodEntry.user` receives Django's FK index, but there is no composite `(user, eaten_at)` index; performance should be measured before history grows.
- No npm/Tailwind/package build configuration was found. Chart.js is loaded from a CDN. `collectstatic` into a temporary `STATIC_ROOT` succeeded and copied 138 files.
- `compileall apps config` succeeded. No TODO/FIXME markers were found. A generic login-page `console.log` remains. Several older model representations appear unused; see CLEAN-01.

## Test results and coverage

`USE_SQLITE=1 python manage.py test`: **39 tests passed, 0 failed, 0 skipped**. Tests used Django's isolated SQLite test database; no test ran against live Supabase data.

| Critical path | Coverage |
|---|---|
| Registration → onboarding | Covered, including CSRF-enforced end-to-end journey. |
| Onboarding consent, future DOB, height/weight | Covered. |
| Health-year and sugar-limit invalid values | Form validation exists; explicit boundary/rejection regression tests are missing. |
| Doctor step optional | Skip-and-finish covered. |
| Resume progress | Covered after logout/login. |
| Completed user reaches Home; incomplete-user redirect | Covered. |
| Home empty and populated totals | Covered. |
| Stats ORM aggregation and per-user isolation | Covered. |
| Invalid Stats date/month/range | Covered (404/400). |
| Month navigation across year boundary | Covered. |
| Profile age/BMI with missing values | Covered. |
| Login-required redirects | Covered for primary private views; not every private route individually. |
| RLS/Data API behavior | Not covered by Django tests; requires owner-side policy/API verification and follow-up security tests. |
| Migration backfill / rollback behavior | Current database counts and migration code inspected; no committed dedicated migration reversal/backfill regression test. |

## Manual steps for the owner (priority order)

1. **Rotate the Supabase database password immediately.** It was previously exposed in repository history and outside the repository. Update local `.env` without sharing it, then rerun the masked `python manage.py check_db`.
2. **Resolve SEC-01 before exposing the app or Data API.** Check Security Advisor, Table Editor RLS, and Data API exposed schemas using the SQL above. Disable exposure or apply an approved least-privilege RLS/grant design. Do not use a client-visible service-role key.
3. **Replace the Django `SECRET_KEY` placeholder** with a generated deployment secret; set production `DEBUG=False` and production `ALLOWED_HOSTS`.
4. **Configure HTTPS, secure cookies, HSTS, and exact CSRF trusted origins** at Django/proxy/deployment level; rerun `check --deploy`.
5. **Coordinate a Git history scrub** for the three `.env.example` commits after credential rotation if the repository was accessible to others. History rewriting was not performed.
6. **Set privacy operations** for access/export, deletion, retention, and consent-version records with the project owner. Review obligations with qualified Philippine privacy counsel; this report is not a legal determination.
7. **Review remaining engineering work:** safe database constraints/indexes,
   migration rollback coverage, and static deployment behavior. The prior
   password validation, login throttling, Manila timezone, and static-root
   findings are addressed in the current working tree.

## Proposed fix plan (2026-11-23 baseline; superseded in part by remediation)

1. `fix(security): restrict Supabase Data API access to Django tables` — choose schema exposure and least-privilege RLS/grant design; verify through catalog queries and API tests.
2. `fix(security): secure production Django settings` — production-safe defaults, secret loading, HTTPS/cookie/CSRF/HSTS settings, registration password validation, and login throttling.
3. `fix(privacy): add health data access and deletion controls` — consent versioning and documented access/export/deletion/retention workflow.
4. `fix(db): enforce health constraints and index food history` — add safe, reversible constraints/indexes in new migrations after checking existing rows and query plans.
5. `fix(stats): use the intended Philippine day boundary` — set/define timezone behavior and add boundary tests.
6. `test(security): cover RLS and remaining validation boundaries` — add explicit health-field edge cases and owner-verified API access regression checks.
7. `chore(deploy): configure static output and remove debug noise` — add `STATIC_ROOT`, ignore generated static output, and remove unnecessary console logging.

The authentication, production-settings, and Manila-timezone work from item 2
and item 5 was implemented locally. The remaining items still require the
owner-side decisions and verification described above.
