"""The numbers on the dashboards: who looked, who got in touch, and what came of it."""
import datetime
from collections import Counter
from statistics import median

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from account.models import Agent, User
from bookings.models import Conversation, Reservation
from homepage.models import BookTour, Listing, Room
from payment.models import Order, RoomPayment
from trust.models import Check, Report

from .models import DayCount

PERIODS = (7, 30, 90)


def period(text):
    return int(text) if text in map(str, PERIODS) else 30


def belongs_to(profile):
    """Rows about a property that the profile manages, or owns while an agent manages it. None is the whole site."""
    if profile is None:
        return Q()
    return (Q(room__building__agent=profile) | Q(room__building__owned_by=profile)
            | Q(listing__agent=profile) | Q(listing__owned_by=profile))


def sources(profile, start, end):
    """Each way to get in touch, with its rows between two days, the first one included."""
    hours = [timezone.make_aware(datetime.datetime.combine(day, datetime.time.min)) for day in (start, end)]
    made = Q(created_at__gte=hours[0], created_at__lt=hours[1])
    chats = Q() if profile is None else Q(agent=profile) | belongs_to(profile)
    clicks = DayCount.objects.filter(day__gte=start, day__lt=end)
    about = Q() if profile is None else belongs_to(profile) | Q(agent=profile)
    return {
        'views': clicks.filter(about, kind=DayCount.VIEW),
        'calls': clicks.filter(about, kind=DayCount.CALL),
        'shares': clicks.filter(about, kind=DayCount.SHARE),
        'tours': BookTour.objects.filter(belongs_to(profile), made),
        'bookings': Reservation.objects.filter(belongs_to(profile), made),
        'chats': Conversation.objects.filter(chats, made),
    }


LEADS = ('tours', 'bookings', 'chats', 'calls')


def per_day(rows):
    if rows.model is DayCount:
        return Counter({day: number for day, number in rows.values_list('day').annotate(Sum('number')).order_by()})
    days = rows.annotate(on=TruncDate('created_at')).values_list('on').annotate(Count('id')).order_by()
    return Counter({day: number for day, number in days})


def totals(found):
    result = {name: sum(per_day(rows).values()) for name, rows in found.items()}
    result['leads'] = sum(result[name] for name in LEADS)
    result['booked'] = found['bookings'].filter(status=Reservation.ACCEPTED).count()
    return result


def share(part, whole):
    return round(part / whole * 100, 1) if whole else None


def change(now, before):
    return round((now - before) / before * 100) if before else None


def bars(name, counts, start, days):
    """One chart: a bar for each day, or for each week when there are many days."""
    step = 7 if days > 31 else 1
    found = []
    for offset in range(0, days, step):
        first = start + datetime.timedelta(days=offset)
        last = first + datetime.timedelta(days=min(step, days - offset) - 1)
        number = sum(counts[first + datetime.timedelta(days=day)] for day in range((last - first).days + 1))
        label = f'{first.day} {first:%b}' + (f' to {last.day} {last:%b}' if last != first else '')
        found.append({'label': label, 'number': number})
    most = max(bar['number'] for bar in found)
    top = next(size for size in nice_tops() if size >= most)
    for bar in found:
        bar['height'] = round(bar['number'] / top * 100)
    return {'name': name, 'bars': found, 'top': top, 'middle': top // 2, 'every': 'week' if step == 7 else 'day'}


def nice_tops():
    size = 1
    while True:
        yield from (4 * size, 10 * size, 20 * size)
        size *= 10


def by_property(profile, found):
    """The properties with their own numbers, the most viewed first."""
    rows = {}
    for name in ('views', *LEADS):
        for field, model in (('room_id', Room), ('listing_id', Listing)):
            counted = found[name].exclude(**{field: None}).values_list(field)
            counted = counted.annotate(Sum('number') if found[name].model is DayCount else Count('id', distinct=True)).order_by()
            for key, number in counted:
                rows.setdefault((model, key), Counter())['views' if name == 'views' else 'leads'] += number
    for field, model in (('room_id', Room), ('listing_id', Listing)):
        booked = found['bookings'].filter(status=Reservation.ACCEPTED).exclude(**{field: None})
        for key, number in booked.values_list(field).annotate(Count('id', distinct=True)).order_by():
            rows.setdefault((model, key), Counter())['booked'] += number
    items = {
        **{(Room, room.id): room for room in Room.objects.filter(
            id__in=[key for model, key in rows if model is Room]).select_related('building__l_name', 'building__agent')},
        **{(Listing, listing.id): listing for listing in Listing.objects.filter(
            id__in=[key for model, key in rows if model is Listing]).select_related('l_name', 'agent')}}
    result = [{
        'card': items[key].card, 'views': numbers['views'], 'leads': numbers['leads'], 'booked': numbers['booked'],
        'rate': share(numbers['leads'], numbers['views'])} for key, numbers in rows.items() if key in items]
    return sorted(result, key=lambda row: (-row['views'], -row['leads']))


def how_long(delta):
    minutes = round(delta.total_seconds() / 60)
    if minutes < 60:
        return f'{max(minutes, 1)} min'
    if minutes < 48 * 60:
        return f'{round(minutes / 60)} hours'
    return f'{round(minutes / 60 / 24)} days'


def in_use(profile, sale):
    """How much of what a profile has is let or sold."""
    listings = Listing.objects.filter(Q(agent=profile) | Q(owned_by=profile), approved=True, offer=Listing.SALE if sale else Listing.RENT)
    taken, total = listings.filter(taken=True).count(), listings.count()
    if not sale:
        rooms = Room.objects.filter(Q(building__agent=profile) | Q(building__owned_by=profile), approved=True)
        taken, total = taken + rooms.filter(paid=True).count(), total + rooms.count()
    return f'{taken} of {total}' if total else None


def for_role(profile):
    """What matters most to this kind of profile, as (label, value, small text)."""
    tiles = []
    answers = [answered - asked for asked, answered in Reservation.objects.filter(
        Q(room__building__agent=profile) | Q(listing__agent=profile)).exclude(answered_at=None).values_list('created_at', 'answered_at')]
    answer = ('Usual answer time', how_long(median(answers)) if answers else None, 'to a booking request')
    let, sold = ('Let', in_use(profile, sale=False), 'homes and spaces for rent'), ('Sold', in_use(profile, sale=True), 'properties for sale')
    order = {'Developer': (sold, let, answer), 'Agent': (answer, let, sold)}.get(profile.kind, (let, sold, answer))
    tiles += [{'label': label, 'value': value, 'small': small} for label, value, small in order if value]
    return tiles


def money_in(profile, start, end):
    paid = RoomPayment.objects.filter(
        Q() if profile is None else Q(manager=profile) | belongs_to(profile), status=RoomPayment.PAID,
        paid_on__date__gte=start, paid_on__date__lt=end)
    return paid.aggregate(total=Sum('amount'))['total'] or 0


def report(profile, days):
    """Everything for one dashboard. Without a profile it is about the whole site."""
    end = timezone.localdate() + datetime.timedelta(days=1)
    start = end - datetime.timedelta(days=days)
    earlier = start - datetime.timedelta(days=days)
    found = sources(profile, start, end)
    now, before = totals(found), totals(sources(profile, earlier, start))
    leads = sum((per_day(found[name]) for name in LEADS), Counter())
    money, money_before = money_in(profile, start, end), money_in(profile, earlier, start)
    return {
        'days': days, 'periods': PERIODS, 'now': now,
        'views_change': change(now['views'], before['views']), 'leads_change': change(now['leads'], before['leads']),
        'booked_change': change(now['booked'], before['booked']), 'money': money, 'money_change': change(money, money_before),
        'lead_rate': share(now['leads'], now['views']), 'booked_rate': share(now['booked'], now['leads']),
        'charts': [bars('Views', per_day(found['views']), start, days), bars('Leads', leads, start, days)],
        'ways': [{'name': label, 'number': now[key]} for key, label in (
            ('tours', 'Tours asked'), ('bookings', 'Booking requests'), ('chats', 'Chats started'), ('calls', 'Phone number pressed'))],
        'shares': now['shares'], 'rows': by_property(profile, found),
    }


def whole_site(days):
    """Only for staff: who joined, what is waiting, and what Rentobay earned."""
    since = timezone.now() - datetime.timedelta(days=days)
    names = dict(User.ROLES)
    earned = Order.objects.filter(paid_at__gte=since).aggregate(total=Sum('amount'))['total'] or 0
    return {
        'people': [{'name': names[role], 'number': number} for role, number in User.objects.filter(is_active=True).values_list(
            'role').annotate(Count('id')).order_by('-id__count') if role in names],
        'joined': User.objects.filter(email_confirmed_at__gte=since).count(),
        'earned': earned,
        'on_site': Room.objects.filter(approved=True, paid=False).count() + Listing.objects.filter(approved=True, taken=False).count(),
        'waiting': [
            {'name': 'Profiles to approve', 'number': Agent.objects.filter(approved=False).count(), 'url': 'admin:account_agent_changelist'},
            {'name': 'Rooms to approve', 'number': Room.objects.filter(approved=False).count(), 'url': 'admin:homepage_room_changelist'},
            {'name': 'Listings to approve', 'number': Listing.objects.filter(approved=False).count(), 'url': 'admin:homepage_listing_changelist'},
            {'name': 'Documents to check', 'number': Check.objects.filter(status=Check.SENT).count(), 'url': 'admin:trust_check_changelist'},
            {'name': 'Reports to read', 'number': Report.objects.filter(status=Report.OPEN).count(), 'url': 'admin:trust_report_changelist'}],
    }
