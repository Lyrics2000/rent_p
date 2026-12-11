import datetime
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext
from django.views.decorators.http import require_POST

from account.models import Agent
from growth.templatetags.words import look_up
from payment import billing, mpesa
from payment.views import send_prompt
from trust.actions import can_review
from homepage.models import BookTour, Listing, Room

from . import actions
from .actions import NotPossible
from .forms import BookForm, TourAnswerForm
from .models import Notification

MODELS = {'room': Room, 'listing': Listing}


def first_error(form):
    return next(iter(form.errors.values()))[0]


# ---------- Tours ----------
@login_required
def tours(request):
    # Tours booked with this email before signing in. The email was confirmed at sign up.
    BookTour.objects.filter(user=None, email__iexact=request.user.email).update(user=request.user)
    mine = request.user.tours.select_related('room__building__l_name', 'room__building__agent__user', 'listing__agent__user')
    open_tours = sorted(
        (tour for tour in mine if tour.is_open), key=lambda tour: tour.starts_at or timezone.now())
    old_tours = [tour for tour in mine if not tour.is_open]
    for tour in old_tours:
        tour.can_review = tour.status == BookTour.CONFIRMED and can_review(request.user, tour.item)
    return render(request, 'tours.html', {
        'open_tours': open_tours,
        'old_tours': old_tours,
        'reminders': BookTour.REMINDERS,
    })


@login_required
@require_POST
def tour_update(request, id):
    tour = get_object_or_404(BookTour, id=id, user=request.user)
    action = request.POST.get('action')
    try:
        if action == 'reminder':
            hours = request.POST.get('remind_before')
            if hours in [str(value) for value, _ in BookTour.REMINDERS]:
                tour.remind_before = int(hours)
                tour.plan_reminder()
                tour.save()
                done = 'Your reminder is set.' if tour.remind_before else 'You will not get a reminder.'
                if tour.remind_before and tour.status == BookTour.CONFIRMED and not tour.remind_at:
                    done = 'That moment has already passed. Pick a later reminder.'
                messages.success(request, done)
        elif action in ('accept', 'cancel'):
            actions.change_tour(tour, action)
            messages.success(request, 'The tour is confirmed.' if action == 'accept' else 'The tour is cancelled.')
        elif action == 'time':
            form = TourAnswerForm(request.POST)
            if not form.is_valid() or not form.cleaned_data['starts_at']:
                raise NotPossible(first_error(form) if form.errors else 'Pick a day and a time.')
            actions.change_tour(tour, 'time', form.cleaned_data['starts_at'])
            messages.success(request, 'We asked the agent for the new time.')
    except NotPossible as problem:
        messages.error(request, str(problem))
    return redirect('bookings:tours')


@login_required
def tour_calendar(request, id):
    """The tour as a file for the calendar of a phone or computer."""
    tour = get_object_or_404(BookTour, Q(user=request.user) | Q(room__building__agent__user=request.user) | Q(listing__agent__user=request.user), id=id)
    if not tour.starts_at:
        raise Http404
    write = lambda moment: moment.astimezone(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    escape = lambda text: text.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\r', '').replace('\n', '\\n')
    lines = [
        'BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//Rentobay//Tours//EN', 'BEGIN:VEVENT',
        f'UID:tour-{tour.id}@rentobay', f'DTSTAMP:{write(timezone.now())}', f'DTSTART:{write(tour.starts_at)}', 'DURATION:PT1H',
        f'SUMMARY:{escape("Tour of " + actions.name_of(tour.item))}',
        f'LOCATION:{escape(tour.item.card["location"])}',
        f'DESCRIPTION:{escape(f"{tour.manager.agent_name}, {tour.manager.mobile_number}. {tour.reply}")}',
        'END:VEVENT', 'END:VCALENDAR', '']
    response = HttpResponse('\r\n'.join(lines), content_type='text/calendar; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="tour-{tour.id}.ics"'
    return response


# ---------- Bookings ----------
@login_required
def book(request, kind, id):
    item = get_object_or_404(MODELS.get(kind) or Room, id=id, approved=True) if kind in MODELS else None
    if item is None:
        raise Http404
    form = BookForm(request.POST or None, deposit=item.booking_deposit, initial={'phone': request.user.phone})
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        try:
            by_prompt = data.get('method') == BookForm.PROMPT
            reservation = actions.request_booking(
                item, request.user, data['phone'], data['message'], 'mpesa' if by_prompt else data.get('method', ''),
                '' if by_prompt else data.get('receipt', ''), by_prompt)
        except NotPossible as problem:
            form.add_error(None, str(problem))
        else:
            if by_prompt:
                return send_prompt(
                    request, reverse('bookings:bookings'),
                    lambda: billing.ask_for_money(request.user, data['phone'], item.booking_deposit, payment=reservation.payment))
            messages.success(request, gettext('Your request is sent. It is booked once %(agent_name)s accepts it.') % {'agent_name': item.manager.agent_name})
            return redirect('bookings:bookings')
    by_phone = 'method' in form.fields and (BookForm.PROMPT, 'M-Pesa, now on this phone') in form.fields['method'].choices
    return render(request, 'book.html', {'item': item, 'form': form, 'by_phone': by_phone})


@login_required
def bookings(request):
    mine = request.user.reservations.select_related(
        'room__building__l_name', 'room__building__agent__user', 'listing__agent__user', 'payment')
    for booking in mine:
        booking.can_review = booking.status == 'accepted' and can_review(request.user, booking.item)
    return render(request, 'bookings.html', {'reservations': mine, 'can_pay': mpesa.enabled()})


@login_required
@require_POST
def booking_cancel(request, id):
    reservation = get_object_or_404(request.user.reservations, id=id)
    try:
        actions.cancel_booking(reservation, by_manager=False)
        messages.success(request, 'Your booking request is taken back.')
    except NotPossible as problem:
        messages.error(request, str(problem))
    return redirect('bookings:bookings')


# ---------- Chat ----------
def chat_list(user):
    """Every chat of this user with the last line and how many lines are new."""
    chats = actions.conversations_of(user).select_related(
        'customer', 'agent__user', 'room__building', 'listing'
    ).annotate(new=Count('messages', filter=Q(messages__read_at=None) & ~Q(messages__sender=user)))
    return [
        {'id': chat.id, 'name': chat.other_name(user), 'about': actions.name_of(chat.item) if chat.item else '',
         'last': chat.messages.last(), 'new': chat.new}
        for chat in chats]


@login_required
def conversations(request):
    return render(request, 'chat.html', {'chats': chat_list(request.user)})


def open_chat(request, conversation):
    """Shows a chat. Posting here sends a message."""
    user = request.user
    problem = None
    if request.method == 'POST':
        text = request.POST.get('text', '').strip()
        wants_json = request.headers.get('x-requested-with') == 'XMLHttpRequest'
        if not text or len(text) > 2000:
            problem = 'Write a message of up to 2,000 characters.'
        else:
            try:
                actions.send_message(conversation, user, text)
                if not wants_json:
                    return redirect('bookings:conversation', id=conversation.id)
            except NotPossible as error:
                problem = str(error)
        if wants_json:
            return JsonResponse({'error': look_up(problem)} if problem else {'success': 'ok'}, status=400 if problem else 200)

    if conversation.id:
        actions.mark_read(conversation, user)
    return render(request, 'chat.html', {
        'chats': chat_list(user),
        'conversation': conversation,
        'name': conversation.other_name(user),
        'calls': conversation.agent.mobile_number if user == conversation.customer else conversation.customer.phone,
        'chat_messages': conversation.messages.select_related('sender', 'conversation') if conversation.id else [],
        'problem': problem, 'is_customer': user == conversation.customer,
    })


@login_required
def conversation(request, id):
    return open_chat(request, get_object_or_404(actions.conversations_of(request.user), id=id))


@login_required
def conversation_news(request, id):
    """The lines after the last one that the page shows."""
    chat = get_object_or_404(actions.conversations_of(request.user), id=id)
    after = request.GET.get('after', '')
    lines = chat.messages.filter(id__gt=int(after) if after.isdigit() else 0)
    found = [
        {'id': line.id, 'text': line.text, 'mine': line.sender_id == request.user.id,
         'risky': line.is_risky and request.user.id == chat.customer_id,
         'time': f'{timezone.localtime(line.created_at):%H:%M}'} for line in lines]
    actions.mark_read(chat, request.user)
    return JsonResponse({'messages': found})


@login_required
def conversation_about(request, kind, id):
    """Opens the chat about a room, a listing, a tour or a booking, or with an agent."""
    user = request.user
    try:
        if kind in MODELS:
            item = get_object_or_404(MODELS[kind], id=id, approved=True)
            chat = actions.find_conversation(user, item.manager, item)
        elif kind == 'agent':
            chat = actions.find_conversation(user, get_object_or_404(Agent, agent_id=id, approved=True))
        elif kind in ('tour', 'booking'):
            # Both sides can open this one
            source = get_object_or_404(BookTour if kind == 'tour' else actions.Reservation, id=id)
            if user not in (source.user, source.manager.user):
                raise Http404
            if source.user is None:
                raise NotPossible('This customer booked without an account. Please call or send an email.')
            chat = actions.find_conversation(source.user, source.manager, source.item)
        else:
            raise Http404
    except NotPossible as problem:
        messages.error(request, str(problem))
        return redirect('bookings:conversations')
    if chat.id and request.method == 'GET':
        return redirect('bookings:conversation', id=chat.id)
    return open_chat(request, chat)


# ---------- Notifications ----------
@login_required
def notifications(request):
    if request.method == 'POST':
        request.user.notifications.filter(read_at=None).update(read_at=timezone.now())
        return redirect('bookings:notifications')
    return render(request, 'notifications.html', {'items': request.user.notifications.all()[:100]})


@login_required
def notification_open(request, id):
    item = get_object_or_404(Notification, id=id, user=request.user)
    if not item.read_at:
        item.read_at = timezone.now()
        item.save()
    return redirect(item.url or 'bookings:notifications')


@login_required
def news(request):
    return JsonResponse(actions.unread_counts(request.user))
