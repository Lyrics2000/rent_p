"""What happens when someone books, answers, hires or writes, and who hears about it.

Views, the admin and the demo data change tours, bookings and chats only through these functions.
"""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from homepage.common.SendEmailThread import SendEmailThread
from homepage.models import BookTour, Listing, Room
from payment.models import RoomPayment

from .models import AgentHire, Conversation, Message, Notification, Reservation

logger = logging.getLogger(__name__)


class NotPossible(Exception):
    """The message is for the visitor."""


# ---------- Telling people ----------
def push(user):
    """Asks the open pages of this user to look for news. They also look when they load, so a failure is harmless."""
    try:
        async_to_sync(get_channel_layer().group_send)(f'user-{user.id}', {'type': 'news'})
    except Exception as error:
        logger.warning('Live update not sent: %s', error)


def notify(user, text, url, icon='fa-bell'):
    Notification.objects.create(user=user, text=text[:255], url=url, icon=icon)
    push(user)


def send_email(address, subject, text, url):
    SendEmailThread(email=address, subject=subject, message=f'{text}\n\n{settings.SITE_URL}{url}\n\nRentobay').start()


def tell_customer(user, email, subject, text, url, icon):
    if user:
        notify(user, text, url, icon)
    send_email(email, subject, text, url)


def tell_manager(profile, subject, text, url, icon):
    if profile.user:
        notify(profile.user, text, url, icon)
    send_email(profile.email, subject, text, url)


def name_of(item):
    return f'{item.building.building_name} {item.room_name}' if isinstance(item, Room) else str(item)


def add_note(text, note):
    return f'{text} "{note}"' if note else text


# ---------- Tours ----------
def my_tours_url():
    return reverse('bookings:tours')


def workspace_tours_url():
    return reverse('workspace:tours')


def book_tour(item, starts_at, phone, email, user=None):
    if not item.available:
        raise NotPossible('This property is no longer available.')
    if user and item.manager.user_id == user.id:
        raise NotPossible('You manage this property yourself.')
    target = {'room': item} if isinstance(item, Room) else {'listing': item}
    tour = BookTour.objects.create(
        starts_at=starts_at, phone=phone, email=email, user=user, fee=item.tour_fee, **target)
    tell_manager(
        tour.manager, 'New tour request', f'New tour request for {name_of(item)} on {tour.when}.',
        workspace_tours_url(), 'fa-calendar-plus')
    return tour


def answer_tour(tour, answer, reply='', starts_at=None):
    """The manager confirms, declines or suggests another time."""
    if not tour.is_open:
        raise NotPossible('This tour is already over.')
    if answer == BookTour.SUGGESTED:
        tour.starts_at = starts_at
    tour.status, tour.reply = answer, reply
    tour.plan_reminder()
    tour.save()
    subject, text = {
        BookTour.CONFIRMED: ('Your tour is confirmed', f'Your tour of {name_of(tour.item)} is confirmed for {tour.when}.'),
        BookTour.SUGGESTED: ('A new time for your tour', f'New time suggested for {name_of(tour.item)}: {tour.when}.'),
        BookTour.DECLINED: ('Your tour was declined', f'Your tour of {name_of(tour.item)} was declined.'),
    }[answer]
    tell_customer(tour.user, tour.email, subject, add_note(text, reply), my_tours_url(), 'fa-calendar-check')


def change_tour(tour, action, starts_at=None):
    """The customer agrees to the suggested time, asks for another one, or cancels."""
    if not tour.is_open:
        raise NotPossible('This tour is already over.')
    if action == 'accept':
        if tour.status != BookTour.SUGGESTED:
            raise NotPossible('There is no new time to accept.')
        tour.status, text = BookTour.CONFIRMED, f'accepted {tour.when}'
    elif action == 'time':
        tour.starts_at, tour.status = starts_at, BookTour.PENDING
        text = f'asks for another time, {tour.when}'
    else:
        tour.status, text = BookTour.CANCELLED, 'cancelled the tour'
    tour.plan_reminder()
    tour.save()
    who = tour.user.display_name if tour.user else tour.email
    tell_manager(tour.manager, f'Tour of {name_of(tour.item)}', f'{who} {text} for {name_of(tour.item)}.',
                 workspace_tours_url(), 'fa-calendar-alt')


def send_due_reminders():
    due = BookTour.objects.filter(status=BookTour.CONFIRMED, remind_at__lte=timezone.now())
    count = 0
    for tour in due:
        # Claimed first, so two runs at the same time cannot both send it
        if not BookTour.objects.filter(id=tour.id, remind_at=tour.remind_at).update(remind_at=None):
            continue
        if tour.is_past:
            continue
        text = f'Reminder: tour of {name_of(tour.item)} on {tour.when}.'
        tell_customer(tour.user, tour.email, 'Your tour is coming up', add_note(text, tour.reply), my_tours_url(), 'fa-clock')
        tell_manager(tour.manager, 'A tour is coming up', text, workspace_tours_url(), 'fa-clock')
        count += 1
    return count


# ---------- Bookings ----------
def my_bookings_url():
    return reverse('bookings:bookings')


def workspace_bookings_url():
    return reverse('workspace:bookings')


@transaction.atomic
def request_booking(item, user, phone, message='', method='', receipt=''):
    """The customer has accepted the terms and, if the manager asks for one, says how the deposit was paid."""
    if not item.available:
        raise NotPossible('This property is no longer available.')
    if item.manager.user_id == user.id:
        raise NotPossible('You manage this property yourself.')
    target = {'room': item} if isinstance(item, Room) else {'listing': item}
    if user.reservations.filter(status=Reservation.REQUESTED, **target).exists():
        raise NotPossible('You have already asked to book this one. See My bookings for the answer.')
    payment = None
    if item.booking_deposit:
        payment = RoomPayment.objects.create(
            user=user, kind='booking', amount=item.booking_deposit, method=method, receipt=receipt, **target)
    reservation = Reservation.objects.create(
        user=user, phone=phone, message=message, terms=item.booking_terms, deposit=item.booking_deposit,
        payment=payment, **target)
    text = f'{user.display_name} wants to book {name_of(item)}.'
    if payment:
        text += f' Check the deposit of KSh {payment.amount:,.0f}, receipt {receipt}.'
    transaction.on_commit(lambda: tell_manager(
        item.manager, 'New booking request', text, workspace_bookings_url(), 'fa-handshake'))
    return reservation


def close_payment(reservation, status):
    if reservation.payment:
        reservation.payment.status = status
        reservation.payment.save(update_fields=['status', 'updated_at'])


@transaction.atomic
def answer_booking(reservation, accept, reply=''):
    """Accepting also says the deposit has arrived. It takes the property off the site and turns the other requests down."""
    reservation = Reservation.objects.select_for_update(of=['self']).get(id=reservation.id)
    if reservation.status != Reservation.REQUESTED:
        raise NotPossible('This request has already been answered.')
    model = Room if reservation.room_id else Listing
    item = model.objects.select_for_update(of=['self']).get(id=reservation.item.id)
    if accept and not item.available:
        raise NotPossible('This property is already taken.')

    reservation.status = Reservation.ACCEPTED if accept else Reservation.DECLINED
    reservation.reply, reservation.answered_at = reply, timezone.now()
    reservation.save()
    close_payment(reservation, RoomPayment.PAID if accept else RoomPayment.FAILED)
    if accept:
        item.set_available(False)
        others = item.reservations.filter(status=Reservation.REQUESTED)
        for other in others:
            answer_booking(other, False, 'Someone else has booked it.')
    text = f'You have booked {name_of(item)}.' if accept else f'Your booking of {name_of(item)} was declined.'
    user = reservation.user
    transaction.on_commit(lambda: tell_customer(
        user, user.email, 'Your booking is accepted' if accept else 'Your booking was declined',
        add_note(text, reply), my_bookings_url(), 'fa-handshake'))
    return reservation


@transaction.atomic
def cancel_booking(reservation, by_manager):
    """A customer can take back a request. After it is accepted only the manager can end it, which frees the property."""
    reservation = Reservation.objects.select_for_update(of=['self']).get(id=reservation.id)
    if reservation.status != (Reservation.ACCEPTED if by_manager else Reservation.REQUESTED):
        raise NotPossible('This booking can no longer be changed.')
    reservation.status = Reservation.CANCELLED
    reservation.save()
    item, user = reservation.item, reservation.user
    if by_manager:
        item.set_available(True)
        transaction.on_commit(lambda: tell_customer(
            user, user.email, 'Your booking has ended', f'Your booking of {name_of(item)} has ended.',
            my_bookings_url(), 'fa-handshake'))
    else:
        close_payment(reservation, RoomPayment.FAILED)
        transaction.on_commit(lambda: tell_manager(
            item.manager, 'Booking request taken back', f'{user.display_name} no longer wants to book {name_of(item)}.',
            workspace_bookings_url(), 'fa-handshake'))


# ---------- Owners and developers hiring an agent ----------
def hires_url():
    return reverse('workspace:hires')


def hire_agent(owner, agent, item, commission='', message=''):
    """item is a building or a listing that the owner manages now."""
    if item.agent_id != owner.agent_id:
        raise NotPossible('An agent already manages this property.')
    target = {'listing': item} if isinstance(item, Listing) else {'building': item}
    if AgentHire.objects.filter(status=AgentHire.REQUESTED, **target).exists():
        raise NotPossible('You have already asked an agent about this property.')
    hire = AgentHire.objects.create(owner=owner, agent=agent, commission=commission, message=message, **target)
    tell_manager(agent, 'A property to manage', f'{owner.agent_name} asks you to manage {item}.', hires_url(), 'fa-user-tie')
    return hire


@transaction.atomic
def answer_hire(hire, accept, reply=''):
    """Once the agent accepts, the property, its tours and its bookings go to the agent."""
    hire = AgentHire.objects.select_for_update(of=['self']).get(id=hire.id)
    if hire.status != AgentHire.REQUESTED:
        raise NotPossible('This request has already been answered.')
    hire.status = AgentHire.ACCEPTED if accept else AgentHire.DECLINED
    hire.reply = reply
    hire.save()
    if accept:
        item = hire.item
        item.owned_by, item.agent = hire.owner, hire.agent
        item.save()
    text = f'{hire.agent.agent_name} now manages {hire.item} for you.' if accept else f'{hire.agent.agent_name} cannot manage {hire.item}.'
    transaction.on_commit(lambda: tell_manager(
        hire.owner, 'Your agent answered', add_note(text, reply), hires_url(), 'fa-user-tie'))


@transaction.atomic
def end_hire(hire, by):
    """The property goes back to the owner. An unanswered request is taken back."""
    hire = AgentHire.objects.select_for_update(of=['self']).get(id=hire.id)
    if hire.status not in (AgentHire.REQUESTED, AgentHire.ACCEPTED):
        raise NotPossible('This arrangement has already ended.')
    if hire.status == AgentHire.ACCEPTED:
        item = hire.item
        item.agent = hire.owner
        item.save()
    hire.status = AgentHire.ENDED
    hire.save()
    other = hire.agent if by == hire.owner else hire.owner
    transaction.on_commit(lambda: tell_manager(
        other, 'An arrangement has ended', f'{by.agent_name} ended the arrangement for {hire.item}.', hires_url(), 'fa-user-tie'))


# ---------- Chat ----------
def conversations_of(user):
    return Conversation.objects.filter(Q(customer=user) | Q(agent__user=user))


def find_conversation(customer, agent, item=None):
    """The chat these two have about this property, or a new one that is not saved until something is written."""
    if agent.user_id is None:
        raise NotPossible('This agent does not use the chat yet. Please call or send an email.')
    if agent.user_id == customer.id:
        raise NotPossible('This is your own profile.')
    target = {
        'customer': customer, 'agent': agent,
        'room': item if isinstance(item, Room) else None, 'listing': item if isinstance(item, Listing) else None}
    return Conversation.objects.filter(**target).first() or Conversation(**target)


def send_message(conversation, sender, text):
    receiver = conversation.other_side(sender)
    if receiver is None:
        raise NotPossible('This agent does not use the chat yet. Please call or send an email.')
    conversation.save()  # also moves it to the top of the list
    waiting = conversation.messages.filter(sender=sender, read_at=None).exists()
    message = Message.objects.create(conversation=conversation, sender=sender, text=text)
    push(receiver)
    if not waiting:  # one email, not one for every line
        url = reverse('bookings:conversation', kwargs={'id': conversation.id})
        about = f' about {name_of(conversation.item)}' if conversation.item else ''
        send_email(receiver.email, 'New message on Rentobay', f'{conversation.other_name(receiver)} wrote to you{about}.', url)
    return message


def mark_read(conversation, user):
    changed = conversation.messages.filter(read_at=None).exclude(sender=user).update(read_at=timezone.now())
    if changed:
        push(user)


def unread_counts(user):
    return {
        'messages': Message.objects.filter(conversation__in=conversations_of(user), read_at=None).exclude(sender=user).count(),
        'notifications': user.notifications.filter(read_at=None).count(),
    }
