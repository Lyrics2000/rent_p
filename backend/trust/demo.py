"""Badges, reviews and a document to check, for the demo data. Made once, by seed_demo."""
import io
import os

from django.core.files.base import ContentFile
from django.utils import timezone
from PIL import Image, ImageDraw

from account.models import Agent, User
from homepage.models import Listing, Room

from .actions import needed_kinds, target, update_badge
from .models import Check, Review

VERIFIED = ['brian.otieno@example.com', 'faith.wanjiru@example.com', 'amina.hassan@example.com', 'zawadi.njeri@example.com']
WAITING = 'grace.achieng@example.com'
CHECKED_LAND = 'DEMO-LAND-01'


def sample_document():
    picture = Image.new('RGB', (900, 560), '#eef3f0')
    draw = ImageDraw.Draw(picture)
    draw.rectangle((30, 30, 870, 530), outline='#7a9a88', width=4)
    draw.text((80, 80), 'SAMPLE ONLY. This is not a real ID.', fill='#203028', font_size=36)
    data = io.BytesIO()
    picture.save(data, 'PNG')
    return ContentFile(data.getvalue(), 'sample.png')


def create_trust():
    people = {user.email: user for user in User.objects.filter(
        email__in=[os.environ.get('DEMO_USER_EMAIL', ''), 'mercy.atieno@example.com'])}
    demo, mercy = people.get(os.environ.get('DEMO_USER_EMAIL', '')), people.get('mercy.atieno@example.com')
    if not demo or not mercy or Check.objects.exists() or Review.objects.exists():
        return

    now = timezone.now()
    for profile in Agent.objects.filter(email__in=VERIFIED):
        for kind in needed_kinds(profile):
            Check.objects.create(profile=profile, kind=kind, status=Check.APPROVED, decided_at=now)
        update_badge(profile)
    waiting = Agent.objects.filter(email=WAITING).first()
    if waiting:
        Check.objects.create(profile=waiting, kind=Check.IDENTITY, document=sample_document())
    plot = Listing.objects.filter(reference=CHECKED_LAND).first()
    if plot:
        Check.objects.create(profile=plot.manager, kind=Check.TITLE, listing=plot, status=Check.APPROVED, decided_at=now)
        Listing.objects.filter(id=plot.id).update(title_checked_at=now)

    def room(name, building):
        return Room.objects.filter(room_name=name, building__building_name=building).first()

    def listing(number):
        return Listing.objects.filter(reference=f'DEMO-{number}').first()

    for user, item, of_property, of_agent, lived, text, reply in [
        (demo, room('Penthouse', 'Westlands Court'), 5, 5, True, 'The same as in the photos. Water never ran out in my time here, and the guards know everyone by name.', 'Thank you! It was a pleasure to have you.'),
        (mercy, room('A4', 'Kilimani Heights'), 4, 5, False, 'Bright rooms and a quiet street. The lift was slow on the day I came.', ''),
        (mercy, room('W12', 'Westlands Court'), 4, 4, False, 'Good finish, close to the stage. Parking is tight in the evening.', ''),
        (mercy, listing('LAND-01'), 5, 4, False, 'We found all four beacons, and the road is as described.', 'Glad it helped. Bring your surveyor any time.'),
        (demo, listing('SALE-32'), 4, 4, False, 'A solid house in a calm estate. The garden is smaller than I thought.', ''),
    ]:
        if item:
            Review.objects.create(user=user, agent=item.manager, property_stars=of_property, agent_stars=of_agent,
                                  lived_there=lived, text=text, reply=reply, **target(item))
