"""Checking documents, reviews, reports, and spotting messages that ask for money."""
import datetime
import re

from django.db import transaction
from django.db.models import Avg, Count, Q
from django.urls import reverse
from django.utils import timezone

from account.models import User
from bookings.models import Reservation
from bookings.tell import add_note, name_of, notify, tell_manager, tell_staff
from homepage.models import BookTour, Building, Listing, Room
from payment.models import NotPossible, RoomPayment

from .models import Check, Report, Review

KEEP_DOCUMENTS = datetime.timedelta(days=30)  # after a decision nobody needs the file any more


# ---------- Documents ----------
def needed_kinds(profile):
    """What a profile has to show for its badge. Owners and developers only show who they are."""
    agent = profile.user is None or profile.user.role == User.AGENT
    return [Check.IDENTITY, Check.LICENCE] if agent else [Check.IDENTITY]


def target(item):
    return {'room': item} if isinstance(item, Room) else {'listing': item} if isinstance(item, Listing) else {'building': item}


@transaction.atomic
def send_document(profile, kind, document, item=None):
    about = target(item) if item else {'listing': None, 'building': None}
    if profile.checks.filter(kind=kind, status=Check.SENT, **about).exists():
        raise NotPossible('We are already checking this document.')
    check = Check.objects.create(profile=profile, kind=kind, document=document, **(about if item else {}))
    transaction.on_commit(lambda: tell_staff(
        f'{check} to check.', reverse('admin:trust_check_change', args=[check.id]), 'fa-user-shield'))
    return check


@transaction.atomic
def decide(check, approved, staff=None, note=''):
    """Staff have looked at the document."""
    check.status = Check.APPROVED if approved else Check.REFUSED
    check.note, check.decided_at, check.decided_by = note, timezone.now(), staff
    check.save()
    profile = check.profile
    if check.kind == Check.TITLE:
        item = check.item
        if item:
            item.title_checked_at = timezone.now() if approved else None
            item.save(update_fields=['title_checked_at', 'updated_at'])
    else:
        update_badge(profile)
    what = f'{check.get_kind_display()}{f" for {check.item}" if check.item else ""}'
    text = f'{what}: {"approved" if approved else "not accepted"}.'
    if approved and profile.verified_at and check.kind != Check.TITLE:
        text += ' Your profile now has the verified badge.'
    transaction.on_commit(lambda: tell_manager(
        profile, 'Your document is checked', add_note(text, note), reverse('workspace:verification'), 'fa-user-shield'))


def update_badge(profile):
    """Looks at the last decision about each document that is needed."""
    complete = all(
        getattr(profile.checks.filter(kind=kind).exclude(status=Check.SENT).first(), 'status', None) == Check.APPROVED
        for kind in needed_kinds(profile))
    if complete != bool(profile.verified_at):
        profile.verified_at = timezone.now() if complete else None
        profile.save(update_fields=['verified_at'])


def lose_badge(profile):
    """The name on the profile changed, so it may be someone else now."""
    if profile.verified_at:
        profile.checks.filter(kind=Check.IDENTITY, status=Check.APPROVED).update(
            status=Check.REFUSED, note='The name on your profile changed. Please send your ID again.')
        update_badge(profile)


def delete_old_documents():
    old = Check.objects.filter(decided_at__lt=timezone.now() - KEEP_DOCUMENTS).exclude(document='')
    for check in old:
        check.document.delete()


# ---------- Reviews ----------
def has_lived(user, item):
    return (item.reservations.filter(user=user, status=Reservation.ACCEPTED).exists()
            or item.payments.filter(user=user, status=RoomPayment.PAID).exclude(kind='booking').exists())


def can_review(user, item):
    """Only after a visit that took place, or a booking that was accepted. Once for each property."""
    if not user.is_authenticated or item.manager.user_id == user.id or item.reviews.filter(user=user).exists():
        return False
    visited = item.booktour_set.filter(user=user, status=BookTour.CONFIRMED, starts_at__lt=timezone.now()).exists()
    return visited or has_lived(user, item)


def add_review(user, item, property_stars, agent_stars, text):
    if not can_review(user, item):
        raise NotPossible('You can review a property once, after you visited or booked it.')
    review = Review.objects.create(
        user=user, agent=item.manager, property_stars=property_stars, agent_stars=agent_stars, text=text,
        lived_there=has_lived(user, item), **target(item))
    tell_manager(
        item.manager, 'A new review', f'{user.display_name} gave {name_of(item)} {property_stars} of 5 stars.',
        reverse('workspace:reviews'), 'fa-star')
    return review


def reviews_of(item):
    """The reviews of a property. Rooms share the reviews of their building."""
    if isinstance(item, Listing):
        found = Review.objects.filter(listing=item)
    else:
        found = Review.objects.filter(room__building=item if isinstance(item, Building) else item.building)
    return found.filter(hidden=False).select_related('user', 'agent', 'room', 'listing')


def stars(reviews, column='property_stars'):
    return reviews.aggregate(average=Avg(column), count=Count('id'))


def trust_of(request, item):
    """What the detail pages show about trust."""
    reviews = reviews_of(item)
    building = item.building if isinstance(item, Room) else item
    agent = building.agent
    return {
        'reviews': reviews[:20], 'rating': stars(reviews),
        'agent_rating': stars(agent.reviews.filter(hidden=False), 'agent_stars'),
        'can_review': not isinstance(item, Building) and can_review(request.user, item),
        'title_checked': building.title_checked_at,
        'kind': next(iter(target(item))),
    }


def ask_for_reviews():
    """The day after a visit, one notification asks how it was."""
    now = timezone.now()
    tours = BookTour.objects.filter(
        status=BookTour.CONFIRMED, review_asked=False, starts_at__lt=now - datetime.timedelta(hours=20),
        starts_at__gt=now - datetime.timedelta(days=7)).exclude(user=None)
    for tour in tours:
        if BookTour.objects.filter(id=tour.id, review_asked=False).update(review_asked=True) and can_review(tour.user, tour.item):
            kind = 'room' if tour.room_id else 'listing'
            notify(tour.user, f'How was your visit to {name_of(tour.item)}? Leave a review.',
                   reverse('trust:review', kwargs={'kind': kind, 'id': tour.item.id}), 'fa-star')


# ---------- Reports ----------
def report(item, reason, text, user=None, email=''):
    about = target(item) if isinstance(item, (Room, Listing)) else {'agent': item}
    made = Report.objects.create(reason=reason, text=text, user=user, email=email or (user.email if user else ''), **about)
    tell_staff(f'Report about {item}: {made.get_reason_display()}.', reverse('admin:trust_report_change', args=[made.id]), 'fa-flag')
    return made


def take_down(report):
    """Takes what was reported off the site. Staff can approve it again."""
    item = report.item
    if item.approved:
        item.approved = False
        item.save(update_fields=['approved'])
        tell_manager(
            getattr(item, 'manager', item), 'Taken off the site',
            f'We took {name_of(item)} off the site after a report. Contact us to clear it up.', reverse('homepage:contact'), 'fa-flag')
    Report.objects.filter(status=Report.OPEN, room=report.room, listing=report.listing, agent=report.agent).update(status=Report.TAKEN_DOWN)


# ---------- Messages that ask for money ----------
MONEY_WORDS = re.compile(
    r'pay ?bill|\btill\b|lipa na|m-?pesa|\b(send|pay|deposit|transfer|tuma|nitumie)\b.{0,40}\b(money|cash|deposit|fee|ksh|kes|shillings|pesa)\b'
    r'|western union|money ?gram|bitcoin|\busdt\b|crypto|gift card|account (number|no)\b', re.IGNORECASE | re.DOTALL)


def asks_for_money(text):
    return bool(MONEY_WORDS.search(text))
