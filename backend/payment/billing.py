"""Bills, payments and receipts.

A booking that is accepted gets bills. Every M-Pesa request is a Prompt. settle() is the only place that turns a
prompt into money, and it only does so after Safaricom itself confirmed it (see check).
"""
import calendar
import datetime
import logging

from django.conf import settings
from django.core import signing
from django.core.cache import cache
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from bookings.models import Reservation
from bookings.tell import name_of, send_email, tell_customer, tell_manager, tell_staff
from homepage.common import sendsms

from . import mpesa
from .models import Bill, NotPossible, Payout, Prompt, RoomPayment

logger = logging.getLogger(__name__)

# Days from the due date on which people hear about a bill
REMINDERS = (-3, 0, 3, 10)
AHEAD = datetime.timedelta(days=10)  # rent bills appear this long before they are due
GIVE_UP = datetime.timedelta(minutes=10)


def add_months(day, count):
    month = day.month - 1 + count
    year, month = day.year + month // 12, month % 12 + 1
    return day.replace(year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1]))


# ---------- Bills ----------
def start_bills(reservation, starts_on, price, instalments=1, with_deposit=True):
    """Writes down what was agreed, and the first bills. A sale gets all its bills at once."""
    item = reservation.item
    reservation.starts_on, reservation.price = starts_on, price
    reservation.instalments = instalments if item.for_sale else 1
    reservation.save(update_fields=['starts_on', 'price', 'instalments', 'updated_at'])
    if not item.for_sale:
        if with_deposit and reservation.room_id and item.deposit:
            Bill.objects.create(reservation=reservation, kind='deposit', amount=item.deposit, due_on=starts_on)
        add_rent_bills(reservation)
        return
    paid = sum(row.amount for row in reservation.user.room_payments.filter(listing=item, status=RoomPayment.PAID))
    left = int(price - paid)
    if left <= 0:
        return
    kind = 'instalment' if instalments > 1 else 'purchase'
    each = left // instalments
    Bill.objects.bulk_create(
        Bill(reservation=reservation, kind=kind, due_on=add_months(starts_on, n),
             amount=each if n < instalments - 1 else left - each * (instalments - 1))
        for n in range(instalments))


def add_rent_bills(reservation):
    """Every period gets its rent bill shortly before it starts."""
    step = 12 if reservation.listing_id and reservation.listing.rent_period == 'year' else 1
    count = reservation.bills.filter(kind='rent').count()
    until = timezone.localdate() + AHEAD
    while count == 0 or add_months(reservation.starts_on, count * step) <= until:
        # get_or_create, because two runs can come here at the same time
        Bill.objects.get_or_create(
            reservation=reservation, kind='rent', due_on=add_months(reservation.starts_on, count * step),
            defaults={'amount': reservation.price})
        count += 1


def stop_bills(reservation):
    """A booking that ends only leaves the bills that were already due."""
    reservation.bills.filter(due_on__gt=timezone.localdate(), paid_at=None, payments=None).delete()


def open_bills(**filters):
    return Bill.objects.filter(paid_at=None, waived_at=None, **filters).select_related(
        'reservation__user', 'reservation__room__building__l_name', 'reservation__room__building__agent__user',
        'reservation__listing__l_name', 'reservation__listing__agent__user').prefetch_related('payments')


def bills_url():
    return reverse('payment:bills')


def receipt_url(payment):
    return reverse('payment:receipt', kwargs={'id': payment.id})


def target_of(item_holder):
    return {'room': item_holder.room, 'listing': item_holder.listing}


@transaction.atomic
def record_payment(bill, manager, amount, method, receipt, paid_on=None):
    """The manager got money for a bill outside the site."""
    bill = Bill.objects.select_for_update(of=['self']).get(id=bill.id)
    if not bill.is_open:
        raise NotPossible('This bill is already closed.')
    if amount > bill.left:
        raise NotPossible(f'Only KSh {bill.left:,.0f} is left on this bill.')
    reservation = bill.reservation
    payment = RoomPayment.objects.create(
        user=reservation.user, bill=bill, kind=bill.kind, rent_month=bill.covers, amount=amount, method=method,
        receipt=receipt, manager=manager, status=RoomPayment.PAID, paid_on=paid_on or timezone.now(), **target_of(reservation))
    money_arrived(payment)
    return payment


def money_arrived(payment):
    """Closes the bill when it is paid in full, and sends the receipt."""
    bill = payment.bill
    if bill and bill.is_open and bill.left <= 0:
        bill.paid_at = timezone.now()
        bill.save(update_fields=['paid_at', 'updated_at'])
    amount, what = f'KSh {payment.amount:,.0f}', f'{payment.purpose.lower()} of {name_of(payment.item)}'
    text = f'Receipt {payment.number}: we got {amount} for {what}.'
    left = f' KSh {bill.left:,.0f} is left on this bill.' if bill and bill.left > 0 else ''
    code = f' by {payment.get_method_display()}, {payment.receipt}' if payment.receipt else ''
    user, manager, url = payment.user, payment.manager, receipt_url(payment)
    transaction.on_commit(lambda: tell_customer(
        user, user.email, f'Receipt {payment.number}', text + left, url, 'fa-receipt'))
    if manager and payment.collected:
        place = 'workspace:bookings' if payment.kind == 'booking' else 'workspace:payments'
        transaction.on_commit(lambda: tell_manager(
            manager, 'A customer has paid', f'{user.display_name} paid {amount}{code} for {what}.{left}',
            reverse(place), 'fa-coins'))


def tell_refund(payment):
    user, amount, item = payment.user, f'KSh {payment.amount:,.0f}', name_of(payment.item)
    transaction.on_commit(lambda: tell_customer(
        user, user.email, 'Your refund', f'We will send back the {amount} you paid for {item}.',
        receipt_url(payment), 'fa-undo'))
    transaction.on_commit(lambda: tell_staff(
        f'Refund {amount} to {user.email} for {item}.',
        reverse('admin:payment_roompayment_change', args=[payment.id])))


# ---------- Asking for money on the phone ----------
def callback_url(prompt):
    path = reverse('payment:mpesa_result', kwargs={'token': signing.dumps(prompt.id, salt='prompt')})
    return settings.MPESA_CALLBACK_BASE + path


def ask_for_money(user, phone, amount, payment=None, order=None):
    """Sends the M-Pesa request. The prompt that comes back tells how it goes."""
    if not mpesa.enabled():
        raise NotPossible('M-Pesa payments are not switched on yet.')
    number = mpesa.clean_phone(phone)
    if number is None:
        raise NotPossible('Enter a Safaricom number, like 0712 345 678.')
    amount = int(amount)
    if not 1 <= amount <= mpesa.LIMIT:
        raise NotPossible(f'One M-Pesa payment can be up to KSh {mpesa.LIMIT:,}. Pay a bigger sum in parts, or by bank.')
    target = {'payment': payment} if payment else {'order': order}
    busy = Prompt.objects.filter(status=Prompt.WAITING, **target).first()
    if busy and check(busy).status == Prompt.WAITING:
        return busy
    if busy and busy.status == Prompt.PAID:
        return busy
    prompt = Prompt.objects.create(user=user, phone=number, amount=amount, mode=settings.MPESA_MODE, **target)
    if payment and payment.status == RoomPayment.FAILED:
        payment.set_status(RoomPayment.PENDING)
    if prompt.mode == 'demo':
        return prompt
    try:
        prompt.checkout_id = mpesa.ask(
            number, amount, payment.number if payment else f'PLAN{order.id}', 'Rentobay', callback_url(prompt))
        Prompt.objects.filter(id=prompt.id, checkout_id='').update(checkout_id=prompt.checkout_id)
    except mpesa.MpesaError as problem:
        return settle(prompt, Prompt.FAILED, str(problem))
    except mpesa.NoAnswer:
        pass  # It may still have reached the phone. The result, or GIVE_UP, decides
    return prompt


def check(prompt, now=False):
    """Asks Safaricom how a waiting prompt went, at most every few seconds."""
    if prompt.status == Prompt.PAID or (prompt.status == Prompt.FAILED and not now):
        return prompt
    age = timezone.now() - prompt.created_at
    if prompt.mode == 'demo':
        if age < datetime.timedelta(seconds=4):
            return prompt
        if prompt.phone.endswith('000'):
            return settle(prompt, Prompt.FAILED, mpesa.PROBLEMS['1032'])
        return settle(prompt, Prompt.PAID, receipt=f'DEMO{prompt.id:06d}')
    if prompt.checkout_id and prompt.mode == settings.MPESA_MODE and (now or (age > datetime.timedelta(seconds=8) and cache.add(f'prompt-{prompt.id}', 1, 5))):
        state, text = mpesa.look_up(prompt.checkout_id)
        if state != mpesa.WAITING:
            return settle(prompt, state, text)
    if age > GIVE_UP and prompt.status == Prompt.WAITING:
        return settle(prompt, Prompt.FAILED, 'M-Pesa did not tell us how this went. If money left your account, contact us before you try again.')
    return prompt


def result_came_in(prompt, body):
    """Safaricom calls back with the result. Anyone could send such a call, so check() asks Safaricom again."""
    result = body.get('Body', {}).get('stkCallback', {})
    checkout_id = str(result.get('CheckoutRequestID', ''))[:150]
    if not checkout_id or (prompt.checkout_id and prompt.checkout_id != checkout_id):
        return
    if not prompt.checkout_id:
        prompt.checkout_id = checkout_id
        prompt.save(update_fields=['checkout_id', 'updated_at'])
    rows = result.get('CallbackMetadata', {}).get('Item', [])
    receipt = next((str(row.get('Value', '')) for row in rows if row.get('Name') == 'MpesaReceiptNumber'), '')[:50]
    if receipt and not prompt.receipt:
        prompt.receipt = receipt
        prompt.save(update_fields=['receipt', 'updated_at'])
        if prompt.status == Prompt.PAID:
            add_code(prompt)
    check(prompt, now=True)


def add_code(prompt):
    """The M-Pesa code can arrive after the payment was already confirmed."""
    if prompt.payment:
        RoomPayment.objects.filter(id=prompt.payment_id, receipt='').update(receipt=prompt.receipt)
    elif prompt.order:
        prompt.order.__class__.objects.filter(id=prompt.order_id, receipt='').update(receipt=prompt.receipt)


@transaction.atomic
def settle(prompt, status, text='', receipt=''):
    """Writes down how a prompt ended. A payment counts once, however often the news arrives."""
    prompt = Prompt.objects.select_for_update(of=['self']).get(id=prompt.id)
    if prompt.status == Prompt.PAID or prompt.status == status:
        return prompt
    prompt.status, prompt.result = status, text
    prompt.receipt = prompt.receipt or receipt
    prompt.save()
    if prompt.order:
        if status == Prompt.PAID:
            from . import sales
            sales.paid(prompt.order, prompt.receipt)
        return prompt

    # In the same order as when a booking is answered or taken back, so the two wait for each other
    booking = Reservation.objects.select_for_update(of=['self']).filter(payment=prompt.payment_id).first()
    payment = RoomPayment.objects.select_for_update(of=['self']).get(id=prompt.payment_id)
    if status == Prompt.FAILED:
        if payment.status == RoomPayment.PENDING and not payment.prompts.filter(status=Prompt.WAITING).exists():
            payment.set_status(RoomPayment.FAILED)
        return prompt
    if payment.status in (RoomPayment.PAID, RoomPayment.REFUND_DUE, RoomPayment.REFUNDED):
        # Two requests for the same payment both went through, so the second one goes back
        payment.pk, payment._state.adding, payment.receipt = None, True, ''
        payment.bill, payment.payout = None, None
    if payment.bill_id:
        Bill.objects.select_for_update(of=['self']).get(id=payment.bill_id)
    unwanted = payment.pk is None or (booking and booking.status in (Reservation.DECLINED, Reservation.CANCELLED))
    payment.status = RoomPayment.REFUND_DUE if unwanted else RoomPayment.PAID
    payment.amount, payment.paid_on = prompt.amount, timezone.now()
    payment.receipt = prompt.receipt
    payment.save()
    if unwanted:
        tell_refund(payment)
    else:
        money_arrived(payment)
    return prompt


def pay_bill(bill, user, phone, amount):
    """The customer pays a bill, or a part of it, on their phone."""
    if not bill.is_open:
        raise NotPossible('This bill is already closed.')
    if amount > bill.left:
        raise NotPossible(f'Only KSh {bill.left:,.0f} is left on this bill.')
    waiting = Prompt.objects.filter(payment__bill=bill, status=Prompt.WAITING).first()
    if waiting:
        return waiting
    if not cache.add(f'paying-bill-{bill.id}', 1, 5):  # a double click
        raise NotPossible('We are already sending the request to your phone.')
    reservation = bill.reservation
    payment = RoomPayment.objects.create(
        user=user, bill=bill, kind=bill.kind, rent_month=bill.covers, amount=amount, method='mpesa',
        manager=reservation.manager, collected=True, **target_of(reservation))
    return ask_for_money(user, phone, amount, payment=payment)


# ---------- What runs every minute ----------
def check_waiting():
    for prompt in Prompt.objects.filter(status=Prompt.WAITING):
        check(prompt)


def add_due_bills():
    running = Reservation.objects.filter(status=Reservation.ACCEPTED).exclude(starts_on=None).exclude(listing__offer='sale')
    for reservation in running.select_related('room', 'listing'):
        add_rent_bills(reservation)


def send_sms(phone, text):
    """Costs money, so a site in development does not send any."""
    if not settings.DEBUG and sendsms.VASPRO_API and mpesa.clean_phone(phone):
        sendsms.sendSms(mpesa.clean_phone(phone), text).send_sms()


def send_bill_reminders():
    now = timezone.localtime()
    if not 8 <= now.hour < 20:
        return 0
    count = 0
    for bill in open_bills(due_on__lte=now.date() - datetime.timedelta(days=REMINDERS[0])):
        stage = sum(bill.days_late >= days for days in REMINDERS)
        # Claimed first, so two runs at the same time cannot both send it
        if stage <= bill.reminded or not Bill.objects.filter(id=bill.id, reminded=bill.reminded).update(reminded=stage):
            continue
        late = bill.days_late
        when = f'is {late} days late' if late > 0 else 'is due today' if late == 0 else f'is due on {bill.due_on.day} {bill.due_on:%B}'
        user = bill.reservation.user
        text = f'{bill.purpose} for {name_of(bill.item)}, KSh {bill.left:,.0f}, {when}.'
        tell_customer(user, user.email, 'A payment is late' if late > 0 else 'A payment is due', text, bills_url(), 'fa-file-invoice')
        if late >= 0:
            send_sms(bill.reservation.phone, f'Rentobay: {text} Pay at {settings.SITE_URL}{bills_url()}')
        if late > 0:
            tell_manager(
                bill.reservation.manager, 'A customer is late', f'{user.display_name}: {text}',
                reverse('workspace:payments'), 'fa-file-invoice')
        count += 1
    return count


# ---------- Sending the money on ----------
def owed_to(profile):
    """Customer money that Rentobay holds for a profile."""
    return RoomPayment.objects.filter(manager=profile, collected=True, status=RoomPayment.PAID, payout=None)


@transaction.atomic
def pay_out(payments):
    """Staff sent the money of these payments to their managers. Makes one payout for each manager."""
    ready = RoomPayment.objects.select_for_update(of=['self']).filter(
        id__in=[payment.id for payment in payments], collected=True, status=RoomPayment.PAID, payout=None).exclude(manager=None)
    groups = {}
    for payment in ready:
        groups.setdefault(payment.manager, []).append(payment)
    for profile, rows in groups.items():
        payout = Payout.objects.create(profile=profile, amount=sum(row.amount for row in rows))
        RoomPayment.objects.filter(id__in=[row.id for row in rows]).update(payout=payout)
        text = f'Rentobay sent you KSh {payout.amount:,.0f} for {len(rows)} payment{"" if len(rows) == 1 else "s"}.'
        transaction.on_commit(lambda profile=profile, text=text: tell_manager(
            profile, 'Money is on its way', text, reverse('workspace:payments'), 'fa-coins'))
    return len(groups)
