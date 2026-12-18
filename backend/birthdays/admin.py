from django.contrib import admin
from .models import Birthday, Congratulation, GroupPhoto

@admin.register(Birthday)
class BirthdayAdmin(admin.ModelAdmin):
    list_display = ('id', 'full_name', 'birth_date', 'relation', 'is_active')
    search_fields = ('full_name', 'relation',)
    list_filter = ('is_active',)


@admin.register(Congratulation)
class CongratulationAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'birthday', 'year', 'created_at')
    list_filter = ('year',)


@admin.register(GroupPhoto)
class GroupPhotoAdmin(admin.ModelAdmin):
    list_display = ('id', 'author', 'taken_at', 'last_shared_at', 'is_hidden')
    list_filter = ('is_hidden', 'author')
    list_editable = ('is_hidden',)
