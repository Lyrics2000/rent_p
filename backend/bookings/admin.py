from django.contrib import admin

from .models import AgentHire, Reservation


class ReservationAdmin(admin.ModelAdmin):
    """Only for looking. Accepting also changes the property and the statement, which happens in the workspace."""
    list_display = ['item', 'user', 'status', 'deposit', 'phone', 'created_at']
    list_filter = ['status']
    search_fields = ['user__email', 'room__building__building_name', 'listing__title']

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


class AgentHireAdmin(ReservationAdmin):
    list_display = ['item', 'owner', 'agent', 'status', 'commission', 'created_at']
    search_fields = ['owner__agent_name', 'agent__agent_name', 'listing__title', 'building__building_name']


admin.site.register(Reservation, ReservationAdmin)
admin.site.register(AgentHire, AgentHireAdmin)
