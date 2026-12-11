from django.contrib import admin
from leaflet.admin import LeafletGeoAdmin

from .models import Agent, User


class UserAdmin(admin.ModelAdmin):
    list_display = ['email', 'name', 'role', 'country', 'newsletter', 'is_active', 'date_joined']
    list_filter = ['role', 'newsletter', 'is_active', 'country']
    search_fields = ['email', 'name', 'phone']
    exclude = ['password']  # people set their own, with Forgot password


class AgentAdmin(LeafletGeoAdmin):
    """Approve a profile here once its details are checked."""
    list_display = ['agent_name', 'kind', 'company', 'licence_number', 'mobile_number', 'email', 'approved']
    list_filter = ['approved', 'user__role']
    list_editable = ['approved']
    search_fields = ['agent_name', 'company', 'email']
    raw_id_fields = ['user']

    def save_model(self, request, obj, form, change):
        from bookings.actions import tell_manager
        super().save_model(request, obj, form, change)
        if 'approved' in form.changed_data and obj.approved:
            tell_manager(obj, 'Your profile is approved', 'Your profile is approved and shows on the site.', '/workspace/', 'fa-check-circle')


admin.site.register(User, UserAdmin)
admin.site.register(Agent, AgentAdmin)
