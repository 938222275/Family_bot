from calendar import isleap
from datetime import date, datetime
from zoneinfo import ZoneInfo

from django.db.models import Q

TASHKENT_TZ = ZoneInfo("Asia/Tashkent")


def today_tashkent():
    return datetime.now(TASHKENT_TZ).date()


def celebration_date(birth_date, year):
    """Shu yilda nishonlanadigan sana (29-fevral oddiy yilda 28-fevralga o'tadi)."""
    if birth_date.month == 2 and birth_date.day == 29 and not isleap(year):
        return date(year, 2, 28)
    return birth_date.replace(year=year)


def celebrated_on(day):
    """Berilgan kunda nishonlanadigan tug'ilgan kunlar filtri."""
    query = Q(birth_date__month=day.month, birth_date__day=day.day)
    if day.month == 2 and day.day == 28 and not isleap(day.year):
        query |= Q(birth_date__month=2, birth_date__day=29)
    return query
