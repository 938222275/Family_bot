from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

PAGE_SIZE = 20


def profile_keyboard(linked, children=()):
    if linked:
        rows = [
            [InlineKeyboardButton(text="🖼 Tabrik rasmimni almashtirish", callback_data="my_photo")],
            [InlineKeyboardButton(text="🎬 Tabrigimni ko‘rish", callback_data="my_preview")],
        ]
    else:
        rows = [[InlineKeyboardButton(text="🔎 Ro‘yxatdan o‘zimni topish", callback_data="link_list_0")]]
    for child in children:
        rows.append([
            InlineKeyboardButton(text=f"🖼 {child['full_name']}", callback_data=f"photo_{child['id']}"),
            InlineKeyboardButton(text="🎬 Ko‘rish", callback_data=f"show_{child['id']}"),
        ])
    rows.append([InlineKeyboardButton(text="👶 Farzandimni qo‘shish", callback_data="kid_list_0")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def link_list_keyboard(birthdays, page, kind):
    """kind: link - odamning o'zi, kid - farzandi."""
    start = page * PAGE_SIZE
    buttons = [
        InlineKeyboardButton(text=b["full_name"], callback_data=f"{kind}_pick_{b['id']}")
        for b in birthdays[start:start + PAGE_SIZE]
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    arrows = []
    if page > 0:
        arrows.append(InlineKeyboardButton(text="⬅️ Oldingi", callback_data=f"{kind}_list_{page - 1}"))
    if start + PAGE_SIZE < len(birthdays):
        arrows.append(InlineKeyboardButton(text="Keyingi ➡️", callback_data=f"{kind}_list_{page + 1}"))
    if arrows:
        rows.append(arrows)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def link_request_keyboard(user_id, birthday_id, kind):
    return InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(text="✅ Ha, to‘g‘ri", callback_data=f"{kind}_yes_{user_id}_{birthday_id}"),
            InlineKeyboardButton(text="❌ Yo‘q", callback_data=f"{kind}_no_{user_id}_{birthday_id}"),
        ]]
    )


def cancel_my_photo():
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_my_photo")]]
    )
