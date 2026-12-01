# Demo account

The `seed_demo_user` command creates or updates the reserved `userdummy1`
account, marks its fictional profile complete, and adds five months of
deterministic food entries. Nutrition values are illustrative placeholders,
not nutritional advice.

## Local presentation setup

For an isolated local demo, select SQLite and migrate it before seeding:

```powershell
$env:USE_SQLITE = "1"
python manage.py migrate
python manage.py seed_demo_user --confirm
```

The command prompts for a password with hidden input. To supply it through the
environment instead, set `DEMO_USER_PASSWORD` privately in the current
PowerShell session before running the seeder. Do not commit the password or
paste it into logs or screenshots.

At login enter:

- Username: `userdummy1`
- Email: `userdummy1@example.com` (stored on the account; login uses the username)
- Password: the private password supplied when seeding

The command requires `--confirm`, prints the active database engine and a
masked host first, and supports `--reset` to replace only this account's food
entries. `--remove --confirm` deletes this account and its related data.

## Authorized Supabase/staging use

Only if you are authorized and have confirmed the intended non-production
database, configure your private `.env` for that database, then run:

```powershell
$secret = Read-Host -AsSecureString "Choose a strong demo password"
$env:DEMO_USER_PASSWORD = [System.Net.NetworkCredential]::new("", $secret).Password
python manage.py seed_demo_user --confirm
Remove-Item Env:DEMO_USER_PASSWORD
```

Verify the masked host printed by the command before confirming. To refresh
only the demo account's food entries, add `--reset`:

```powershell
python manage.py seed_demo_user --reset --confirm
```

Do not create this account on a public or production database, especially with
a weak or reused password. After the presentation, remove it from the same
intended database:

```powershell
python manage.py seed_demo_user --remove --confirm
```
