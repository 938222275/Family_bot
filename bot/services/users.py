import os

from bot.services.db import db_call
from users.models import FamilyUser


def super_admin_id():
    value = os.getenv("SUPER_ADMIN_ID", "").strip()
    return int(value) if value.isdigit() else 0


@db_call
def get_or_create_user(telegram_id, full_name, approved=False):
    """(user, yangi_mi) qaytaradi.

    Yangi odam approved=False bo'lsa, super admin ruxsat bergunicha
    is_active=False bo'lib turadi.
    """
    full_name = full_name[:150]
    is_owner = telegram_id == super_admin_id()
    user, created = FamilyUser.objects.get_or_create(
        telegram_id=telegram_id,
        defaults={"full_name": full_name, "is_active": approved or is_owner},
    )
    changed = []

    if user.full_name != full_name:
        user.full_name = full_name
        changed.append("full_name")

    # .env dagi SUPER_ADMIN_ID egasi avtomatik super admin bo'ladi
    if is_owner and (user.role != "SUPER_ADMIN" or not user.is_active):
        user.role, user.is_active = "SUPER_ADMIN", True
        changed += ["role", "is_active"]

    if changed:
        user.save(update_fields=changed)

    return user, created


@db_call
def is_approved(telegram_id):
    return FamilyUser.objects.filter(telegram_id=telegram_id, is_active=True).exists()


@db_call
def set_user_access(user_id, allowed):
    """Ruxsat beradi yoki bloklaydi. Super adminni bloklab bo'lmaydi."""
    user = FamilyUser.objects.filter(id=user_id).exclude(role="SUPER_ADMIN").first()
    if not user:
        return None
    user.is_active = allowed
    user.save(update_fields=["is_active"])
    return user
