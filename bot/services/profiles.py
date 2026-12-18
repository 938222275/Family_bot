from django.core.files.base import ContentFile
from django.db import transaction

from birthdays.models import Birthday
from bot.services.birthday_notifications import as_dict
from bot.services.db import db_call
from users.models import FamilyUser


@db_call
def get_my_birthday(telegram_id):
    birthday = Birthday.objects.filter(user__telegram_id=telegram_id, is_active=True).first()
    return as_dict(birthday) if birthday else None


@db_call
def get_unlinked():
    """Hali hech kimning Telegram hisobiga bog'lanmagan tug'ilgan kunlar."""
    return list(
        Birthday.objects.filter(user=None, is_active=True).order_by("full_name").values("id", "full_name"))


@db_call
def get_link_request(telegram_id, birthday_id):
    """(user_id, odam ismi, tug'ilgan kun egasi) yoki band/topilmasa None."""
    user = FamilyUser.objects.filter(telegram_id=telegram_id, is_active=True).first()
    birthday = Birthday.objects.filter(id=birthday_id, user=None, is_active=True).first()
    return (user.id, user.full_name, birthday.full_name) if user and birthday else None


@db_call
def link_birthday(user_id, birthday_id):
    """Bog'laydi va (telegram_id, tug'ilgan kun egasi) qaytaradi; band bo'lsa None."""
    with transaction.atomic():
        user = FamilyUser.objects.filter(id=user_id, is_active=True).first()
        birthday = Birthday.objects.select_for_update().filter(id=birthday_id, user=None, is_active=True).first()
        if not user or not birthday:
            return None
        Birthday.objects.filter(user=user).update(user=None)
        birthday.user = user
        birthday.save(update_fields=["user"])
        return user.telegram_id, birthday.full_name


@db_call
def get_telegram_id(user_id):
    return FamilyUser.objects.filter(id=user_id).values_list("telegram_id", flat=True).first()


@db_call
def change_my_photo(telegram_id, photo_data):
    birthday = Birthday.objects.filter(user__telegram_id=telegram_id, is_active=True).first()
    if not birthday:
        return None
    birthday.photo.save("birthday.jpg", ContentFile(photo_data), save=False)
    birthday.save(update_fields=["photo"])
    return as_dict(birthday)
