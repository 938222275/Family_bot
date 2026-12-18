from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

PAGE_SIZE = 20


def profile_keyboard(linked):
    if linked:
        rows = [
            [InlineKeyboardButton(text="🖼 Tabrik rasmimni almashtirish", callback_data="my_photo")],
            [InlineKeyboardButton(text="🎬 Tabrigimni ko‘rish", callback_data="my_preview")],
        ]
    else:
        rows = [[InlineKeyboardButton(text="🔎 Ro‘yxatdan o‘zimni topish", callback_data="link_list_0")]]
    return InlineKeyboardMarkup(inline_keyboard=rows)


def link_list_keyboard(birthdays, page):
    start = page * PAGE_SIZE
    buttons = [
        InlineKeyboardButton(text=b["full_name"], callback_data=f"link_pick_{b['id']}")
        for b in birthdays[start:start + PAGE_SIZE]
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    arrows = []
    if page > 0:
        arrows.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"link_list_{page - 1}"))
    if start + PAGE_SIZE < len(birthdays):
        arrows.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"link_list_{page + 1}"))
    if arrows:
        rows.append(arrows)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def link_request_keyboard(user_id, birthday_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="✅ Ha, bu o‘sha", callback_data=f"link_yes_{user_id}_{birthday_id}"),
            InlineKeyboardButton(text="❌ Yo‘q", callback_data=f"link_no_{user_id}_{birthday_id}"),
        ]]
    )


def cancel_my_photo():
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_my_photo")]]
    )
