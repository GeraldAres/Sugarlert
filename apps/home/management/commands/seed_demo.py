from apps.home.management.commands.seed_demo_user import Command as SeedDemoUserCommand


class Command(SeedDemoUserCommand):
    help = "Deprecated alias for the password-protected seed_demo_user command."
