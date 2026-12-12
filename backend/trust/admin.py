from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from . import actions
from .models import Check, Report, Review


@admin.register(Check)
class CheckAdmin(admin.ModelAdmin):
    """Open the document, pick Approved or Not accepted, write a note if needed, and save. The person hears about it."""
    list_display = ['profile', 'kind', 'item', 'status', 'created_at', 'decided_by']
    list_filter = ['status', 'kind']
    search_fields = ['profile__agent_name', 'profile__email']
    readonly_fields = ['profile', 'kind', 'building', 'listing', 'open_document', 'created_at', 'decided_at', 'decided_by']
    fields = ['profile', 'kind', 'building', 'listing', 'open_document', 'status', 'note', 'created_at', 'decided_at', 'decided_by']

    def has_add_permission(self, request):
        return False

    @admin.display(description='Document')
    def open_document(self, check):
        if not check.document:
            return 'Deleted, 30 days after the decision'
        return format_html('<a href="{}" target="_blank">Open the document</a>', reverse('trust:document', args=[check.id]))

    def save_model(self, request, obj, form, change):
        if 'status' in form.changed_data and obj.status != Check.SENT:
            actions.decide(obj, obj.status == Check.APPROVED, request.user, obj.note)
        else:
            super().save_model(request, obj, form, change)


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['item', 'user', 'property_stars', 'agent_stars', 'text', 'hidden', 'created_at']
    list_filter = ['hidden', 'property_stars', 'agent_stars']
    list_editable = ['hidden']
    search_fields = ['text', 'user__email', 'agent__agent_name']
    raw_id_fields = ['user', 'agent', 'room', 'listing']


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = ['item', 'reason', 'text', 'email', 'status', 'created_at']
    list_filter = ['status', 'reason']
    raw_id_fields = ['user', 'room', 'listing', 'agent']
    actions = ['take_down', 'fine']

    @admin.action(description='Take it off the site')
    def take_down(self, request, queryset):
        for report in queryset.filter(status=Report.OPEN):
            actions.take_down(report)
        self.message_user(request, 'Taken off the site. Approve it again if it was a mistake.')

    @admin.action(description='Nothing is wrong')
    def fine(self, request, queryset):
        queryset.update(status=Report.FINE)
