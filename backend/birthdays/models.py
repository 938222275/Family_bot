from django.db import models

class Birthday(models.Model):
    full_name = models.CharField(max_length=150)
    birth_date = models.DateField()
    relation = models.CharField(max_length=100, blank=True)
    photo = models.ImageField(upload_to="birthdays/", blank=True, null=True)
    # Shu odamning Telegram hisobi: profilidan o'z rasmini almashtira oladi
    user = models.OneToOneField(
        "users.FamilyUser", on_delete=models.SET_NULL, null=True, blank=True, related_name="birthday")
    # Telefoni yo'q bolaning rasmini ota-onasi almashtiradi
    guardians = models.ManyToManyField("users.FamilyUser", blank=True, related_name="children")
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
