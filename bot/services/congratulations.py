from bot.services.db import db_call
from birthdays.models import Birthday, Congratulation


@db_call
def add_congratulation(birthday_id, year, telegram_id, full_name):
    """(yangi_mi, jami) qaytaradi; tug'ilgan kun o'chirilgan bo'lsa None."""
    if not Birthday.objects.filter(id=birthday_id).exists():
        return None
    _, created = Congratulation.objects.get_or_create(
        birthday_id=birthday_id, year=year, telegram_id=telegram_id, defaults={"full_name": full_name[:150]},
    )
    return created, Congratulation.objects.filter(birthday_id=birthday_id, year=year).count()


@db_call
def get_congratulators(birthday_id, year):
    return list(
        Congratulation.objects.filter(birthday_id=birthday_id, year=year)
        .order_by("id").values_list("full_name", flat=True)
    )
