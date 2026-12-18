"""Shaxsiy profil: tug'ilgan kunini topish va tabrik rasmini almashtirish."""

import logging
from html import escape
from io import BytesIO

from aiogram import Bot, F, Router
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, Message

from bot.keyboards.admin import preview_button
from bot.keyboards.profile import cancel_my_photo, link_list_keyboard, link_request_keyboard, profile_keyboard
from bot.services import profiles
from bot.services.birthday_notifications import send_card
from bot.services.dates import celebration_date, today_tashkent
from bot.services.users import get_or_create_user, super_admin_id

router = Router()

ROLE_NAMES = {"USER": "Oddiy foydalanuvchi", "ADMIN": "Admin", "SUPER_ADMIN": "Super admin"}


class MyPhotoState(StatesGroup):
    waiting_photo = State()


def next_birthday(birth_date):
    today = today_tashkent()
    day = celebration_date(birth_date, today.year)
    return day if day >= today else celebration_date(birth_date, today.year + 1)


async def send_profile(message: Message):
    user, _ = await get_or_create_user(message.from_user.id, message.from_user.full_name)
    birthday = await profiles.get_my_birthday(user.telegram_id)
    text = (
        "👤 <b>MENING PROFILIM</b>\n\n"
        f"📝 Ism: <b>{escape(user.full_name)}</b>\n"
        f"📱 Telefon: <b>{escape(user.phone or 'Kiritilmagan')}</b>\n"
        f"🆔 Telegram ID: <code>{user.telegram_id}</code>\n"
        f"👤 Rol: <b>{ROLE_NAMES.get(user.role, user.role)}</b>\n"
    )
    if birthday:
        days = (next_birthday(birthday["birth_date"]) - today_tashkent()).days
        text += (
            f"\n🎂 Tug‘ilgan kun: <b>{birthday['birth_date']:%d.%m.%Y}</b>\n"
            + ("🎉 <b>Bugun sizning kuningiz!</b>" if days == 0 else f"⏳ Bayramingizgacha <b>{days} kun</b>")
        )
    else:
        text += "\nTabrik rasmingizni o‘zingiz tanlash uchun avval ro‘yxatdan o‘zingizni toping 👇"
    # Guruhda tugmalar chiqmaydi: rasm faqat shaxsiy chatda almashtiriladi
    keyboard = profile_keyboard(bool(birthday)) if message.chat.type == "private" else None
    await message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.message(F.text == "👤 Mening profilim")
async def my_profile(message: Message):
    await send_profile(message)

# ==================================================
# LINK
# ==================================================

@router.callback_query(F.data.regexp(r"^link_list_\d+$"))
async def link_list(callback: CallbackQuery):
    birthdays = await profiles.get_unlinked()
    if not birthdays:
        await callback.answer("Ro‘yxatda bo‘sh ism qolmagan. Adminga yozing.", show_alert=True)
        return
    keyboard = link_list_keyboard(birthdays, int(callback.data.split("_")[-1]))
    text = "🔎 <b>Ro‘yxatdan o‘zingizni tanlang:</b>"
    await callback.answer()
    if (callback.message.text or "").startswith("🔎"):
        await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")
    else:
        await callback.message.answer(text, reply_markup=keyboard, parse_mode="HTML")


@router.callback_query(F.data.regexp(r"^link_pick_\d+$"))
async def link_pick(callback: CallbackQuery, bot: Bot):
    telegram_id, birthday_id = callback.from_user.id, int(callback.data.split("_")[-1])
    request = await profiles.get_link_request(telegram_id, birthday_id)
    if not request:
        await callback.answer("❌ Bu ism band yoki o‘chirilgan.", show_alert=True)
        return
    user_id, user_name, birthday_name = request

    if telegram_id == super_admin_id():
        await profiles.link_birthday(user_id, birthday_id)
        await callback.answer()
        await callback.message.edit_text(
            f"✅ Siz — <b>{escape(birthday_name)}</b>. Endi rasmingizni tanlang:",
            reply_markup=profile_keyboard(True), parse_mode="HTML")
        return
    try:
        await bot.send_message(
            super_admin_id(),
            "🔗 <b>BU O‘SHA ODAMMI?</b>\n\n"
            f"👤 <a href=\"tg://user?id={telegram_id}\">{escape(user_name)}</a> o‘zini ro‘yxatdagi "
            f"<b>{escape(birthday_name)}</b> deb ko‘rsatdi.\n\n"
            "Tasdiqlasangiz, u o‘z tabrik rasmini almashtira oladi.",
            reply_markup=link_request_keyboard(user_id, birthday_id), parse_mode="HTML")
    except TelegramAPIError as e:
        print(f"⚠️ Tasdiq so‘rovi yuborilmadi: {e}")
        await callback.answer("❌ Adminga xabar yuborilmadi. Keyinroq urinib ko‘ring.", show_alert=True)
        return
    await callback.answer()
    await callback.message.edit_text("⏳ So‘rov adminga yuborildi. Tasdiqlangach, sizga xabar keladi.")


@router.callback_query(F.data.regexp(r"^link_(yes|no)_\d+_\d+$"))
async def link_decide(callback: CallbackQuery, bot: Bot):
    if callback.from_user.id != super_admin_id():
        await callback.answer("❌ Faqat SUPER ADMIN.", show_alert=True)
        return
    _, answer, user_id, birthday_id = callback.data.split("_")
    await callback.answer()
    if answer == "yes":
        result = await profiles.link_birthday(int(user_id), int(birthday_id))
        if not result:
            await callback.message.edit_text("❌ Bog‘lab bo‘lmadi: bu ism allaqachon band yoki o‘chirilgan.")
            return
        telegram_id, name = result
        await callback.message.edit_text(f"✅ <b>{escape(name)}</b> tasdiqlandi.", parse_mode="HTML")
        text, keyboard = "✅ Admin tasdiqladi! Endi tabrik rasmingizni o‘zingiz tanlaysiz:", profile_keyboard(True)
    else:
        telegram_id = await profiles.get_telegram_id(int(user_id))
        await callback.message.edit_text("❌ So‘rov rad etildi.")
        text, keyboard = "❌ Admin so‘rovni tasdiqlamadi. Ismni to‘g‘ri tanlaganingizni tekshiring.", profile_keyboard(False)
    try:
        await bot.send_message(telegram_id, text, reply_markup=keyboard)
    except TelegramAPIError as e:
        print(f"⚠️ Foydalanuvchiga xabar yuborilmadi: {e}")

# ==================================================
# PHOTO
# ==================================================

async def send_my_card(bot, chat_id, birthday):
    await send_card(bot, chat_id, birthday, next_birthday(birthday["birth_date"]).year)


@router.callback_query(F.data == "my_preview")
async def my_preview(callback: CallbackQuery, bot: Bot):
    birthday = await profiles.get_my_birthday(callback.from_user.id)
    if not birthday:
        await callback.answer("❌ Avval ro‘yxatdan o‘zingizni toping.", show_alert=True)
        return
    await callback.answer("🎬 Tabrik tayyorlanmoqda...")
    await send_my_card(bot, callback.message.chat.id, birthday)


@router.callback_query(F.data == "my_photo")
async def my_photo(callback: CallbackQuery, state: FSMContext):
    if not await profiles.get_my_birthday(callback.from_user.id):
        await callback.answer("❌ Avval ro‘yxatdan o‘zingizni toping.", show_alert=True)
        return
    await state.set_state(MyPhotoState.waiting_photo)
    await callback.answer()
    await callback.message.answer(
        "🖼 <b>O‘zingizga yoqqan rasmni yuboring</b>\n\n"
        "Yuzingiz aniq ko‘ringani yaxshi: rasm doira ichiga joylanadi.",
        reply_markup=cancel_my_photo(), parse_mode="HTML")


@router.callback_query(F.data == "cancel_my_photo")
async def cancel_photo(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.answer()
    await callback.message.edit_text("👌 Rasm o‘zgartirilmadi.")


@router.message(MyPhotoState.waiting_photo, F.photo)
async def save_my_photo(message: Message, state: FSMContext, bot: Bot):
    await state.clear()  # albom yuborilsa, faqat birinchi rasm olinadi
    try:
        data = BytesIO()
        await bot.download(message.photo[-1], destination=data)
        birthday = await profiles.change_my_photo(message.from_user.id, data.getvalue())
    except Exception:
        logging.exception("Profil rasmini saqlash xatosi")
        await state.set_state(MyPhotoState.waiting_photo)
        await message.answer("❌ Rasm saqlanmadi. Qayta yuboring.", reply_markup=cancel_my_photo())
        return
    if not birthday:
        await message.answer("❌ Tug‘ilgan kuningiz ro‘yxatdan topilmadi. Adminga yozing.")
        return
    await message.answer("✅ Rasm saqlandi! Tabrigingiz mana shunday chiqadi 👇")
    await send_my_card(bot, message.chat.id, birthday)
    if message.from_user.id != super_admin_id():
        try:
            await bot.send_message(
                super_admin_id(), f"🖼 <b>{escape(birthday['full_name'])}</b> tabrik rasmini almashtirdi.",
                reply_markup=preview_button(birthday["id"]), parse_mode="HTML")
        except TelegramAPIError as e:
            print(f"⚠️ Super adminga xabar yuborilmadi: {e}")


@router.message(MyPhotoState.waiting_photo)
async def my_photo_invalid(message: Message):
    await message.answer(
        "❌ Iltimos, <b>rasm</b> yuboring (fayl qilib emas).", reply_markup=cancel_my_photo(), parse_mode="HTML")
