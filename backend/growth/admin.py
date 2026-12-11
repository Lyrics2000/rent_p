from django.contrib import admin

from .models import SavedSearch


@admin.register(SavedSearch)
class SavedSearchAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'user', 'email', 'checked_at', 'created_at']
    list_filter = ['category', 'email']
    search_fields = ['user__email']
    raw_id_fields = ['user']
