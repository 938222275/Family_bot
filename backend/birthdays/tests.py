import sys
from datetime import date, datetime, time
from pathlib import Path
from unittest.mock import AsyncMock, patch

from django.test import TestCase

# "bot" paketi backend papkasidan tashqarida
sys.path.append(str(Path(__file__).resolve().parents[2]))

from birthdays.models import Birthday  # noqa: E402
from users.models import FamilyUser  # noqa: E402
from bot.services import birthday_notifications as notifications, profiles  # noqa: E402
from bot.services.dates import TASHKENT_TZ, celebration_date  # noqa: E402
from bot.services.greetings import greeting_text  # noqa: E402


class NotificationTests(TestCase):
    def setUp(self):
        notifications._sent.clear()
        self.bot = AsyncMock()
        renderer = patch.object(notifications, "render_card", return_value=b"mp4")
        self.render = renderer.start()
        self.addCleanup(renderer.stop)
        # TestCase tranzaksiya ichida ishlaydi, u yerda ulanishni yopib bo'lmaydi
        closer = patch("bot.services.db.close_old_connections")
        closer.start()
        self.addCleanup(closer.stop)

    async def run_at(self, *moment):
        now = datetime(*moment, tzinfo=TASHKENT_TZ)
        return await notifications.run_due(self.bot, -1, now, time(6, 0), time(20, 0))

    async def add(self, birth_date, name="Ali"):
        return await Birthday.objects.acreate(full_name=name, birth_date=birth_date, relation="Akam")

    async def test_sent_once_from_six_o_clock(self):
        await self.add(date(1990, 5, 10))
        await self.run_at(2027, 5, 10, 5, 59)
        self.bot.send_animation.assert_not_awaited()
        await self.run_at(2027, 5, 10, 6, 0)
        notifications._sent.clear()  # bot qayta ishga tushdi
        await self.run_at(2027, 5, 10, 6, 1)
        self.assertEqual(self.bot.send_animation.await_count, 1)

    async def test_sent_late_if_bot_was_down(self):
        await self.add(date(1990, 5, 10))
        await self.run_at(2027, 5, 10, 9, 30)
        self.assertEqual(self.bot.send_animation.await_count, 1)

    async def test_failed_send_is_retried(self):
        await self.add(date(1990, 5, 10))
        self.bot.send_animation.side_effect = [OSError("tarmoq"), None]
        self.assertFalse(await self.run_at(2027, 5, 10, 6, 0))
        self.assertTrue(await self.run_at(2027, 5, 10, 6, 5))
        self.assertEqual(self.bot.send_animation.await_count, 2)

    async def test_leap_day_is_celebrated_every_year(self):
        await self.add(date(2000, 2, 29))
        await self.run_at(2027, 2, 28, 6, 0)
        self.assertEqual(self.bot.send_animation.await_count, 1)
        await self.run_at(2028, 2, 28, 6, 0)
        self.assertEqual(self.bot.send_animation.await_count, 1)
        await self.run_at(2028, 2, 29, 6, 0)
        self.assertEqual(self.bot.send_animation.await_count, 2)

    async def test_reminder_crosses_new_year(self):
        await self.add(date(1990, 1, 1))
        await self.run_at(2026, 12, 31, 20, 0)
        await self.run_at(2026, 12, 31, 20, 1)
        self.assertEqual(self.bot.send_message.await_count, 1)
        text = self.bot.send_message.await_args.kwargs["text"]
        self.assertIn("ERTAGA", text)
        self.assertIn("37 yosh", text)

    async def test_falls_back_to_text_without_animation(self):
        await self.add(date(1990, 5, 10))
        self.render.side_effect = RuntimeError("ffmpeg")
        self.assertTrue(await self.run_at(2027, 5, 10, 6, 0))
        self.bot.send_animation.assert_not_awaited()
        self.assertIn("MUBORAK", self.bot.send_message.await_args_list[0].kwargs["text"])

    def test_real_card_is_mp4(self):
        from bot.services.card import render_card
        self.assertEqual(render_card("Ali Valiyev", None, 7, 1)[4:8], b"ftyp")

    def test_text_is_safe_and_hides_relation(self):
        for birth_year in (1990, 2020):
            for birthday_id in range(6):
                text = greeting_text(
                    {"id": birthday_id, "full_name": "<" * 150, "birth_date": date(birth_year, 5, 10), "relation": "Akam"},
                    2027,
                )
                self.assertNotIn("<<", text)
                self.assertNotIn("Akam", text)
                self.assertIn(f"<b>{2027 - birth_year} yosh</b> muborak", text)

    def test_celebration_date(self):
        self.assertEqual(celebration_date(date(2000, 2, 29), 2027), date(2027, 2, 28))
        self.assertEqual(celebration_date(date(2000, 2, 29), 2028), date(2028, 2, 29))


class ProfileTests(TestCase):
    def setUp(self):
        closer = patch("bot.services.db.close_old_connections")
        closer.start()
        self.addCleanup(closer.stop)

    async def test_birthday_has_one_owner(self):
        first = await FamilyUser.objects.acreate(telegram_id=1, full_name="A")
        second = await FamilyUser.objects.acreate(telegram_id=2, full_name="B")
        one = await Birthday.objects.acreate(full_name="Ali", birth_date=date(1990, 5, 10))
        two = await Birthday.objects.acreate(full_name="Vali", birth_date=date(1991, 5, 10))
        self.assertEqual(await profiles.link_birthday(first.id, one.id), (1, "Ali"))
        self.assertIsNone(await profiles.link_birthday(second.id, one.id))
        # Xato tanlagan odam boshqasiga o'tsa, eskisi bo'shaydi
        self.assertEqual(await profiles.link_birthday(first.id, two.id), (1, "Vali"))
        self.assertEqual((await profiles.get_my_birthday(1))["full_name"], "Vali")
        self.assertEqual([b["full_name"] for b in await profiles.get_unlinked()], ["Ali"])
        self.assertIsNone(await profiles.change_photo(2, two.id, b"x"))

    async def test_parent_manages_only_own_child(self):
        year = date.today().year
        parent = await FamilyUser.objects.acreate(telegram_id=1, full_name="Ota")
        await FamilyUser.objects.acreate(telegram_id=2, full_name="Begona")
        await FamilyUser.objects.acreate(telegram_id=3, full_name="Admin", role="ADMIN")
        child = await Birthday.objects.acreate(full_name="Bola", birth_date=date(year - 5, 1, 1))
        adult = await Birthday.objects.acreate(full_name="Katta", birth_date=date(year - 40, 1, 1))
        self.assertIsNone(await profiles.link_child(parent.id, adult.id))
        self.assertEqual(await profiles.link_child(parent.id, child.id), (1, "Bola"))
        for telegram_id, birthday, allowed in (
            (1, child, True), (1, adult, False), (2, child, False), (3, child, True), (3, adult, True),
        ):
            self.assertEqual(bool(await profiles.get_editable(telegram_id, birthday.id)), allowed)
        self.assertEqual(await profiles.get_available_children(1), [])
        self.assertEqual(len(await profiles.get_available_children(2)), 1)
