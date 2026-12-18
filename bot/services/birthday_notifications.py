import asyncio
import os
from datetime import datetime, time, timedelta

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import BufferedInputFile, FSInputFile

from birthdays.models import Birthday
from bot.keyboards.main import congratulate_keyboard
from bot.services.card import render_card
from bot.services.dates import TASHKENT_TZ, celebrated_on
from bot.services.db import db_call
from bot.services.greetings import greeting_text, reminder_text, turning_age

DEFAULT_GREETING_TIME = "06:00"
DEFAULT_REMINDER_TIME = "20:00"
CHECK_INTERVAL = 20
RETRY_INTERVAL = 300

# Xabar ketib, bazaga yozishda xato bo'lsa, qayta yuborilmasligi uchun
_sent = set()

# ==========================================
# DATABASE
# ==========================================

def as_dict(birthday):
    return {
        "id": birthday.id,
        "full_name": birthday.full_name,
        "birth_date": birthday.birth_date,
        "photo": birthday.photo.path if birthday.photo and os.path.exists(birthday.photo.path) else None,
    }


@db_call
def get_birthday(birthday_id):
    birthday = Birthday.objects.filter(id=birthday_id, is_active=True).first()
    return as_dict(birthday) if birthday else None


@db_call
def get_pending(day, year_field):
    """Shu kuni nishonlanadigan va hali xabar yuborilmagan tug'ilgan kunlar."""
    birthdays = Birthday.objects.filter(celebrated_on(day), is_active=True).order_by("id")
    return [
        as_dict(birthday)
        for birthday in birthdays
        if getattr(birthday, year_field) != day.year
    ]


@db_call
def mark_sent(birthday_id, year_field, year):
    Birthday.objects.filter(id=birthday_id).update(**{year_field: year})

# ==========================================
# SEND
# ==========================================

async def send_card(bot, chat_id, birthday, year, keyboard=None):
    """Animatsion tabrik; bo'lmasa oddiy rasm; u ham bo'lmasa matn."""
    text = greeting_text(birthday, year)
    common = {"chat_id": chat_id, "parse_mode": "HTML", "reply_markup": keyboard}
    video = None
    try:
        video = await asyncio.to_thread(
            render_card, birthday["full_name"], birthday["photo"], turning_age(birthday, year), birthday["id"] + year,
        )
    except Exception as e:
        print(f"⚠️ Animatsiya tayyorlanmadi: {e}")
    # Faqat Telegram aniq rad etganda boshqa turga o'tamiz: tarmoq xatosida
    # xabar yetib borgan bo'lishi mumkin.
    if video:
        try:
            await bot.send_animation(
                animation=BufferedInputFile(video, "tabrik.mp4"), caption=text, request_timeout=180, **common)
            return
        except TelegramBadRequest as e:
            print(f"⚠️ Animatsiya yuborilmadi: {e}")
    if birthday["photo"]:
        try:
            await bot.send_photo(photo=FSInputFile(birthday["photo"]), caption=text, **common)
            return
        except TelegramBadRequest as e:
            print(f"⚠️ Rasm yuborilmadi, matn yuboriladi: {e}")
    await bot.send_message(text=text, **common)


async def send_greeting(bot, chat_id, birthday, year):
    await send_card(bot, chat_id, birthday, year, congratulate_keyboard(birthday["id"], year))
    try:
        # Yolg'iz emojini Telegram o'zi katta va harakatli ko'rsatadi
        await bot.send_message(chat_id=chat_id, text="🎉")
    except Exception as e:
        print(f"⚠️ Emoji yuborilmadi: {e}")


async def send_reminder(bot, chat_id, birthday, year):
    await bot.send_message(chat_id=chat_id, text=reminder_text(birthday, year), parse_mode="HTML")


async def send_pending(bot, chat_id, day, year_field, send):
    """Kutilayotgan xabarlarni yuboradi. Hammasi muvaffaqiyatli bo'lsa True."""
    ok = True
    for birthday in await get_pending(day, year_field):
        key = (year_field, birthday["id"], day.year)
        try:
            if key not in _sent:
                await send(bot, chat_id, birthday, day.year)
                _sent.add(key)
            await mark_sent(birthday["id"], year_field, day.year)
            print(f"✅ Xabar yuborildi: {birthday['full_name']}")
        except Exception as e:
            ok = False
            print(f"❌ Xabar yuborishda xato ({birthday['full_name']}): {e}")
    return ok


async def run_due(bot, chat_id, now, greeting_time, reminder_time):
    """Vaqti kelgan xabarlarni yuboradi.

    Aniq daqiqa emas, "vaqti o'tdimi" tekshiriladi: bot 06:00 da o'chiq bo'lsa
    ham, yonganda shu kungi tabrikni yuboradi. Takrorlanishdan bazadagi
    last_greeting_year / last_reminder_year himoya qiladi.
    """
    ok = True
    if now.time() >= greeting_time:
        ok = await send_pending(bot, chat_id, now.date(), "last_greeting_year", send_greeting)
    if now.time() >= reminder_time:
        tomorrow = now.date() + timedelta(days=1)
        ok = await send_pending(bot, chat_id, tomorrow, "last_reminder_year", send_reminder) and ok
    return ok

# ==========================================
# SCHEDULER
# ==========================================

def parse_time(value, default):
    try:
        hour, minute = map(int, value.split(":"))
        return time(hour, minute)
    except ValueError:
        print(f"⚠️ Vaqt noto‘g‘ri: {value!r}. Default ishlatiladi: {default}")
        return parse_time(default, default)


async def birthday_notification_loop(bot):
    try:
        chat_id = int(os.getenv("GROUP_CHAT_ID", ""))
    except ValueError:
        print("❌ GROUP_CHAT_ID kiritilmagan yoki noto‘g‘ri. Tabriklar yuborilmaydi.")
        return

    greeting_time = parse_time(os.getenv("GREETING_TIME", DEFAULT_GREETING_TIME), DEFAULT_GREETING_TIME)
    reminder_time = parse_time(os.getenv("REMINDER_TIME", DEFAULT_REMINDER_TIME), DEFAULT_REMINDER_TIME)
    print(f"🎉 Tabrik vaqti: {greeting_time:%H:%M}, 🔔 eslatma vaqti: {reminder_time:%H:%M} (Asia/Tashkent)")

    while True:
        try:
            ok = await run_due(bot, chat_id, datetime.now(TASHKENT_TZ), greeting_time, reminder_time)
        except Exception as e:
            ok = False
            print("❌ Scheduler xatosi:", e)
        await asyncio.sleep(CHECK_INTERVAL if ok else RETRY_INTERVAL)
