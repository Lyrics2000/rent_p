"""Three months of visitors for the demo data, so the dashboards have something to show. Made once, by seed_demo."""
import datetime
import random

from django.utils import timezone

from account.models import Agent
from homepage.models import Listing, Room

from .models import DayCount

DAYS = 200


def create_counts():
    people = Agent.objects.filter(email__endswith='@example.com')
    if DayCount.objects.exists() or not people.exists():
        return
    chance = random.Random(7)  # the same numbers each time
    subjects = [('room', room) for room in Room.objects.filter(building__agent__in=people, approved=True)]
    subjects += [('listing', listing) for listing in Listing.objects.filter(agent__in=people, reference__startswith='DEMO-', approved=True)]
    subjects += [('agent', profile) for profile in people.filter(approved=True)]
    today, rows = timezone.localdate(), []
    for field, item in subjects:
        usual = chance.uniform(1, 9)
        for ago in range(DAYS):
            day = today - datetime.timedelta(days=ago)
            # Busier at the weekend, and slowly growing
            views = round(usual * (1.4 if day.weekday() > 4 else 1) * (1 - ago / DAYS * .6) * chance.uniform(.4, 1.6))
            calls = sum(chance.random() < .03 for _ in range(views))
            shares = sum(chance.random() < .02 for _ in range(views))
            rows += [DayCount(day=day, kind=kind, number=number, **{field: item}) for kind, number in (
                (DayCount.VIEW, views), (DayCount.CALL, calls), (DayCount.SHARE, shares)) if number]
    DayCount.objects.bulk_create(rows, batch_size=2000)
