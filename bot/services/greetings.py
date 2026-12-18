"""Guruhga yuboriladigan matnlar.

Qarindoshlik ("Akam", "Tog‘am") ma'lumotni kirituvchi odamga nisbatan yoziladi.
Guruhdagi boshqalar uchun u noto'g'ri bo'lgani sababli bu matnlarga qo'shilmaydi.
"""

from html import escape

ADULT_WISHES = [
    (
        "Bugun oilamizda quvonchli kun! Siz borligingiz uchun "
        "dasturxonimiz fayzli, davramiz iliq. 🤍\n\n"
        "🌿 Sihat-salomatligingiz mustahkam bo‘lsin\n"
        "🏡 Xonadoningizdan baraka va kulgi arimasin\n"
        "✨ Ezgu niyatlaringiz birin-ketin ro‘yobga chiqsin"
    ),
    (
        "Yangi yoshingiz hayotingizga yangi quvonchlar, yaxshi xabarlar "
        "va unutilmas kunlar olib kelsin! 🌷\n\n"
        "💪 Taningiz sog‘, kayfiyatingiz chog‘ bo‘lsin\n"
        "🤲 Rizqingiz keng, ishlaringiz barakali bo‘lsin\n"
        "❤️ Yaqinlaringiz mehri doim yoningizda bo‘lsin"
    ),
    (
        "Shunday yaxshi inson bizning oilamizda ekanidan "
        "chin dildan xursandmiz! 🌸\n\n"
        "☀️ Har tongingiz yaxshi kayfiyat bilan boshlansin\n"
        "🕊 Ko‘nglingiz tinch, yo‘lingiz ochiq bo‘lsin\n"
        "🌟 Uzoq umr va cheksiz baxt hamrohingiz bo‘lsin"
    ),
]

CHILD_WISHES = [
    (
        "Oilamizning quvonchi, kulgusi uyimizni to‘ldiradigan "
        "shirintoyimiz yana bir yoshga ulg‘aydi! 🎈\n\n"
        "🌱 Sog‘lom va baquvvat bo‘lib ulg‘aying\n"
        "📚 Bilimli, odobli va mehribon inson bo‘ling\n"
        "🚀 Eng katta orzularingiz ham ushalsin"
    ),
    (
        "Bugun sovg‘alar, shirinliklar va quvnoq kulgular kuni! 🧁\n\n"
        "😄 Yuzingizdan tabassum arimasin\n"
        "⭐️ Har kuningiz yangi kashfiyotlarga boy bo‘lsin\n"
        "🤗 Ota-onangiz baxtiga doim sog‘-omon bo‘ling"
    ),
]


def turning_age(birthday, year):
    """Shu yilgi tug'ilgan kunda to'ladigan yosh (hali 1 ga to'lmagan bo'lsa None)."""
    age = year - birthday["birth_date"].year
    return age if age > 0 else None


def greeting_text(birthday, year):
    age = turning_age(birthday, year)
    wishes = CHILD_WISHES if age and age < 18 else ADULT_WISHES
    # Har yili va har bir odamga boshqa tilak tushadi
    wish = wishes[(birthday["id"] + year) % len(wishes)]
    age_line = f"🎈 <b>{age} yosh</b> muborak!\n" if age else ""

    return (
        "🎉 <b>TUG‘ILGAN KUNINGIZ MUBORAK!</b> 🎉\n\n"
        f"🎂 Aziz <b>{escape(birthday['full_name'])}</b>!\n"
        f"{age_line}\n"
        f"{wish}\n\n"
        "💐 <i>Mehr va ehtirom bilan, oilangiz</i> ❤️"
    )


def reminder_text(birthday, year):
    age = turning_age(birthday, year)
    age_line = f"🎈 <b>{age} yosh</b>ga to‘ladi.\n" if age else ""
    return (
        "🔔 <b>ERTAGA TUG‘ILGAN KUN!</b>\n\n"
        f"🎂 Ertaga <b>{escape(birthday['full_name'])}</b>ning tug‘ilgan kuni.\n"
        f"{age_line}\n"
        "🎁 Sovg‘a va iliq tilaklaringizni tayyorlab qo‘ying! ❤️"
    )
