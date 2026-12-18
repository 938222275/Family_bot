from django.db import models

class Birthday(models.Model):
    full_name = models.CharField(max_length=150)
    birth_date = models.DateField()
    relation = models.CharField(max_length=100, blank=True)
    photo = models.ImageField(upload_to="birthdays/", blank=True, null=True)
    is_active = models.BooleanField(default=True)
    last_greeting_year = models.PositiveIntegerField(null=True, blank=True)
    last_reminder_year = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.full_name} - {self.birth_date}"


class Congratulation(models.Model):
    """Guruhdagi tabrik ostida "Tabriklayman" tugmasini bosgan odam."""

    birthday = models.ForeignKey(Birthday, on_delete=models.CASCADE, related_name="congratulations")
    year = models.PositiveIntegerField()
    telegram_id = models.BigIntegerField()
    full_name = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["birthday", "year", "telegram_id"], name="one_congratulation_per_year"),
        ]

    def __str__(self):
        return f"{self.full_name} → {self.birthday.full_name} ({self.year})"


class GroupPhoto(models.Model):
    """Oila guruhiga tashlangan rasm: vaqti-vaqti bilan "Xotira" bo'lib qaytadi."""

    message_id = models.BigIntegerField(unique=True)
    # Bot o'zi ko'rgan rasmda file_id, eksportdan olinganida esa image bo'ladi
    file_id = models.CharField(max_length=255, blank=True)
    image = models.ImageField(upload_to="memories/", blank=True)
    sha256 = models.CharField(max_length=64, blank=True, db_index=True)
    author = models.CharField(max_length=150, blank=True)
    caption = models.TextField(blank=True)
    taken_at = models.DateTimeField()
    last_shared_at = models.DateTimeField(null=True, blank=True)
    is_hidden = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.author} - {self.taken_at:%d.%m.%Y}"
