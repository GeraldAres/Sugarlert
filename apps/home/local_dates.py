from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone


MANILA_TIMEZONE = ZoneInfo("Asia/Manila")


def manila_local_date(value=None):
    value = value or timezone.now()
    if isinstance(value, datetime):
        if timezone.is_naive(value):
            value = timezone.make_aware(value, MANILA_TIMEZONE)
        return timezone.localtime(value, MANILA_TIMEZONE).date()
    return value


def manila_localtime(value):
    return timezone.localtime(value, MANILA_TIMEZONE)


def manila_day_bounds(day):
    start = timezone.make_aware(datetime.combine(day, time.min), MANILA_TIMEZONE)
    next_day = day + timedelta(days=1)
    end = timezone.make_aware(datetime.combine(next_day, time.min), MANILA_TIMEZONE)
    return start, end


def filter_manila_day(queryset, day):
    start, end = manila_day_bounds(day)
    return queryset.filter(eaten_at__gte=start, eaten_at__lt=end)


def filter_manila_date_range(queryset, start_day, end_day):
    start, _ = manila_day_bounds(start_day)
    _, end = manila_day_bounds(end_day)
    return queryset.filter(eaten_at__gte=start, eaten_at__lt=end)
