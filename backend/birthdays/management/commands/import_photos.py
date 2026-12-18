"""Telegram Desktop eksportidagi (JSON) guruh rasmlarini xotiralarga qo'shadi."""

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from PIL import Image

from birthdays.models import GroupPhoto

MIN_SIDE = 400  # bundan kichigi odatda stiker, belgi yoki sifatsiz rasm


def plain_text(text):
    if isinstance(text, str):
        return text
    return "".join(part if isinstance(part, str) else part.get("text", "") for part in text)


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("folder", help="result.json turgan papka")

    def handle(self, folder, **options):
        root = Path(folder).resolve()
        try:
            data = json.loads((root / "result.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise CommandError("result.json topilmadi. Eksportda format JSON tanlanganini tekshiring.")

        # Boshqa (shaxsiy) chat rasmlari adashib guruhga chiqib ketmasin
        group = os.getenv("GROUP_CHAT_ID", "").strip().removeprefix("-100").lstrip("-")
        if not group or str(data.get("id")) != group:
            raise CommandError(f"Bu eksport oila guruhiniki emas: {data.get('name')!r}")

        bot_id = "user" + os.getenv("BOT_TOKEN", "").split(":")[0]
        stats = {"added": 0, "duplicate": 0, "small": 0, "missing": 0}
        for message in data.get("messages", []):
            if not message.get("photo") or message.get("from_id") == bot_id:
                continue
            stats[self.add(root, message)] += 1
        self.stdout.write(
            f"Qo'shildi: {stats['added']}, takroriy: {stats['duplicate']}, "
            f"juda kichik: {stats['small']}, fayli yo'q yoki buzilgan: {stats['missing']}"
        )

    def add(self, root, message):
        path = (root / message["photo"]).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            return "missing"
        content = path.read_bytes()
        digest = hashlib.sha256(content).hexdigest()
        if GroupPhoto.objects.filter(message_id=message["id"]).exists() or GroupPhoto.objects.filter(sha256=digest).exists():
            return "duplicate"
        try:
            with Image.open(path) as image:
                if min(image.size) < MIN_SIDE:
                    return "small"
        except OSError:
            return "missing"
        photo = GroupPhoto(
            message_id=message["id"], sha256=digest, author=(message.get("from") or "")[:150],
            caption=plain_text(message.get("text") or "")[:500],
            taken_at=datetime.fromtimestamp(int(message["date_unixtime"]), timezone.utc),
        )
        photo.image.save(f"{message['id']}{path.suffix}", ContentFile(content), save=True)
        return "added"
