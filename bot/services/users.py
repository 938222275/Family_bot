import os

from bot.services.db import db_call
from users.models import FamilyUser


@db_call
def get_or_create_user(telegram_id, full_name):
    full_name = full_name[:150]
    user, created = FamilyUser.objects.get_or_create(telegram_id=telegram_id, defaults={"full_name": full_name,})
    changed = []

    if user.full_name != full_name:
        user.full_name = full_name
        changed.append("full_name")

    # .env dagi SUPER_ADMIN_ID egasi avtomatik super admin bo'ladi
    if str(telegram_id) == os.getenv("SUPER_ADMIN_ID", "").strip() and user.role != "SUPER_ADMIN":
        user.role = "SUPER_ADMIN"
        changed.append("role")

    if changed:
        user.save(update_fields=changed)

    return user
