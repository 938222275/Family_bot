import json
import os
import sys
import tempfile
from datetime import date, datetime, time, timedelta
from io import StringIO
from pathlib import Path
from unittest.mock import AsyncMock, patch

from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from PIL import Image

# "bot" paketi backend papkasidan tashqarida
sys.path.append(str(Path(__file__).resolve().parents[2]))

from birthdays.models import Birthday, GroupPhoto  # noqa: E402
from bot.services import birthday_notifications as notifications, memories  # noqa: E402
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


class MemoryTests(TestCase):
    sunday = datetime(2026, 12, 20, 12, 0, tzinfo=TASHKENT_TZ)

    def setUp(self):
        closer = patch("bot.services.db.close_old_connections")
        closer.start()
        self.addCleanup(closer.stop)
        self.bot = AsyncMock()

    async def add(self, number, taken_at, **extra):
        return await GroupPhoto.objects.acreate(message_id=number, file_id=f"f{number}", taken_at=taken_at, **extra)

    async def test_one_old_photo_each_sunday(self):
        await self.add(1, self.sunday - timedelta(days=200), author="Ali <b>")
        await self.add(2, self.sunday - timedelta(days=3))
        await self.add(3, self.sunday - timedelta(days=300), is_hidden=True)
        noon = time(12, 0)
        for now in (self.sunday - timedelta(days=1), self.sunday - timedelta(minutes=1)):
            self.assertFalse(await memories.share_if_due(self.bot, -1, now, noon))
        self.assertTrue(await memories.share_if_due(self.bot, -1, self.sunday, noon))
        self.assertFalse(await memories.share_if_due(self.bot, -1, self.sunday + timedelta(minutes=1), noon))
        self.assertFalse(await memories.share_if_due(self.bot, -1, self.sunday + timedelta(days=7), noon))
        sent = self.bot.send_photo.await_args.kwargs
        self.assertEqual(sent["photo"], "f1")
        self.assertIn("Ali &lt;b&gt;", sent["caption"])

    async def test_same_day_of_past_years_comes_first(self):
        for number in range(1, 6):
            await self.add(number, self.sunday - timedelta(days=40 + number))
        best = await self.add(9, self.sunday.replace(year=2023))
        picked = await memories.pick_photo(self.sunday)
        self.assertEqual(picked.id, best.id)
        self.assertIn("3 YIL OLDIN", memories.memory_text(picked, self.sunday))

    def test_import_sorts_out_bad_photos(self):
        with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as media:
            for name, color, size in (("a", "red", 600), ("copy", "red", 600), ("small", "blue", 90), ("bot", "green", 600)):
                Image.new("RGB", (size, size), color).save(f"{folder}/{name}.jpg")
            files = ["a.jpg", "copy.jpg", "small.jpg", "bot.jpg", "(File not included)", "../../secret.jpg"]
            messages = [
                {"id": i, "photo": f, "from": "Ali", "from_id": "user5" if f == "bot.jpg" else "user1",
                 "date_unixtime": "1600000000", "text": ["Salom ", {"type": "bold", "text": "oila"}]}
                for i, f in enumerate(files, 1)
            ]
            export = {"id": 77, "name": "Oila", "messages": messages + [{"id": 50, "text": "rasmsiz"}]}
            Path(folder, "result.json").write_text(json.dumps(export), encoding="utf-8")
            with override_settings(MEDIA_ROOT=media), patch.dict(os.environ, GROUP_CHAT_ID="-10077", BOT_TOKEN="5:x"):
                for _ in range(2):  # qayta import takror qo'shmaydi
                    call_command("import_photos", folder, stdout=StringIO())
                os.environ["GROUP_CHAT_ID"] = "-10078"
                with self.assertRaises(CommandError):
                    call_command("import_photos", folder, stdout=StringIO())
            self.assertEqual(GroupPhoto.objects.get().caption, "Salom oila")
