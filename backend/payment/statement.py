"""What a customer has paid for: rooms they rent, and land, homes and business space they rent or buy."""
from homepage.models import BookingRequest, Listing

from .models import RoomPayment


def describe(item, payments, booked=False, agreed=None):
    """One property of a customer, with its payments (newest first) and what they add up to."""
    paid = [payment for payment in payments if payment.status == RoomPayment.PAID]
    total = sum(payment.amount for payment in paid)
    buying = isinstance(item, Listing) and item.offer == Listing.SALE
    price = (agreed or item.price) if buying else None
    left = max(price - total, 0) if buying else 0
    renting = item.taken if isinstance(item, Listing) else item.paid

    if not paid and not booked:
        badge = 'Payment not confirmed'
    elif buying and not paid:
        badge = 'Booked'
    elif buying:
        badge = 'Paying in instalments' if left else 'Paid in full'
    elif renting:
        badge = 'Leasing' if isinstance(item, Listing) and item.category == Listing.LAND else 'Renting'
    else:
        badge = 'Past rental'

    card = item.card
    return {
        'item': item,
        'key': card['key'],
        'card': card,
        'url': card['url'] if isinstance(item, Listing) else item.get_absolute_room_paid_detailed_url(),
        'type': (item.size_text or item.get_kind_display()) if isinstance(item, Listing) else item.room_type,
        'badge': badge,
        'payments': payments,
        'total': total,
        'buying': buying,
        'price': price,
        'left': left,
        'percent': min(100, round(total / price * 100)) if price else 0,
        'first_paid': paid[-1].paid_on if paid else None,
        'last_paid': paid[0].paid_on if paid else None,
    }


def paid_properties(user):
    """Every property with payments, the latest first."""
    payments = RoomPayment.objects.filter(user=user).select_related('room__building__l_name', 'listing__l_name')
    groups = {}
    for payment in payments:
        groups.setdefault((payment.room_id, payment.listing_id), []).append(payment)
    agreed = dict(user.reservations.filter(status='accepted').exclude(listing=None).values_list('listing_id', 'price'))
    return [describe(group[0].item, group, agreed=agreed.get(group[0].listing_id)) for group in groups.values()]


def customer_properties(user):
    """The same, followed by what was booked but has no payment on the statement."""
    entries = paid_properties(user)
    known = {entry['key']: entry for entry in entries}
    for booking in BookingRequest.objects.filter(user=user).select_related('room__building__l_name').order_by('-paid', '-id'):
        key = booking.room.card['key']
        if key not in known:
            known[key] = describe(booking.room, [], booking.paid)
            entries.append(known[key])
    for reservation in user.reservations.filter(status='accepted').select_related('room__building__l_name', 'listing__l_name'):
        key = reservation.item.card['key']
        if key not in known:
            known[key] = describe(reservation.item, [], booked=True)
            entries.append(known[key])
    return entries
