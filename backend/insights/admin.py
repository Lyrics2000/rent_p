from django.contrib import admin

from .models import DayCount


@admin.register(DayCount)
class DayCountAdmin(admin.ModelAdmin):
    list_display = ['day', 'kind', 'number', 'room', 'listing', 'agent']
    list_filter = ['kind', 'day']
    list_select_related = ['room__building', 'listing', 'agent']
    raw_id_fields = ['room', 'listing', 'agent']
