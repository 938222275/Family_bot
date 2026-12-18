import os
import sys
import asyncio
import logging
from datetime import datetime
from io import BytesIO
from html import escape
from dotenv import load_dotenv

# ==================================================
# ENV
# ==================================================

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(BASE_DIR, ".env",))

# ==================================================
# DJANGO
# ==================================================

BACKEND_DIR = os.path.join(BASE_DIR, "backend",)

if BACKEND_DIR not in sys.path:
    sys.path.append(BACKEND_DIR)

os.environ.setdefault(
    "DJANGO_SETTINGS_MODULE",
    "config.settings",
)

import django
django.setup()


# ==================================================
# IMPORTS
# ==================================================

from django.core.files.base import ContentFile
from aiogram import Bot, Dispatcher, F
from aiogram.exceptions import TelegramAPIError
from aiogram.filters import Command, CommandStart
from aiogram.filters.command import CommandObject
from aiogram.types import (Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton,)
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import (State, StatesGroup,)
from birthdays.models import Birthday
from users.models import FamilyUser
from bot.services.users import get_or_create_user, is_approved, set_user_access
from bot.services.congratulations import add_congratulation, get_congratulators
from bot.services.birthday_notifications import birthday_notification_loop, get_birthday, send_card
from bot.services import memories
from bot.services.dates import celebrated_on, celebration_date, today_tashkent, TASHKENT_TZ
from bot.services.db import db_call
from bot.keyboards.main import (MENU_BUTTONS, congratulate_keyboard, user_menu, admin_menu, super_admin_menu, group_menu,)
from bot.keyboards.admin import (super_admin_panel, admin_panel, confirm_add_admin, birthday_admin_panel, cancel_birthday, confirm_delete_birthday, delete_buttons, relation_keyboard, skip_photo, access_button, access_keyboard, memory_keyboard, preview_button, RELATIONS,)

# ==================================================
# SETTINGS
# ==================================================

BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN .env faylida topilmadi.")

SUPER_ADMIN_ID = int(os.getenv( "SUPER_ADMIN_ID", "0",))

GROUP_CHAT_ID = os.getenv("GROUP_CHAT_ID", "").strip()

# @username bo'lsa ham ishlaydi
BOT_USERNAME = (os.getenv("BOT_USERNAME") or "").lstrip("@").strip()

# ==================================================
# BOT
# ==================================================

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ==================================================
# STATES
# ==================================================

class AddAdminState(StatesGroup):
    waiting_telegram_id = State()

class AddBirthdayState(StatesGroup):
    waiting_full_name = State()
    waiting_birth_date = State()
    waiting_relation = State()
    waiting_photo = State()


# ==================================================
# HELPERS
# ==================================================

NO_ACCESS = (
    "⏳ <b>So‘rovingiz yuborildi.</b>\n\n"
    "Bu oilaviy bot. Admin ruxsat bergach, sizga xabar keladi."
)


@dp.message.outer_middleware()
@dp.callback_query.outer_middleware()
async def check_access(handler, event, data):
    # Bot ma'lumotlari faqat oila guruhida va ruxsat berilganlarga ochiq.
    is_message = isinstance(event, Message)
    message = event if is_message else event.message
    if message and str(message.chat.id) == GROUP_CHAT_ID:
        return await handler(event, data)
    private = bool(message) and message.chat.type == "private"
    if is_message and private and (event.text or "").split(" ")[0] == "/start":
        return await handler(event, data)  # ruxsatni start_handler o'zi tekshiradi
    if event.from_user and await is_approved(event.from_user.id):
        return await handler(event, data)
    if not is_message:
        await event.answer("🔒 Ruxsat yo‘q.", show_alert=True)
    elif private:
        await event.answer("🔒 Botdan foydalanish uchun /start bosing va admin ruxsatini kuting.")


async def is_group_member(telegram_id):
    if not GROUP_CHAT_ID:
        return False
    try:
        member = await bot.get_chat_member(int(GROUP_CHAT_ID), telegram_id)
    except (TelegramAPIError, ValueError):
        return False
    return member.status in ("creator", "administrator", "member") or bool(getattr(member, "is_member", False))


async def notify_new_user(user):
    """Super adminga yangi odam haqida xabar beradi."""
    status = "✅ Oila guruhi a’zosi, ruxsat avtomatik berildi." if user.is_active else "⏳ Ruxsatingizni kutmoqda."
    try:
        await bot.send_message(
            SUPER_ADMIN_ID,
            "🆕 <b>YANGI FOYDALANUVCHI</b>\n\n"
            f"📝 <a href=\"tg://user?id={user.telegram_id}\">{escape(user.full_name)}</a>\n"
            f"🆔 <code>{user.telegram_id}</code>\n\n{status}",
            reply_markup=access_keyboard([{"id": user.id, "full_name": user.full_name, "is_active": user.is_active}]),
            parse_mode="HTML",
        )
    except TelegramAPIError as e:
        print(f"⚠️ Super adminga xabar yuborilmadi: {e}")


@dp.message.outer_middleware()
async def reset_state_on_menu(handler, event, data):
    # Ma'lumot kiritish paytida menyu tugmasi yoki buyruq bosilsa, u ism
    # yoki sana deb qabul qilinmasin: jarayon bekor bo'ladi.
    text = event.text or ""
    if data.get("raw_state") and (text in MENU_BUTTONS or text.startswith("/")):
        await data["state"].clear()
        data["raw_state"] = None
    return await handler(event, data)


async def answer_long(message, header, blocks):
    # Telegram bitta xabarda 4096 belgidan ortig'ini qabul qilmaydi.
    text = header
    for block in blocks:
        if len(text) + len(block) > 4000:
            await message.answer(text, parse_mode="HTML")
            text = ""
        text += block
    await message.answer(text, parse_mode="HTML")


def days_left_text(days_left):
    if days_left == 0:
        return "🎉 BUGUN!"
    if days_left == 1:
        return "🔔 Ertaga"
    return f"⏳ {days_left} kun qoldi"


# ==================================================
# PERMISSION
# ==================================================

@db_call
def get_user_role(telegram_id):
    user = FamilyUser.objects.filter(telegram_id=telegram_id, is_active=True,).first()
    if not user:
        return None
    return user.role

async def is_admin_or_super_admin(telegram_id,):
    role = await get_user_role(telegram_id)
    return role in (
        "ADMIN",
        "SUPER_ADMIN",
    )

async def is_super_admin(telegram_id,):
    role = await get_user_role(telegram_id)
    return role == "SUPER_ADMIN"

# ==================================================
# USER DATABASE
# ==================================================

@db_call
def find_user_by_telegram_id(telegram_id,):
    user = FamilyUser.objects.filter(telegram_id=telegram_id, is_active=True,).first()
    if not user:
        return None
    return {
        "id": user.id,
        "full_name": user.full_name,
        "telegram_id": user.telegram_id,
        "role": user.role,
    }

@db_call
def set_user_admin(user_id,):
    user = FamilyUser.objects.filter(id=user_id, is_active=True,).first()
    if not user:
        return None
    if user.role == "SUPER_ADMIN":
        return None
    user.role = "ADMIN"
    user.save(update_fields=["role"])
    return {"full_name": user.full_name, "telegram_id": user.telegram_id,}

@db_call
def remove_admin_by_id(user_id,):
    user = FamilyUser.objects.filter(id=user_id, is_active=True, role="ADMIN",).first()
    if not user:
        return None
    user.role = "USER"
    user.save(update_fields=["role"])
    return {"full_name": user.full_name, "telegram_id": user.telegram_id,}

@db_call
def get_all_users():
    # Ruxsat kutayotgan va bloklanganlar birinchi chiqadi
    users = FamilyUser.objects.order_by("is_active", "id")
    return list(
        users.values("id", "full_name", "telegram_id", "phone", "role", "is_active", "created_at",))

@db_call
def get_admin_users():
    users = FamilyUser.objects.filter(is_active=True, role="ADMIN",).order_by("id")
    return list(
        users.values("id", "full_name", "telegram_id",))

# ==================================================
# STATISTICS
# ==================================================

@db_call
def get_statistics():
    total_users = FamilyUser.objects.filter(is_active=True).count()
    admins = FamilyUser.objects.filter(is_active=True, role="ADMIN",).count()
    super_admins = FamilyUser.objects.filter(is_active=True, role="SUPER_ADMIN",).count()
    normal_users = FamilyUser.objects.filter(is_active=True, role="USER",).count()
    total_birthdays = Birthday.objects.filter(is_active=True).count()
    today = today_tashkent()
    today_birthdays = Birthday.objects.filter(celebrated_on(today), is_active=True).count()
    month_birthdays = Birthday.objects.filter(is_active=True, birth_date__month=today.month,).count()
    return {
        "total_users": total_users,
        "admins": admins,
        "super_admins": super_admins,
        "normal_users": normal_users,
        "total_birthdays": total_birthdays,
        "today_birthdays": today_birthdays,
        "month_birthdays": month_birthdays,
    }

# ==================================================
# BIRTHDAY DATABASE
# ==================================================

@db_call
def get_month_birthdays():
    today = today_tashkent()
    birthdays = Birthday.objects.filter(is_active=True, birth_date__month=today.month,).order_by("birth_date__day")
    result = []
    for birthday in birthdays:
        result.append({
                "id": birthday.id,
                "full_name": birthday.full_name,
                "date": birthday.birth_date.strftime("%d.%m"),
                "birth_date": birthday.birth_date,
                "relation": birthday.relation,
            })
    return result

@db_call
def get_upcoming_birthdays():
    today = today_tashkent()
    birthdays = Birthday.objects.filter(is_active=True)
    result = []
    for birthday in birthdays:
        birthday_this_year = celebration_date(birthday.birth_date, today.year)
        if birthday_this_year < today:
            birthday_this_year = celebration_date(birthday.birth_date, today.year + 1)
        days_left = (birthday_this_year - today).days
        if 0 <= days_left <= 7:
            result.append({
                    "id": birthday.id,
                    "full_name": birthday.full_name,
                    "date": birthday_this_year.strftime("%d.%m"),
                    "days_left": days_left,
                    "relation": birthday.relation,
                })
    result.sort(key=lambda x: x["days_left"])
    return result

@db_call
def get_today_birthdays():
    today = today_tashkent()
    birthdays = Birthday.objects.filter(celebrated_on(today), is_active=True)
    return list(birthdays.values("id", "full_name", "birth_date", "relation",))

@db_call
def get_all_birthdays():
    birthdays = Birthday.objects.filter(is_active=True).order_by("birth_date__month", "birth_date__day",)
    return list(
        birthdays.values("id", "full_name", "birth_date", "relation",))

@db_call
def create_birthday(full_name, birth_date, relation, photo_data,):
    birthday = Birthday.objects.create(full_name=full_name, birth_date=birth_date, relation=relation,)
    if photo_data:
        birthday.photo.save("birthday.jpg", ContentFile(photo_data), save=True,)
    return birthday.id

@db_call
def get_birthday_name(birthday_id,):
    return Birthday.objects.filter(id=birthday_id, is_active=True,).values_list("full_name", flat=True).first()

@db_call
def delete_birthday(birthday_id,):
    birthday = Birthday.objects.filter(id=birthday_id, is_active=True,).first()
    if not birthday:
        return False
    birthday.is_active = False
    birthday.save(update_fields=["is_active"])
    return True

# ==================================================
# START
# ==================================================

@dp.message(CommandStart())
async def start_handler(message: Message, command: CommandObject,):
    safe_name = escape(message.from_user.full_name)

    # ==================================================
    # GROUP
    # ==================================================

    if message.chat.type in ("group", "supergroup",):
        await message.answer(
            f"👋 Assalomu alaykum, "
            f"<b>{safe_name}</b>!\n\n"
            "Kerakli bo‘limni tanlang:",
            reply_markup=group_menu(BOT_USERNAME), parse_mode="HTML",)
        return

    # ==================================================
    # ACCESS
    # ==================================================

    telegram_id = message.from_user.id
    approved = await is_approved(telegram_id) or await is_group_member(telegram_id)
    user, created = await get_or_create_user(telegram_id, message.from_user.full_name, approved=approved)
    if created and telegram_id != SUPER_ADMIN_ID:
        await notify_new_user(user)
    if not user.is_active:
        await message.answer(NO_ACCESS, parse_mode="HTML",)
        return

    # ==================================================
    # PRIVATE PROFILE DEEP LINK
    # ==================================================

    if command.args == "profile":
        # SUPER ADMIN
        if user.role == "SUPER_ADMIN":
            await message.answer(
                "👑 <b>BOSH ADMIN</b>\n\n"
                "Kerakli bo‘limni tanlang:",
                reply_markup=super_admin_panel(),
                parse_mode="HTML",
            )
            return
        # ADMIN
        if user.role == "ADMIN":
            await message.answer(
                "⚙️ <b>ADMIN PANEL</b>\n\n"
                "Kerakli bo‘limni tanlang:",
                reply_markup=admin_panel(),
                parse_mode="HTML",
            )
            return
        # USER
        phone = escape(user.phone or "Kiritilmagan")
        await message.answer(
            "👤 <b>MENING PROFILIM</b>\n\n"
            f"📝 Ism: <b>{safe_name}</b>\n"
            f"📱 Telefon: <b>{phone}</b>\n"
            f"🆔 Telegram ID: "
            f"<code>{user.telegram_id}</code>\n"
            "👤 Rol: <b>Oddiy foydalanuvchi</b>",
            parse_mode="HTML",
        )
        return

    # ==================================================
    # PRIVATE NORMAL START
    # ==================================================

    if user.role == "SUPER_ADMIN":
        await message.answer("👑 <b>BOSH ADMIN</b>\n\n"
            "Kerakli bo‘limni tanlang:", reply_markup=super_admin_menu(), parse_mode="HTML",)
        return
    if user.role == "ADMIN":
        await message.answer(
            "⚙️ <b>ADMIN PANEL</b>\n\n"
            "Kerakli bo‘limni tanlang:", reply_markup=admin_menu(), parse_mode="HTML",)
        return
    await message.answer(
        f"👋 Assalomu alaykum, "
        f"<b>{safe_name}</b>!\n\n"
        "Kerakli bo‘limni tanlang:", reply_markup=user_menu(), parse_mode="HTML",)

# ==================================================
# CHAT ID
# ==================================================

@dp.message(Command("chatid"))
async def chat_id_handler(message: Message,):
    await message.answer(
        "🆔 <b>Chat ID:</b>\n\n"
        f"<code>{message.chat.id}</code>", parse_mode="HTML",)

# ==================================================
# ADMIN PANEL BUTTON
# ==================================================

@dp.message(F.text == "⚙️ Admin panel")
async def admin_panel_handler(message: Message,):
    if not await is_admin_or_super_admin(message.from_user.id):
        return
    await message.answer(
        "⚙️ <b>ADMIN PANEL</b>\n\n"
        "Kerakli bo‘limni tanlang:", reply_markup=admin_panel(), parse_mode="HTML",)

# ==================================================
# SUPER ADMIN BUTTON
# ==================================================

@dp.message(F.text == "👑 Boshqaruv")
async def management_handler(message: Message,):
    if not await is_super_admin(message.from_user.id):
        return
    await message.answer(
        "👑 <b>BOSH ADMIN PANEL</b>\n\n"
        "Kerakli bo‘limni tanlang:", reply_markup=super_admin_panel(), parse_mode="HTML",)

# ==================================================
# USERS
# ==================================================

@dp.callback_query(F.data == "users")
async def users_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    users = await get_all_users()
    if not users:
        await callback.message.answer("👥 Hozircha foydalanuvchilar yo‘q.")
        await callback.answer()
        return
    manage = await is_super_admin(callback.from_user.id)
    blocks = []
    for user in users:
        safe_full_name = escape(user["full_name"])
        if user["role"] == "SUPER_ADMIN":
            role_text = "👑 SUPER ADMIN"
        elif user["role"] == "ADMIN":
            role_text = "⚙️ ADMIN"
        else:
            role_text = "👤 USER"
        block = (
            f"🆔 <code>{user['telegram_id']}</code>\n"
            f"📝 {safe_full_name}\n"
            f"👤 {role_text}\n"
            f"{'✅ Ruxsat bor' if user['is_active'] else '🔒 Ruxsat yo‘q'}\n"
            f"🗓 {user['created_at'].astimezone(TASHKENT_TZ):%d.%m.%Y %H:%M}\n"
        )
        if user["phone"]:
            block += (f"📱 {escape(user['phone'])}\n")
        blocks.append(block + "\n")
    await answer_long(callback.message, "👥 <b>FOYDALANUVCHILAR</b>\n\n", blocks)
    editable = [user for user in users if user["role"] != "SUPER_ADMIN"]
    if manage:
        for start in range(0, len(editable), 50):
            await callback.message.answer(
                "🔐 <b>Ruxsatlarni boshqarish</b>",
                reply_markup=access_keyboard(editable[start:start + 50]), parse_mode="HTML",)
    await callback.answer()

# ==================================================
# USER ACCESS
# ==================================================

@dp.callback_query(F.data.regexp(r"^user_(allow|block)_\d+$"))
async def user_access_callback(callback: CallbackQuery,):
    if not await is_super_admin(callback.from_user.id):
        await callback.answer("❌ Faqat SUPER ADMIN.", show_alert=True,)
        return
    _, action, user_id = callback.data.split("_")
    allowed = action == "allow"
    user = await set_user_access(int(user_id), allowed)
    if not user:
        await callback.answer("❌ Foydalanuvchi topilmadi.", show_alert=True,)
        return
    await callback.answer(f"{'✅ Ruxsat berildi' if allowed else '🚫 Bloklandi'}: {user.full_name}"[:200], show_alert=True,)

    # Bosilgan tugmani teskarisiga almashtiramiz
    markup = callback.message.reply_markup
    for row in markup.inline_keyboard if markup else []:
        for index, button in enumerate(row):
            if button.callback_data == callback.data:
                row[index] = access_button(user.id, user.full_name, allowed)
    try:
        await callback.message.edit_reply_markup(reply_markup=markup)
    except TelegramAPIError:
        pass
    if allowed:
        try:
            await bot.send_message(user.telegram_id, "🎉 Sizga ruxsat berildi! Boshlash uchun /start bosing.")
        except TelegramAPIError:
            pass

# ==================================================
# ADD ADMIN
# ==================================================

@dp.callback_query(F.data == "add_admin")
async def add_admin_callback(callback: CallbackQuery, state: FSMContext,):
    if not await is_super_admin(callback.from_user.id):
        await callback.answer("❌ Faqat SUPER ADMIN.", show_alert=True,)
        return
    await state.set_state(AddAdminState.waiting_telegram_id)
    await callback.message.answer(
        "➕ <b>ADMIN QO‘SHISH</b>\n\n"
        "Admin qilmoqchi bo‘lgan "
        "odamning Telegram ID sini yuboring.\n\n"
        "Masalan:\n"
        "<code>123456789</code>", parse_mode="HTML",)
    await callback.answer()

# ==================================================
# PROCESS ADMIN ID
# ==================================================

@dp.message(AddAdminState.waiting_telegram_id)
async def process_admin_telegram_id(message: Message, state: FSMContext,):
    if not await is_super_admin(message.from_user.id):
        await state.clear()
        return
    if not message.text:
        return
    try:
        telegram_id = int(message.text.strip())
    except ValueError:
        await message.answer(
            "❌ Telegram ID faqat raqamlardan "
            "iborat bo‘lishi kerak.\n\n"
            "Masalan:\n"
            "<code>123456789</code>", parse_mode="HTML",)
        return
    if telegram_id == SUPER_ADMIN_ID:
        await message.answer("👑 Bu allaqachon SUPER ADMIN.")
        return
    user = await find_user_by_telegram_id(telegram_id)
    if not user:
        await message.answer(
            "❌ Bu Telegram ID bazadan topilmadi.\n\n"
            "U odam avval botga "
            "<code>/start</code> yuborishi kerak.", parse_mode="HTML",)
        return
    if user["role"] == "ADMIN":
        await message.answer(f"⚙️ <b>{escape(user['full_name'])}</b> allaqachon ADMIN.", parse_mode="HTML",)
        await state.clear()
        return
    await state.update_data(user_id=user["id"], full_name=user["full_name"], telegram_id=user["telegram_id"],)
    await message.answer(
        "👑 <b>ADMIN QILISH</b>\n\n"
        f"Ism: <b>{escape(user['full_name'])}</b>\n"
        f"Telegram ID: "
        f"<code>{user['telegram_id']}</code>\n\n"
        "Shu foydalanuvchini ADMIN qilamizmi?", reply_markup=confirm_add_admin(), parse_mode="HTML",)

# ==================================================
# CONFIRM ADD ADMIN
# ==================================================

@dp.callback_query(F.data == "confirm_add_admin")
async def confirm_add_admin_callback(callback: CallbackQuery, state: FSMContext,):
    if not await is_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    data = await state.get_data()
    user_id = data.get("user_id")
    if not user_id:
        await state.clear()
        await callback.answer("❌ Ma’lumot topilmadi.", show_alert=True,)
        return
    result = await set_user_admin(user_id)
    if not result:
        await state.clear()
        await callback.answer("❌ Admin qilib bo‘lmaydi.", show_alert=True,)
        return
    await callback.message.edit_text(
        "✅ <b>ADMIN MUVAFFAQIYATLI QO‘SHILDI!</b>\n\n"
        f"📝 Ism: <b>{escape(result['full_name'])}</b>\n"
        f"🆔 Telegram ID: "
        f"<code>{result['telegram_id']}</code>\n"
        "👤 Rol: <b>ADMIN</b>", parse_mode="HTML",)
    await state.clear()
    await callback.answer("Admin qo‘shildi ✅")

# ==================================================
# CANCEL ADD ADMIN
# ==================================================

@dp.callback_query(F.data == "cancel_add_admin")
async def cancel_add_admin_callback(callback: CallbackQuery, state: FSMContext,):
    if not await is_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    await state.clear()
    await callback.message.edit_text("❌ <b>Admin qo‘shish bekor qilindi.</b>", parse_mode="HTML",)
    await callback.answer()

# ==================================================
# REMOVE ADMIN
# ==================================================

@dp.callback_query(F.data == "remove_admin")
async def remove_admin_callback(callback: CallbackQuery,):
    if not await is_super_admin(callback.from_user.id):
        await callback.answer("❌ Faqat SUPER ADMIN.", show_alert=True,)
        return
    admins = await get_admin_users()
    if not admins:
        await callback.message.answer("👤 Hozircha boshqa adminlar yo‘q.")
        await callback.answer()
        return
    buttons = []
    for admin in admins:
        buttons.append([InlineKeyboardButton(text=f"➖ {admin['full_name']}", callback_data=(f"remove_admin_{admin['id']}"),)])
    keyboard = InlineKeyboardMarkup(inline_keyboard=buttons)
    await callback.message.answer(
        "➖ <b>ADMINNI OLIB TASHLASH</b>\n\n"
        "Qaysi adminni oddiy foydalanuvchiga "
        "o‘tkazishni tanlang:", reply_markup=keyboard, parse_mode="HTML",)
    await callback.answer()

# ==================================================
# REMOVE ADMIN CONFIRM
# ==================================================

@dp.callback_query(F.data.startswith("remove_admin_"))
async def remove_admin_confirm_callback(callback: CallbackQuery,):
    if not await is_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    try:
        user_id = int(callback.data.split("_")[-1])
    except ValueError:
        await callback.answer("❌ ID noto‘g‘ri.", show_alert=True,)
        return
    result = await remove_admin_by_id(user_id)
    if not result:
        await callback.answer("❌ Admin topilmadi.", show_alert=True,)
        return
    await callback.message.edit_text(
        "✅ <b>ADMIN OLIB TASHLANDI</b>\n\n"
        f"📝 {escape(result['full_name'])}\n"
        f"🆔 <code>{result['telegram_id']}</code>\n"
        "👤 Yangi rol: <b>USER</b>", parse_mode="HTML",)
    await callback.answer("Admin olib tashlandi ✅")

# ==================================================
# STATISTICS
# ==================================================

@dp.callback_query(F.data == "statistics")
async def statistics_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    stats = await get_statistics()
    text = (
        "📊 <b>STATISTIKA</b>\n\n"
        "👥 <b>Foydalanuvchilar</b>\n"
        f"👤 Jami: <b>{stats['total_users']}</b>\n"
        f"👤 Oddiy user: <b>{stats['normal_users']}</b>\n"
        f"⚙️ Admin: <b>{stats['admins']}</b>\n"
        f"👑 Super admin: <b>{stats['super_admins']}</b>\n\n"
        "🎂 <b>Tug‘ilgan kunlar</b>\n"
        f"🎂 Jami: <b>{stats['total_birthdays']}</b>\n"
        f"🎉 Bugun: <b>{stats['today_birthdays']}</b>\n"
        f"📅 Shu oy: <b>{stats['month_birthdays']}</b>")
    await callback.message.answer(text, parse_mode="HTML",)
    await callback.answer()

# ==================================================
# BIRTHDAY PANEL
# ==================================================

@dp.callback_query(F.data == "admin_birthdays")
async def admin_birthdays_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    await callback.message.answer(
        "🎂 <b>TUG‘ILGAN KUNLAR</b>\n\n"
        "Kerakli amalni tanlang:", reply_markup=birthday_admin_panel(), parse_mode="HTML",)
    await callback.answer()

# ==================================================
# ADD BIRTHDAY
# ==================================================

@dp.callback_query(F.data == "add_birthday")
async def add_birthday_callback(callback: CallbackQuery, state: FSMContext,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    await state.set_state(AddBirthdayState.waiting_full_name)
    await callback.message.answer(
        "➕ <b>TUG‘ILGAN KUN QO‘SHISH</b>\n\n"
        "1️⃣ Tug‘ilgan kun egasining "
        "<b>to‘liq ismini</b> yuboring.\n\n"
        "Masalan:\n"
        "<b>Muhammadali Karimov</b>", reply_markup=cancel_birthday(), parse_mode="HTML",)
    await callback.answer()

# ==================================================
# BIRTHDAY NAME
# ==================================================

@dp.message(AddBirthdayState.waiting_full_name)
async def birthday_full_name(message: Message, state: FSMContext,):
    if not message.text:
        await message.answer("❌ Iltimos, ismni matn ko‘rinishida yuboring.")
        return
    full_name = message.text.strip()
    if len(full_name) < 2:
        await message.answer("❌ Ism juda qisqa.")
        return
    if len(full_name) > 150:
        await message.answer("❌ Ism juda uzun (150 belgidan oshmasin).")
        return
    await state.update_data(full_name=full_name)
    await state.set_state(AddBirthdayState.waiting_birth_date)
    await message.answer(
        "2️⃣ <b>Tug‘ilgan sanani kiriting.</b>\n\n"
        "Format:\n"
        "<code>15.10.2018</code>", reply_markup=cancel_birthday(), parse_mode="HTML",)

# ==================================================
# BIRTHDAY DATE
# ==================================================

@dp.message(AddBirthdayState.waiting_birth_date)
async def birthday_birth_date(message: Message, state: FSMContext,):
    if not message.text:
        await message.answer("❌ Sanani matn ko‘rinishida yuboring.")
        return
    try:
        birth_date = datetime.strptime(message.text.strip(),"%d.%m.%Y",).date()
    except ValueError:
        await message.answer(
            "❌ Sana noto‘g‘ri.\n\n"
            "To‘g‘ri format:\n"
            "<code>15.10.2018</code>", parse_mode="HTML",)
        return
    if birth_date > today_tashkent() or birth_date.year < 1900:
        await message.answer("❌ Bunday tug‘ilgan sana bo‘lishi mumkin emas. Yilini tekshiring.")
        return
    await state.update_data(birth_date=birth_date.isoformat())
    await state.set_state(AddBirthdayState.waiting_relation)
    await message.answer(
        "3️⃣ <b>Bu inson SIZGA kim bo‘ladi?</b>\n\n"
        "Ro‘yxatdan tanlang yoki o‘zingiz yozib yuboring.",
        reply_markup=relation_keyboard(),
        parse_mode="HTML",
    )

# ==================================================
# BIRTHDAY RELATION
# ==================================================

PHOTO_PROMPT = (
    "4️⃣ <b>RASMINI YUBORING</b> 📷\n\n"
    "Rasm guruhdagi tabrikka qo‘shiladi. "
    "Rasm bo‘lmasa, o‘tkazib yuboring."
)

@dp.callback_query(AddBirthdayState.waiting_relation, F.data.startswith("relation_"))
async def birthday_relation(callback: CallbackQuery, state: FSMContext):
    relation = RELATIONS.get(callback.data.removeprefix("relation_"))
    if not relation:
        await callback.answer("❌ Qarindoshlik topilmadi.", show_alert=True,)
        return
    await state.update_data(relation=relation)
    await state.set_state(AddBirthdayState.waiting_photo)
    await callback.message.edit_text(PHOTO_PROMPT, reply_markup=skip_photo(), parse_mode="HTML",)
    await callback.answer()

@dp.message(AddBirthdayState.waiting_relation)
async def birthday_relation_text(message: Message, state: FSMContext,):
    relation = (message.text or "").strip()
    if not relation or len(relation) > 100:
        await message.answer("❌ Qarindoshlikni tanlang yoki matn bilan yozing (100 belgigacha).")
        return
    await state.update_data(relation=relation)
    await state.set_state(AddBirthdayState.waiting_photo)
    await message.answer(PHOTO_PROMPT, reply_markup=skip_photo(), parse_mode="HTML",)

# ==================================================
# BIRTHDAY PHOTO
# ==================================================

async def save_birthday(message: Message, state: FSMContext, photo_data=None,):
    data = await state.get_data()
    full_name = data.get("full_name")
    birth_date_raw = data.get("birth_date")
    relation = data.get("relation")
    if not full_name or not birth_date_raw or not relation:
        await state.clear()
        await message.answer("❌ Ma’lumotlar to‘liq emas. Qaytadan boshlang.")
        return
    birth_date = datetime.fromisoformat(birth_date_raw).date()
    birthday_id = await create_birthday(full_name=full_name, birth_date=birth_date, relation=relation, photo_data=photo_data,)
    await state.clear()
    await message.answer(
        "✅ <b>TUG‘ILGAN KUN SAQLANDI!</b>\n\n"
        f"📝 Ism: <b>{escape(full_name)}</b>\n"
        f"📅 Sana: <b>{birth_date.strftime('%d.%m.%Y')}</b>\n"
        f"👨‍👩‍👦 Sizga: <b>{escape(relation)}</b>\n"
        f"📷 Rasm: <b>{'saqlandi' if photo_data else 'yo‘q'}</b>\n"
        f"🆔 ID: <code>{birthday_id}</code>", reply_markup=preview_button(birthday_id), parse_mode="HTML",)

@dp.message(AddBirthdayState.waiting_photo, F.photo,)
async def birthday_photo(message: Message, state: FSMContext,):
    try:
        photo_bytes = BytesIO()
        await bot.download(message.photo[-1], destination=photo_bytes,)
        await save_birthday(message, state, photo_bytes.getvalue(),)
    except Exception:
        logging.exception("Tug‘ilgan kunni saqlash xatosi")
        await message.answer("❌ Saqlashda xatolik yuz berdi. Rasmni qayta yuboring.")

@dp.callback_query(AddBirthdayState.waiting_photo, F.data == "skip_photo")
async def birthday_skip_photo(callback: CallbackQuery, state: FSMContext,):
    await callback.answer()
    await save_birthday(callback.message, state,)

@dp.message(AddBirthdayState.waiting_photo)
async def birthday_photo_invalid(message: Message,):
    await message.answer(
        "❌ Iltimos, <b>rasm</b> yuboring yoki o‘tkazib yuboring. 📷",
        reply_markup=skip_photo(), parse_mode="HTML",)

# ==================================================
# CANCEL BIRTHDAY
# ==================================================

@dp.callback_query(F.data == "cancel_birthday")
async def cancel_birthday_callback( callback: CallbackQuery, state: FSMContext,):
    await state.clear()
    await callback.message.edit_text("❌ <b>Tug‘ilgan kun qo‘shish bekor qilindi.</b>", parse_mode="HTML",)
    await callback.answer()

# ==================================================
# BIRTHDAY LIST
# ==================================================

@dp.callback_query(F.data == "birthday_list")
async def birthday_list_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    birthdays = await get_all_birthdays()
    if not birthdays:
        await callback.message.answer("🎂 Hozircha tug‘ilgan kunlar yo‘q.")
        await callback.answer()
        return
    page_size = 15
    for start in range(0, len(birthdays), page_size):
        page = birthdays[start:start + page_size]
        text = "🎂 <b>TUG‘ILGAN KUNLAR RO‘YXATI</b>\n\n" if start == 0 else ""
        for birthday in page:
            text += (
                f"🎂 <b>{escape(birthday['full_name'])}</b>\n"
                f"📅 {birthday['birth_date'].strftime('%d.%m.%Y')}\n"
                f"👨‍👩‍👦 {escape(birthday['relation'] or 'Kiritilmagan')}\n\n")
        await callback.message.answer(text, reply_markup=delete_buttons(page), parse_mode="HTML",)
    await callback.answer()

# ==================================================
# PREVIEW GREETING
# ==================================================

@dp.callback_query(F.data.startswith("preview_"))
async def preview_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    birthday = await get_birthday(int(callback.data.split("_")[-1]))
    if not birthday:
        await callback.answer("❌ Tug‘ilgan kun topilmadi.", show_alert=True,)
        return
    await callback.answer("🎬 Tabrik tayyorlanmoqda...")
    # Keyingi tug'ilgan kunda guruhga boradigan tabrikning aynan o'zi
    today = today_tashkent()
    year = today.year + (celebration_date(birthday["birth_date"], today.year) < today)
    await send_card(bot, callback.message.chat.id, birthday, year)

# ==================================================
# CONGRATULATE (guruhdagi tabrik ostidagi tugmalar)
# ==================================================

@dp.callback_query(F.data.regexp(r"^congrats_\d+_\d+$"))
async def congratulate_callback(callback: CallbackQuery,):
    _, birthday_id, year = callback.data.split("_")
    result = await add_congratulation(int(birthday_id), int(year), callback.from_user.id, callback.from_user.full_name)
    if not result:
        await callback.answer("❌ Tug‘ilgan kun topilmadi.", show_alert=True,)
        return
    created, count = result
    if not created:
        await callback.answer("❤️ Siz allaqachon tabriklagansiz!")
        return
    await callback.answer("🎉 Tabrigingiz qo‘shildi! Rahmat ❤️", show_alert=True,)
    try:
        await callback.message.edit_reply_markup(reply_markup=congratulate_keyboard(birthday_id, year, count))
    except TelegramAPIError as e:
        print(f"⚠️ Tabriklar soni yangilanmadi: {e}")

@dp.callback_query(F.data.regexp(r"^wholiked_\d+_\d+$"))
async def congratulators_callback(callback: CallbackQuery,):
    _, birthday_id, year = callback.data.split("_")
    names = await get_congratulators(int(birthday_id), int(year))
    if not names:
        await callback.answer("Hali hech kim tabriklamadi. Birinchi bo‘ling! 🎉", show_alert=True,)
        return
    text = f"💌 Tabrikladi ({len(names)}):\n" + ", ".join(names)
    # Telegram oynasiga 200 belgigacha sig'adi
    await callback.answer(text if len(text) <= 200 else text[:199] + "…", show_alert=True,)

# ==================================================
# ASK DELETE BIRTHDAY
# ==================================================

@dp.callback_query(F.data.startswith("ask_delete_birthday_"))
async def ask_delete_birthday_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    birthday_id = int(callback.data.split("_")[-1])
    full_name = await get_birthday_name(birthday_id)
    if not full_name:
        await callback.answer("❌ Tug‘ilgan kun topilmadi.", show_alert=True,)
        return
    await callback.message.answer(
        f"🗑 <b>{escape(full_name)}</b> ro‘yxatdan o‘chirilsinmi?",
        reply_markup=confirm_delete_birthday(birthday_id), parse_mode="HTML",)
    await callback.answer()

@dp.callback_query(F.data == "keep_birthday")
async def keep_birthday_callback(callback: CallbackQuery,):
    await callback.message.edit_text("👌 O‘chirilmadi.")
    await callback.answer()

# ==================================================
# TODAY BIRTHDAYS
# ==================================================

@dp.callback_query(F.data == "today_birthdays")
async def today_birthdays_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    birthdays = await get_today_birthdays()
    if not birthdays:
        await callback.message.answer("🎂 Bugun tug‘ilgan kun egasi yo‘q.")
        await callback.answer()
        return
    header = "🎉 <b>BUGUN TUG‘ILGAN KUN!</b>\n\n"
    blocks = []
    for birthday in birthdays:
        safe_name = escape(birthday["full_name"])
        safe_relation = escape(birthday["relation"] or "Kiritilmagan")
        blocks.append(
            f"🎂 <b>{safe_name}</b>\n"
            f"👨‍👩‍👦 {safe_relation}\n\n")
    await answer_long(callback.message, header, blocks)
    await callback.answer()

# ==================================================
# MONTH BIRTHDAYS
# ==================================================

@dp.callback_query(F.data == "month_birthdays")
async def month_birthdays_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    birthdays = await get_month_birthdays()
    if not birthdays:
        await callback.message.answer("🎂 Bu oyda tug‘ilgan kunlar yo‘q.")
        await callback.answer()
        return

    header = "📅 <b>SHU OY TUG‘ILGAN KUNLAR</b>\n\n"
    blocks = []
    for birthday in birthdays:
        safe_name = escape(birthday["full_name"])
        safe_relation = escape(birthday["relation"] or "Kiritilmagan")
        blocks.append(
            f"🎂 <b>{safe_name}</b>\n"
            f"📅 {birthday['date']}\n"
            f"👨‍👩‍👦 {safe_relation}\n\n")
    await answer_long(callback.message, header, blocks)
    await callback.answer()

# ==================================================
# DELETE BIRTHDAY
# ==================================================

@dp.callback_query(F.data.startswith("delete_birthday_"))
async def delete_birthday_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    try:
        birthday_id = int(callback.data.split("_")[-1])
    except ValueError:
        await callback.answer("❌ ID noto‘g‘ri.", show_alert=True,)
        return
    result = await delete_birthday(birthday_id)
    if result:
        await callback.message.edit_text("✅ <b>Tug‘ilgan kun o‘chirildi.</b>", parse_mode="HTML",)
        await callback.answer("O‘chirildi ✅")
    else:
        await callback.answer("❌ Tug‘ilgan kun topilmadi.", show_alert=True,)


# ==================================================
# GROUP - THIS MONTH
# ==================================================

@dp.callback_query(F.data == "group_month_birthdays")
async def group_month_birthdays(callback: CallbackQuery,):
    await callback.answer()
    birthdays = await get_month_birthdays()
    if not birthdays:
        await callback.message.answer("🎂 Bu oyda tug‘ilgan kunlar yo‘q.")
        return
    header = "📅 <b>SHU OYDA TUG‘ILGAN KUNLAR</b>\n\n"
    blocks = []

    for birthday in birthdays:
        safe_name = escape(birthday["full_name"])
        blocks.append(
            f"🎂 <b>{safe_name}</b>\n"
            f"📅 {birthday['date']}\n")
    await answer_long(callback.message, header, blocks)

# ==================================================
# GROUP - UPCOMING
# ==================================================

@dp.callback_query(F.data == "group_upcoming_birthdays")
async def group_upcoming_birthdays(callback: CallbackQuery,):
    await callback.answer()
    birthdays = await get_upcoming_birthdays()
    if not birthdays:
        await callback.message.answer("⏳ Keyingi 7 kun ichida tug‘ilgan kun yo‘q.")
        return
    header = "⏳ <b>YAQINLASHAYOTGAN TUG‘ILGAN KUNLAR</b>\n\n"
    blocks = []
    for birthday in birthdays:
        left = days_left_text(birthday["days_left"])
        safe_name = escape(birthday["full_name"])
        blocks.append(
            f"🎂 <b>{safe_name}</b>\n"
            f"📅 {birthday['date']}\n"
            f"{left}\n\n")
    await answer_long(callback.message, header, blocks)


# ==================================================
# PRIVATE USER - THIS MONTH
# ==================================================

@dp.message(F.text == "🎂 Shu oyda tug‘ilgan kunlar")
async def month_birthdays_handler(message: Message,):
    birthdays = await get_month_birthdays()
    if not birthdays:
        await message.answer("🎂 Bu oyda tug‘ilgan kunlar yo‘q.")
        return
    header = "📅 <b>SHU OYDA TUG‘ILGAN KUNLAR</b>\n\n"
    blocks = []
    for birthday in birthdays:
        safe_name = escape(birthday["full_name"])
        blocks.append(f"🎂 <b>{safe_name}</b> — {birthday['date']}\n")
    await answer_long(message, header, blocks)


# ==================================================
# PRIVATE USER - UPCOMING
# ==================================================

@dp.message(F.text == "⏳ Yaqinlashayotgan tug‘ilgan kunlar")
async def upcoming_birthdays_handler(message: Message,):
    birthdays = await get_upcoming_birthdays()
    if not birthdays:
        await message.answer("⏳ Keyingi 7 kun ichida tug‘ilgan kun yo‘q.")
        return
    header = "⏳ <b>YAQINLASHAYOTGAN TUG‘ILGAN KUNLAR</b>\n\n"
    blocks = []
    for birthday in birthdays:
        left = days_left_text(birthday["days_left"])
        safe_name = escape(birthday["full_name"])
        blocks.append(
            f"🎂 <b>{safe_name}</b>\n"
            f"📅 {birthday['date']}\n"
            f"{left}\n\n")
    await answer_long(message, header, blocks)


# ==================================================
# USER PROFILE BUTTON
# ==================================================

@dp.message(F.text == "👤 Mening profilim")
async def my_profile_handler(message: Message,):

    # Foydalanuvchi mavjud bo‘lmasa, avtomatik yaratiladi.
    user, _ = await get_or_create_user(message.from_user.id, message.from_user.full_name,)
    role_names = {
        "USER": "Oddiy foydalanuvchi",
        "ADMIN": "Admin",
        "SUPER_ADMIN": "Super admin",
    }

    safe_name = escape(user.full_name)
    safe_phone = escape(user.phone or "Kiritilmagan")
    role_name = role_names.get(user.role, user.role,)

    text = (
        "👤 <b>MENING PROFILIM</b>\n\n"
        f"📝 Ism: <b>{safe_name}</b>\n"
        f"📱 Telefon: <b>{safe_phone}</b>\n"
        f"🆔 Telegram ID: "
        f"<code>{user.telegram_id}</code>\n"
        f"👤 Rol: <b>{role_name}</b>"
    )
    await message.answer(text, parse_mode="HTML",)


@dp.callback_query(F.data == "group_all_birthdays")
async def group_all_birthdays(callback: CallbackQuery):
    await callback.answer()
    birthdays = await get_all_birthdays()
    if not birthdays:
        await callback.message.answer("🎂 Hozircha tug‘ilgan kunlar yo‘q.")
        return
    header = "🎂 <b>HAMMA TUG‘ILGAN KUNLAR</b>\n\n"
    blocks = []
    for birthday in birthdays:
        safe_name = escape(birthday["full_name"])
        blocks.append(
            f"🎂 <b>{safe_name}</b>\n"
            f"📅 {birthday['birth_date'].strftime('%d.%m.%Y')}\n\n"
        )
    await answer_long(callback.message, header, blocks)

# ==================================================
# MEMORIES (guruhdagi eski rasmlar)
# ==================================================

@dp.callback_query(F.data.regexp(r"^memory_(next|hide|share)_\d+$"))
async def memory_callback(callback: CallbackQuery,):
    if not await is_admin_or_super_admin(callback.from_user.id):
        await callback.answer("❌ Ruxsat yo‘q.", show_alert=True,)
        return
    _, action, photo_id = callback.data.split("_")
    photo_id = int(photo_id)
    now = datetime.now(TASHKENT_TZ)

    if action == "share":
        photo = await memories.get_photo(photo_id)
        if not photo:
            await callback.answer("❌ Rasm topilmadi.", show_alert=True,)
            return
        await callback.answer()
        await callback.message.edit_reply_markup(reply_markup=None)  # ikki marta bosilmasin
        await memories.mark_shared(photo_id, now)
        await memories.send_memory(bot, int(GROUP_CHAT_ID), photo, now)
        await callback.message.answer("✅ Xotira guruhga yuborildi.")
        return

    if action == "hide":
        await memories.hide_photo(photo_id)
        await callback.message.delete()
    photo = await memories.pick_photo(now, exclude_id=photo_id)
    if not photo:
        total, old = await memories.photo_stats(now)
        await callback.message.answer(
            "📸 Hozircha ko‘rsatadigan boshqa xotira yo‘q.\n\n"
            f"Yig‘ilgan rasmlar: {total}, shundan 30 kundan eskisi: {old}.")
        await callback.answer()
        return
    await callback.answer("🙈 Bu rasm boshqa chiqmaydi" if action == "hide" else None)
    await memories.send_memory(bot, callback.message.chat.id, photo, now, memory_keyboard(photo.id))


@dp.message(F.photo, F.chat.id.cast(str) == GROUP_CHAT_ID)
async def collect_group_photo(message: Message,):
    if message.from_user and message.from_user.is_bot:
        return
    author = message.from_user.full_name if message.from_user else ""
    await memories.save_group_photo(
        message.message_id, message.photo[-1].file_id, author, message.caption or "", message.date)

# ==================================================
# MAIN
# ==================================================

async def main():
    logging.basicConfig(level=logging.INFO)
    print("==================================")
    print("🤖 Bot ishga tushmoqda...")
    print("🎂 Birthday scheduler ishga tushmoqda...")
    print("==================================")
    if not (await bot.me()).can_read_all_group_messages:
        print("⚠️ Privacy mode yoqiq: bot guruhda admin bo'lmasa, yangi rasmlarni ko'rmaydi.")
    scheduler_task = asyncio.gather(birthday_notification_loop(bot), memories.memory_loop(bot))
    try:
        await dp.start_polling(bot)
    finally:
        scheduler_task.cancel()
        try:
            await scheduler_task
        except asyncio.CancelledError:
            pass
        await bot.session.close()

# ==================================================
# RUN
# ==================================================

if __name__ == "__main__":
    asyncio.run(main())
