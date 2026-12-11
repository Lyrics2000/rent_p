from django.db import models

from account.models import Agent
from homepage.models import Listing, Room


class DayCount(models.Model):
    """How many different visitors did something with one property or profile on one day. No visitor is stored."""
    VIEW, CALL, SHARE = 'view', 'call', 'share'
    KINDS = ((VIEW, 'Opened the page'), (CALL, 'Pressed the phone number'), (SHARE, 'Shared it'))

    day = models.DateField()
    kind = models.CharField(max_length=10, choices=KINDS)
    number = models.PositiveIntegerField(default=0)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, blank=True, null=True, related_name='day_counts')
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, blank=True, null=True, related_name='day_counts')
    agent = models.ForeignKey(Agent, on_delete=models.CASCADE, blank=True, null=True, related_name='day_counts')

    class Meta:
        constraints = [models.UniqueConstraint(
            fields=['day', 'kind', 'room', 'listing', 'agent'], name='one_count_a_day', nulls_distinct=False)]

    def __str__(self):
        return f'{self.day}: {self.number} x {self.get_kind_display()}'
