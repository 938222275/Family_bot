from aiogram.types import (InlineKeyboardMarkup, InlineKeyboardButton,)

# ==================================================
# SUPER ADMIN PANEL
# ==================================================

def super_admin_panel():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👥 Foydalanuvchilar",
                    callback_data="users",
                )
            ],
            [
                InlineKeyboardButton(
                    text="➕ Admin qo‘shish",
                    callback_data="add_admin",
                ),
                InlineKeyboardButton(
                    text="➖ Adminni olib tashlash",
                    callback_data="remove_admin",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🎂 Tug‘ilgan kunlar",
                    callback_data="admin_birthdays",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📊 Statistika",
                    callback_data="statistics",
                )
            ],
        ]
    )


# ==================================================
# ADMIN PANEL
# ==================================================

def admin_panel():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👥 Foydalanuvchilar",
                    callback_data="users",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🎂 Tug‘ilgan kunlar",
                    callback_data="admin_birthdays",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📊 Statistika",
                    callback_data="statistics",
                )
            ],
        ]
    )


# ==================================================
# ADD ADMIN CONFIRM
# ==================================================

def confirm_add_admin():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Ha, admin qilish",
                    callback_data="confirm_add_admin",
                ),
                InlineKeyboardButton(
                    text="❌ Bekor qilish",
                    callback_data="cancel_add_admin",
                ),
            ]
        ]
    )


def memory_keyboard(photo_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📤 Guruhga yuborish", callback_data=f"memory_share_{photo_id}")],
            [
                InlineKeyboardButton(text="🔄 Boshqasi", callback_data=f"memory_next_{photo_id}"),
                InlineKeyboardButton(text="🙈 Chiqmasin", callback_data=f"memory_hide_{photo_id}"),
            ],
        ]
    )


# ==================================================
# USER ACCESS
# ==================================================

def access_button(user_id, full_name, active):
    if active:
        return InlineKeyboardButton(text=f"🚫 Bloklash: {full_name}", callback_data=f"user_block_{user_id}")
    return InlineKeyboardButton(text=f"✅ Ruxsat: {full_name}", callback_data=f"user_allow_{user_id}")


def access_keyboard(users):
    return InlineKeyboardMarkup(
        inline_keyboard=[[access_button(u["id"], u["full_name"], u["is_active"])] for u in users]
    )


def preview_button(birthday_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text="🎬 Tabrikni ko‘rish", callback_data=f"preview_{birthday_id}")]]
    )


# ==================================================
# BIRTHDAY ADMIN PANEL
# ==================================================

def birthday_admin_panel():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="➕ Tug‘ilgan kun qo‘shish",
                    callback_data="add_birthday",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📋 Tug‘ilgan kunlar",
                    callback_data="birthday_list",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🎉 Bugungi tug‘ilgan kun",
                    callback_data="today_birthdays",
                )
            ],
            [
                InlineKeyboardButton(
                    text="📅 Shu oy",
                    callback_data="month_birthdays",
                )
            ],
            [InlineKeyboardButton(text="📸 Xotiralar", callback_data="memory_next_0")],
        ]
    )


# ==================================================
# CANCEL BIRTHDAY
# ==================================================

def cancel_birthday():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="❌ Bekor qilish",
                    callback_data="cancel_birthday",
                )
            ]
        ]
    )


# ==================================================
# SKIP PHOTO
# ==================================================

def skip_photo():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⏭ Rasmsiz saqlash", callback_data="skip_photo")],
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_birthday")],
        ]
    )


# ==================================================
# DELETE BIRTHDAY
# ==================================================

def delete_buttons(birthdays):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🎬 {birthday['full_name']}",
                    callback_data=f"preview_{birthday['id']}",
                ),
                InlineKeyboardButton(
                    text="🗑 O‘chirish",
                    callback_data=f"ask_delete_birthday_{birthday['id']}",
                ),
            ]
            for birthday in birthdays
        ]
    )


def confirm_delete_birthday(birthday_id):
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗑 Ha, o‘chirish",
                    callback_data=f"delete_birthday_{birthday_id}",
                ),
                InlineKeyboardButton(text="❌ Yo‘q", callback_data="keep_birthday"),
            ]
        ]
    )


# ==================================================
# RELATIONS (ma'lumotni kirituvchi odamga nisbatan)
# ==================================================

RELATIONS = {
    "ota": "Otam",
    "ona": "Onam",
    "aka": "Akam",
    "uka": "Ukam",
    "opa": "Opam",
    "singil": "Singlim",
    "turmush": "Turmush o‘rtog‘im",
    "ogil": "O‘g‘lim",
    "qiz": "Qizim",
    "jiyan": "Jiyanim",
    "bobo": "Bobom",
    "buvi": "Buvim",
    "amaki": "Amakim",
    "amma": "Ammam",
    "togam": "Tog‘am",
    "xola": "Xolam",
    "kelinoyi": "Kelinoyim",
    "pochcha": "Pochcham",
    "amakim_ogli": "Amakimning o‘g‘li",
    "amakim_qizi": "Amakimning qizi",
    "ammam_ogli": "Ammamning o‘g‘li",
    "ammam_qizi": "Ammamning qizi",
    "togam_ogli": "Tog‘amning o‘g‘li",
    "togam_qizi": "Tog‘amning qizi",
    "xolam_ogli": "Xolamning o‘g‘li",
    "xolam_qizi": "Xolamning qizi",
}


def relation_keyboard():
    buttons = [
        InlineKeyboardButton(text=text, callback_data=f"relation_{key}")
        for key, text in RELATIONS.items()
    ]
    rows = [buttons[i:i + 2] for i in range(0, len(buttons), 2)]
    rows.append([InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_birthday")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
