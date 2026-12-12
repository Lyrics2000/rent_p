from django.db import models
from django.utils import timezone

from account.models import User
from homepage.models import BaseModel


class SavedSearch(BaseModel):
    """A search that someone wants to hear about when something new fits. growth/alerts.py does the work."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='searches')
    category = models.CharField(max_length=20)
    filters = models.JSONField(default=dict, help_text="The picked filters, like the list page sends them")
    email = models.BooleanField(default=True, help_text="Also send an email, not only a notification")
    seen = models.JSONField(default=list, editable=False, help_text="The properties they already know about")
    checked_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-id']
        verbose_name_plural = 'Saved searches'

    def __str__(self):
        from .alerts import describe
        return describe(self.category, self.filters)
