from functools import wraps

from asgiref.sync import sync_to_async
from django.db import close_old_connections


def db_call(func):
    """Django ORM funksiyasini async qiladi.

    Bot HTTP so'rovlarsiz ishlagani uchun Django uzilgan ulanishlarni o'zi
    yopmaydi: PostgreSQL qayta ishga tushsa, bot ham xatoda qolib ketardi.
    """

    @wraps(func)
    def inner(*args, **kwargs):
        close_old_connections()
        try:
            return func(*args, **kwargs)
        finally:
            close_old_connections()

    return sync_to_async(inner)
