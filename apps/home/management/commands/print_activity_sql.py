import re

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from apps.home.queries import above_average_queryset, food_log_page_queryset


class Command(BaseCommand):
    help = "Print the ORM SQL for the food-log JOIN and above-average SUBQUERY."

    def add_arguments(self, parser):
        parser.add_argument("--user-id", type=int, required=True)

    def handle(self, *args, **options):
        user_id = options["user_id"]
        user = get_user_model()(pk=user_id)
        join_queryset = food_log_page_queryset(user, 1)
        subquery_queryset = above_average_queryset(user)

        self.stdout.write(f"User ID parameter: {user_id}")
        self.stdout.write("\nJOIN implementation SQL:")
        self.stdout.write(_readable_sql(join_queryset))
        self.stdout.write("\nSUBQUERY implementation SQL:")
        self.stdout.write(_readable_sql(subquery_queryset))


def _readable_sql(queryset):
    sql = str(queryset.query)
    return re.sub(
        r"\s+(FROM|INNER JOIN|LEFT OUTER JOIN|WHERE|GROUP BY|ORDER BY|LIMIT|OFFSET)\s+",
        lambda match: f"\n{match.group(1)} ",
        sql,
        flags=re.IGNORECASE,
    )
