"""Guruhga ilgari tashlangan rasmlarni "Xotira" qilib qayta yuborish."""

import asyncio
import os
import random
from datetime import datetime, timedelta
from html import escape

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import FSInputFile
from django.db.models import Q

from birthdays.models import GroupPhoto
from bot.services.birthday_notifications import parse_time
from bot.services.dates import TASHKENT_TZ
from bot.services.db import db_call

DEFAULT_TIME = "12:00"
SUNDAY = 6
OLD_AFTER = timedelta(days=30)     # shundan yangi rasm hali "xotira" emas
REPEAT_AFTER = timedelta(days=90)  # bitta rasm shu muddatda qaytarilmaydi
MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"]


@db_call
def save_group_photo(message_id, file_id, author, caption, taken_at):
    GroupPhoto.objects.get_or_create(
        message_id=message_id,
        defaults={"file_id": file_id, "author": author[:150], "caption": caption[:500], "taken_at": taken_at},
    )


@db_call
def get_photo(photo_id):
    return GroupPhoto.objects.filter(id=photo_id, is_hidden=False).first()


@db_call
def pick_photo(now, exclude_id=None):
    """Avval o'tgan yillarning shu kunidagi, keyin hali qaytarilmagan rasmlar."""
    photos = list(
        GroupPhoto.objects.filter(is_hidden=False, taken_at__lte=now - OLD_AFTER)
        .filter(Q(last_shared_at=None) | Q(last_shared_at__lte=now - REPEAT_AFTER))
        .exclude(id=exclude_id)
        .values_list("id", "taken_at", "last_shared_at")
    )
    if not photos:
        return None

    def rank(row):
        _, taken_at, shared = row
        local = taken_at.astimezone(TASHKENT_TZ)
        same_day = (local.month, local.day) == (now.month, now.day)
        return not same_day, shared is not None

    best = min(map(rank, photos))
    return GroupPhoto.objects.get(id=random.choice([row[0] for row in photos if rank(row) == best]))


@db_call
def photo_stats(now):
    photos = GroupPhoto.objects.filter(is_hidden=False)
    return photos.count(), photos.filter(taken_at__lte=now - OLD_AFTER).count()


@db_call
def hide_photo(photo_id):
    GroupPhoto.objects.filter(id=photo_id).update(is_hidden=True)


@db_call
def mark_shared(photo_id, now):
    GroupPhoto.objects.filter(id=photo_id).update(last_shared_at=now)


@db_call
def shared_on(day):
    return GroupPhoto.objects.filter(last_shared_at__date=day).exists()


def memory_text(photo, now):
    taken = photo.taken_at.astimezone(TASHKENT_TZ)
    same_day = (taken.month, taken.day) == (now.month, now.day) and taken.year < now.year
    title = f"ROPPA-ROSA {now.year - taken.year} YIL OLDIN" if same_day else "XOTIRALAR"
    lines = [f"📸 <b>{title}</b>\n", f"🗓 {taken.year}-yil {taken.day}-{MONTHS[taken.month - 1]}"]
    if photo.author:
        lines.append(f"👤 {escape(photo.author)} yuborgan")
    if photo.caption:
        lines.append(f"💬 <i>{escape(photo.caption)}</i>")
    return "\n".join(lines) + "\n\nEslaysizmi? ❤️"


async def send_memory(bot, chat_id, photo, now, keyboard=None):
    source = photo.file_id or FSInputFile(photo.image.path)
    await bot.send_photo(
        chat_id=chat_id, photo=source, caption=memory_text(photo, now), parse_mode="HTML", reply_markup=keyboard)


async def share_if_due(bot, chat_id, now, share_time):
    """Yakshanba kuni bitta xotira yuboradi. Yuborsa True."""
    if now.weekday() != SUNDAY or now.time() < share_time or await shared_on(now.date()):
        return False
    photo = await pick_photo(now)
    if not photo:
        return False
    # Avval belgilaymiz: xato bo'lsa rasm bir hafta kechikadi, lekin guruhga takror ketmaydi
    await mark_shared(photo.id, now)
    try:
        await send_memory(bot, chat_id, photo, now)
    except (TelegramBadRequest, FileNotFoundError) as e:
        print(f"⚠️ Xotira yuborilmadi (rasm {photo.id}): {e}")
        return False
    return True


async def memory_loop(bot):
    try:
        chat_id = int(os.getenv("GROUP_CHAT_ID", ""))
    except ValueError:
        return
    share_time = parse_time(os.getenv("MEMORY_TIME", DEFAULT_TIME), DEFAULT_TIME)
    print(f"📸 Xotiralar: har yakshanba {share_time:%H:%M}")
    while True:
        try:
            await share_if_due(bot, chat_id, datetime.now(TASHKENT_TZ), share_time)
        except Exception as e:
            print("❌ Xotira xatosi:", e)
        await asyncio.sleep(60)
