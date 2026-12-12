import json

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from account.limits import MINUTES_15, too_many

from . import billing, mpesa
from .models import Bill, NotPossible, Prompt, RoomPayment
from .statement import paid_properties


def send_prompt(request, back, start):
    """Runs start(), which sends an M-Pesa request, and shows how it goes. Problems are shown on the page at back."""
    number = mpesa.clean_phone(request.POST.get('phone'))
    if too_many('prompt', request.user.id, 10, MINUTES_15) or (number and too_many('prompt-phone', number, 6, MINUTES_15)):
        messages.error(request, 'That was a lot of payment requests in a short time. Wait a few minutes and try again.')
        return redirect(back)
    try:
        return redirect('payment:prompt', id=start().id)
    except NotPossible as problem:
        messages.error(request, str(problem))
        return redirect(back)


# ---------- What the customer has to pay ----------
@login_required
def bills(request):
    mine = list(billing.open_bills(reservation__user=request.user))
    return render(request, 'bills.html', {
        'late': [bill for bill in mine if bill.days_late > 0],
        'coming': [bill for bill in mine if bill.days_late <= 0],
        'late_total': sum(bill.left for bill in mine if bill.days_late > 0),
        'can_pay': mpesa.enabled(),
    })


class PayForm(forms.Form):
    amount = forms.IntegerField(min_value=1, max_value=mpesa.LIMIT, error_messages={
        'required': 'Enter the amount.', 'invalid': 'Enter whole shillings.',
        'max_value': f'One M-Pesa payment can be up to KSh {mpesa.LIMIT:,}. Pay the rest with a second one.'})
    phone = forms.CharField(max_length=20)


@login_required
def pay_bill(request, id):
    bill = get_object_or_404(billing.open_bills(reservation__user=request.user), id=id)
    left = int(-(-bill.left // 1))
    form = PayForm(request.POST or None, initial={
        'amount': min(left, mpesa.LIMIT), 'phone': request.user.phone or bill.reservation.phone})
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        return send_prompt(
            request, request.path, lambda: billing.pay_bill(bill, request.user, data['phone'], data['amount']))
    return render(request, 'pay_bill.html', {
        'bill': bill, 'form': form, 'left': left, 'limit': mpesa.LIMIT, 'can_pay': mpesa.enabled()})


@login_required
@require_POST
def pay_again(request, id):
    """Another request for a booking deposit that did not go through."""
    payment = get_object_or_404(
        RoomPayment, id=id, user=request.user, collected=True, kind='booking',
        status__in=[RoomPayment.PENDING, RoomPayment.FAILED], reservation__status='requested')
    return send_prompt(
        request, 'bookings:bookings',
        lambda: billing.ask_for_money(request.user, request.POST.get('phone', ''), payment.amount, payment=payment))


# ---------- How a request goes ----------
@login_required
def prompt(request, id):
    item = get_object_or_404(Prompt.objects.select_related('payment', 'order__product'), id=id, user=request.user)
    return render(request, 'prompt.html', {'prompt': item, 'demo': item.mode == 'demo'})


@login_required
def prompt_status(request, id):
    item = billing.check(get_object_or_404(Prompt, id=id, user=request.user))
    return JsonResponse({'status': item.status})


@csrf_exempt
@require_POST
def mpesa_result(request, token):
    """Safaricom sends the result here. The token says which request it is about, and result_came_in checks it."""
    try:
        item = Prompt.objects.get(id=signing.loads(token, salt='prompt'))
        body = json.loads(request.body)
    except (signing.BadSignature, Prompt.DoesNotExist, ValueError):
        raise Http404
    if isinstance(body, dict):
        billing.result_came_in(item, body)
    return JsonResponse({'ResultCode': 0, 'ResultDesc': 'Accepted'})


@login_required
def receipt(request, id):
    """For the customer and for whoever the money is for."""
    payment = get_object_or_404(RoomPayment.objects.select_related('user', 'manager', 'bill'), id=id)
    if request.user != payment.user and not (payment.manager and payment.manager.user_id == request.user.id):
        raise Http404
    return render(request, 'receipt.html', {'payment': payment})


@login_required
def statement(request):
    """Every payment the signed in user made, grouped by property. ?property=<card key> shows one of them."""
    entries = paid_properties(request.user)
    chosen = request.GET.get('property','')
    shown = [entry for entry in entries if chosen in ('',entry['key'])]
    context = {
        'choices':entries,
        'chosen':chosen,
        'entries':shown,
        'total':sum(entry['total'] for entry in shown),
        'left':sum(entry['left'] for entry in shown),
        'last_paid':max((entry['last_paid'] for entry in shown if entry['last_paid']),default=None),
        'today':timezone.now()
    }
    return render(request,'statement.html',context)
