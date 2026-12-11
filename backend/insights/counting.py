"""Counts visitors once a day for each property. Robots and the people behind the property do not count."""
import hashlib
import re

from django.core.cache import cache
from django.db.models import F
from django.utils import timezone

from account.limits import client_ip
from account.models import Agent
from homepage.models import Listing, Room

from .models import DayCount

ROBOTS = re.compile(r'bot|crawl|spider|slurp|preview|facebookexternalhit|whatsapp|curl|python|headless|monitor', re.I)
FIELDS = {Room: 'room', Listing: 'listing', Agent: 'agent'}


def subject_of(item):
    """What the page writes in data-subject, like listing-12."""
    return f'{FIELDS[type(item)]}-{item.pk}'


def find(subject):
    name, _, number = subject.partition('-')
    model = {field: model for model, field in FIELDS.items()}.get(name)
    if model is None or not number.isdecimal() or len(number) > 9:
        return None
    return model.objects.filter(pk=number, approved=True).first()


def is_theirs(user, item):
    if not user.is_authenticated:
        return False
    profiles = [item] if isinstance(item, Agent) else [item.manager, (item.building if isinstance(item, Room) else item).owned_by]
    return user.is_staff or any(profile and profile.user_id == user.id for profile in profiles)


def count(request, kind, item):
    browser = request.headers.get('user-agent', '')
    if not browser or ROBOTS.search(browser) or is_theirs(request.user, item):
        return
    visitor = f'user-{request.user.id}' if request.user.is_authenticated else f'{client_ip(request)} {browser}'
    today = timezone.localdate()
    key = hashlib.sha256(f'{today} {kind} {subject_of(item)} {visitor}'.encode()).hexdigest()
    if not cache.add(f'seen:{key}', 1, 24 * 60 * 60):
        return
    row, _ = DayCount.objects.get_or_create(day=today, kind=kind, **{FIELDS[type(item)]: item})
    DayCount.objects.filter(pk=row.pk).update(number=F('number') + 1)
