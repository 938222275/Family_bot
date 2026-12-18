from django.core.files.base import ContentFile
from django.db import transaction
from django.db.models import Q

from birthdays.models import Birthday
from bot.services.birthday_notifications import as_dict
from bot.services.dates import celebration_date, today_tashkent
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


def children_query():
    """18 yoshga to'lmagan va o'z Telegrami bog'lanmaganlar."""
    today = today_tashkent()
    return Birthday.objects.filter(
        user=None, is_active=True, birth_date__gt=celebration_date(today, today.year - 18))


@db_call
def get_my_children(telegram_id):
    return list(
        Birthday.objects.filter(guardians__telegram_id=telegram_id, is_active=True)
        .order_by("birth_date").values("id", "full_name"))


@db_call
def get_available_children(telegram_id):
    return list(
        children_query().exclude(guardians__telegram_id=telegram_id).order_by("full_name").values("id", "full_name"))


@db_call
def get_child_request(telegram_id, birthday_id):
    user = FamilyUser.objects.filter(telegram_id=telegram_id, is_active=True).first()
    child = children_query().filter(id=birthday_id).first()
    return (user.id, user.full_name, child.full_name) if user and child else None


@db_call
def link_child(user_id, birthday_id):
    user = FamilyUser.objects.filter(id=user_id, is_active=True).first()
    child = children_query().filter(id=birthday_id).first()
    if not user or not child:
        return None
    child.guardians.add(user)
    return user.telegram_id, child.full_name


def editable(telegram_id):
    """Shu odam rasmini almashtira oladigan tug'ilgan kunlar: o'ziniki, farzandlariniki, adminga hammasi."""
    birthdays = Birthday.objects.filter(is_active=True)
    user = FamilyUser.objects.filter(telegram_id=telegram_id, is_active=True).first()
    if not user:
        return birthdays.none()
    if user.role in ("ADMIN", "SUPER_ADMIN"):
        return birthdays
    return birthdays.filter(Q(user=user) | Q(guardians=user)).distinct()


@db_call
def get_editable(telegram_id, birthday_id):
    birthday = editable(telegram_id).filter(id=birthday_id).first()
    return as_dict(birthday) if birthday else None


@db_call
def get_telegram_id(user_id):
    return FamilyUser.objects.filter(id=user_id).values_list("telegram_id", flat=True).first()


@db_call
def change_photo(telegram_id, birthday_id, photo_data):
    birthday = editable(telegram_id).filter(id=birthday_id).first()
    if not birthday:
        return None
    birthday.photo.save("birthday.jpg", ContentFile(photo_data), save=False)
    birthday.save(update_fields=["photo"])
    return as_dict(birthday)
