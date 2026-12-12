import datetime
from unittest import mock

from django.core import mail
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from bookings.models import Reservation
from homepage.models import Room
from payment import billing, mpesa, sales
from payment.models import Bill, NotPossible, Order, Product, Prompt, RoomPayment

from .base import SiteTest

PHONE = '0711111111'


def reminders():
    call_command('send_reminders', stdout=open('/dev/null', 'w'))


def age(prompt, **time):
    Prompt.objects.filter(id=prompt.id).update(created_at=timezone.now() - datetime.timedelta(**time))


@override_settings(MPESA_MODE='demo')
class MoneyTest(SiteTest):
    def setUp(self):
        super().setUp()
        self.manager, self.customer = self.as_(self.owner), self.as_(self.visitor)
        self.listing = self.make_listing(price=500000, featured=False)

    def prompt_at(self, response):
        return Prompt.objects.get(id=response.url.rstrip('/').split('/')[-1])

    def finish(self, prompt, browser=None):
        age(prompt, seconds=10)
        answer = (browser or self.customer).get(f'/payments/request/{prompt.id}/status/').json()
        prompt.refresh_from_db()
        return answer['status']

    def book(self, **changes):
        data = {'phone': PHONE, 'terms': 'on', 'method': 'prompt', **changes}
        return self.customer.post(f'/book/listing/{self.listing.id}/', data)

    def booked(self, **answers):
        self.finish(self.prompt_at(self.book()))
        booking = Reservation.objects.get(user=self.visitor)
        self.manager.post(f'/workspace/bookings/{booking.id}/', {'answer': 'accept', **answers})
        booking.refresh_from_db()
        self.assertEqual(booking.status, 'accepted')
        return booking


class DepositTest(MoneyTest):
    def test_pay_and_accept(self):
        self.assertContains(self.customer.get(f'/book/listing/{self.listing.id}/'), 'now on this phone')
        prompt = self.prompt_at(self.book())
        booking = Reservation.objects.get(user=self.visitor)
        self.assertEqual((booking.payment.status, booking.payment.collected, prompt.phone, prompt.amount),
                         ('pending', True, '254711111111', 20000))
        self.assertFalse(mail.outbox)  # the owner only hears about it once it is paid
        answer = f'/workspace/bookings/{booking.id}/'
        self.manager.post(answer, {'answer': 'accept'})
        booking.refresh_from_db()
        self.assertEqual(booking.status, 'requested')

        self.assertContains(self.customer.get(f'/payments/request/{prompt.id}/'), 'Check your phone')
        self.assertEqual(self.as_(self.mercy).get(f'/payments/request/{prompt.id}/').status_code, 404)
        self.assertEqual(self.finish(prompt), 'paid')
        self.assertEqual({message.to[0] for message in mail.outbox}, {self.visitor.email, self.owner.agent_profile.email})
        for page in (f'/payments/request/{prompt.id}/', '/bookings/', f'/payments/{booking.payment_id}/receipt/', '/payments/statement/'):
            self.assertEqual(self.customer.get(page).status_code, 200)
        self.assertEqual(self.manager.get(f'/payments/{booking.payment_id}/receipt/').status_code, 200)
        self.assertEqual(self.as_(self.mercy).get(f'/payments/{booking.payment_id}/receipt/').status_code, 404)

        self.manager.post(answer, {'answer': 'accept', 'instalments': '3', 'price': '470000'})
        bills = list(Bill.objects.filter(reservation=booking))
        self.assertEqual([int(bill.amount) for bill in bills], [150000] * 3)
        self.assertEqual({bill.kind for bill in bills}, {'instalment'})

    def test_bank_still_needs_a_receipt(self):
        self.assertIn('receipt', self.book(method='bank').context['form'].errors)
        self.assertEqual(self.book(method='bank', receipt='B1').url, '/bookings/')
        self.assertFalse(Reservation.objects.get(user=self.visitor).payment.collected)
        self.assertIn('method', self.book(method='mpesa', receipt='FAKE').context['form'].errors)

    def test_failed_then_paid(self):
        prompt = self.prompt_at(self.book(phone='0711111000'))
        self.assertEqual(self.finish(prompt), 'failed')
        payment = prompt.payment
        payment.refresh_from_db()
        self.assertEqual(payment.status, 'failed')
        self.assertContains(self.customer.get(f'/payments/request/{prompt.id}/'), 'cancelled')
        self.assertContains(self.customer.get('/bookings/'), f'/payments/{payment.id}/again/')
        self.assertEqual(self.as_(self.mercy).post(f'/payments/{payment.id}/again/', {'phone': PHONE}).status_code, 404)
        again = self.prompt_at(self.customer.post(f'/payments/{payment.id}/again/', {'phone': PHONE}))
        self.assertEqual(self.finish(again), 'paid')
        payment.refresh_from_db()
        self.assertEqual(payment.status, 'paid')

    def test_refunds(self):
        prompt = self.prompt_at(self.book())
        self.finish(prompt)
        booking = Reservation.objects.get(user=self.visitor)
        self.customer.post(f'/bookings/{booking.id}/cancel/')
        booking.payment.refresh_from_db()
        self.assertEqual(booking.payment.status, 'refund_due')
        self.assertTrue(self.demo.notifications.filter(text__startswith='Refund').exists())  # the demo login is staff
        self.assertContains(self.customer.get('/payments/statement/'), 'Refund on its way')

    def test_paid_after_taking_it_back(self):
        prompt = self.prompt_at(self.book())
        booking = Reservation.objects.get(user=self.visitor)
        self.customer.post(f'/bookings/{booking.id}/cancel/')
        self.finish(prompt)
        booking.payment.refresh_from_db()
        self.assertEqual(booking.payment.status, 'refund_due')

    def test_both_requests_go_through(self):
        prompt = self.prompt_at(self.book())
        payment = prompt.payment
        other = Prompt.objects.create(user=self.visitor, payment=payment, phone=prompt.phone, amount=20000, mode='demo')
        self.finish(prompt)
        self.finish(other)
        self.finish(other)
        self.assertEqual(sorted(RoomPayment.objects.filter(user=self.visitor).values_list('status', flat=True)), ['paid', 'refund_due'])

    def test_too_many_requests(self):
        self.book(phone='0711111000')
        payment = RoomPayment.objects.get(user=self.visitor)
        for _ in range(8):
            response = self.customer.post(f'/payments/{payment.id}/again/', {'phone': PHONE})
            self.finish(Prompt.objects.filter(payment=payment).first()) if Prompt.objects.filter(payment=payment, status='waiting') else None
        self.assertEqual(response.status_code, 404)  # it is paid by now, so nothing is asked again


class BillTest(MoneyTest):
    def test_pay_in_parts(self):
        booking = self.booked(instalments='2')
        first, second = booking.bills.all()
        self.assertEqual(int(first.amount + second.amount), 480000)
        page = f'/payments/bill/{first.id}/'
        self.assertContains(self.customer.get('/payments/'), 'Due today')
        self.assertContains(self.customer.get(page), 'Pay with M-Pesa')
        self.assertEqual(self.as_(self.mercy).get(page).status_code, 404)
        self.assertTrue(self.customer.post(page, {'amount': '250001', 'phone': PHONE}).context['form'].errors)
        self.customer.post(page, {'amount': '245000', 'phone': PHONE})  # more than the bill
        self.assertFalse(first.payments.exists())

        prompt = self.prompt_at(self.customer.post(page, {'amount': '200000', 'phone': PHONE}))
        self.assertEqual(self.prompt_at(self.customer.post(page, {'amount': '40000', 'phone': PHONE})), prompt)
        self.finish(prompt)
        first = Bill.objects.get(id=first.id)
        self.assertEqual((first.left, first.paid_at), (40000, None))
        self.manager.post(f'/workspace/payments/bill/{first.id}/', {'amount': '50000', 'method': 'cash'})
        self.assertEqual(Bill.objects.get(id=first.id).left, 40000)
        self.assertEqual(self.as_(self.brian).post(f'/workspace/payments/bill/{first.id}/', {'amount': '1', 'method': 'cash'}).status_code, 404)
        self.manager.post(f'/workspace/payments/bill/{first.id}/', {'amount': '40000', 'method': 'bank', 'receipt': 'B77'})
        self.assertTrue(Bill.objects.get(id=first.id).paid_at)
        self.assertEqual(self.customer.get(page).status_code, 404)
        self.assertContains(self.manager.get('/workspace/payments/'), 'B77')
        self.assertContains(self.customer.get('/payments/statement/'), 'B77')

        self.assertEqual(sum(row.amount for row in billing.owed_to(self.owner.agent_profile)), 220000)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(billing.pay_out(RoomPayment.objects.all()), 1)
            self.assertEqual(billing.pay_out(RoomPayment.objects.all()), 0)
        self.assertEqual(self.owner.agent_profile.payouts.get().amount, 220000)
        self.assertContains(self.manager.get('/workspace/payments/'), 'Sent to you')

    def test_rent_repeats_and_reminds(self):
        room = Room.objects.filter(approved=True, paid=False).first()
        room.building.agent = self.owner.agent_profile
        room.building.save()
        Room.objects.filter(id=room.id).update(rent=30000, deposit=30000, booking_deposit=None)
        self.customer.post(f'/book/room/{room.id}/', {'phone': PHONE, 'terms': 'on'})
        booking = Reservation.objects.get(user=self.visitor)
        start = timezone.localdate() - datetime.timedelta(days=28)
        self.manager.post(f'/workspace/bookings/{booking.id}/', {'answer': 'accept', 'starts_on': start.isoformat()})
        noon = timezone.localtime().replace(hour=12, minute=0)
        with mock.patch('payment.billing.timezone.localtime', return_value=noon):
            reminders()
            mail.outbox.clear()
            reminders()
            self.assertFalse(mail.outbox)  # once is enough
            kinds = sorted(booking.bills.values_list('kind', flat=True))
            self.assertEqual(kinds, ['deposit', 'rent', 'rent'])
            booking.bills.update(reminded=0)
            reminders()
        late = [message for message in mail.outbox if 'late' in message.subject]
        self.assertEqual(len([message for message in late if message.to == [self.visitor.email]]), 2)
        self.sms.assert_not_called()
        bill = booking.bills.get(kind='deposit')
        self.manager.post(f'/workspace/payments/bill/{bill.id}/', {'answer': 'waive'})
        self.assertNotContains(self.customer.get('/payments/'), '<h3>Deposit</h3>')
        self.manager.post(f'/workspace/bookings/{booking.id}/', {'answer': 'end'})
        self.assertFalse(booking.bills.filter(due_on__gt=timezone.localdate()).exists())

    def test_bills_for_an_older_booking(self):
        booking = Reservation.objects.create(user=self.visitor, listing=self.listing, status='accepted', phone=PHONE)
        self.assertContains(self.manager.get('/workspace/bookings/'), 'Send bills')
        for _ in range(2):
            self.manager.post(f'/workspace/bookings/{booking.id}/', {'answer': 'bills', 'instalments': '5'})
        self.assertEqual(booking.bills.count(), 5)

    def test_months(self):
        day = datetime.date(2027, 1, 31)
        self.assertEqual([billing.add_months(day, n).isoformat() for n in (1, 2, 12)], ['2027-02-28', '2027-03-31', '2028-01-31'])


class PlanTest(MoneyTest):
    def buy(self, product, **data):
        return self.manager.post(f'/workspace/plans/{product.id}/buy/', {'phone': PHONE, **data})

    def test_limit_plan_and_places(self):
        profile = self.owner.agent_profile
        free = Product.objects.get(kind='plan', price=0)
        Product.objects.filter(id=free.id).update(property_limit=1)
        self.assertRedirects(self.manager.get('/workspace/listings/new/land/'), '/workspace/plans/')
        pro = Product.objects.filter(kind='plan', price__gt=0).first()
        self.assertEqual(self.finish(self.prompt_at(self.buy(pro)), self.manager), 'paid')
        self.assertEqual(sales.plan_of(profile), pro)
        self.assertEqual(self.manager.get('/workspace/listings/new/land/').status_code, 200)

        key = f'listing-{self.listing.id}'
        self.manager.post('/workspace/plans/feature/', {'property': key})
        self.listing.refresh_from_db()
        self.assertTrue(self.listing.featured)
        self.assertContains(self.manager.get('/workspace/plans/'), 'Free this place')
        self.assertEqual(self.as_(self.brian).post('/workspace/plans/feature/', {'property': key}).status_code, 404)
        first_end = sales.paid_plan(profile).ends_at
        self.finish(self.prompt_at(self.buy(pro)), self.manager)
        self.assertEqual((sales.paid_plan(profile).ends_at - first_end).days, pro.days)
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.featured_until, sales.paid_plan(profile).ends_at)

        Order.objects.filter(profile=profile).update(ends_at=timezone.now())
        type(self.listing).objects.filter(id=self.listing.id).update(featured_until=timezone.now())
        reminders()
        self.listing.refresh_from_db()
        self.assertEqual((self.listing.featured, self.listing.featured_until, sales.plan_of(profile).price), (False, None, 0))

    def test_featured_place(self):
        boost = Product.objects.filter(kind='featured').first()
        self.assertEqual(self.buy(boost, property='listing-1').url, '/workspace/plans/')  # not theirs
        prompt = self.prompt_at(self.buy(boost, property=f'listing-{self.listing.id}'))
        self.finish(prompt, self.manager)
        self.listing.refresh_from_db()
        self.assertTrue(self.listing.featured)
        self.assertContains(self.client.get('/featured/'), self.listing.title)
        with self.assertRaises(NotPossible):
            sales.use_place(self.owner.agent_profile, self.listing)


KEYS = dict(
    MPESA_MODE='sandbox', MPESA_CONSUMER_KEY='test', MPESA_CONSUMER_SECRET='test', MPESA_PASSKEY='test', MPESA_SHORTCODE='174379',
    MPESA_CALLBACK_BASE='https://rentobay.test')


@override_settings(**KEYS)
class SafaricomTest(MoneyTest):
    """What goes to Safaricom and what comes back, with their side played by answer()."""
    def setUp(self):
        super().setUp()
        self.sent, self.outcome = [], (500, {'errorCode': '500.001.1001', 'errorMessage': 'The transaction is being processed'})
        patcher = mock.patch('payment.mpesa.call', side_effect=self.answer)
        patcher.start()

    def answer(self, method, path, **options):
        if 'oauth' in path:
            return 200, {'access_token': 'x'}
        self.sent.append((path, options['json']))
        if 'query' in path:
            return self.outcome
        return 200, {'ResponseCode': '0', 'CheckoutRequestID': f'ws_{len(self.sent)}'}

    def start(self):
        prompt = self.prompt_at(self.book())
        return prompt, self.sent[0][1]

    def call_back(self, url, checkout_id, code=0):
        return self.client.post(url.removeprefix('https://rentobay.test'), {'Body': {'stkCallback': {
            'CheckoutRequestID': checkout_id, 'ResultCode': code,
            'CallbackMetadata': {'Item': [{'Name': 'Amount', 'Value': 1}, {'Name': 'MpesaReceiptNumber', 'Value': 'TLB4XYZ'}]}}}},
            content_type='application/json')

    def test_paid(self):
        prompt, body = self.start()
        self.assertEqual((body['Amount'], body['PhoneNumber'], body['PartyB'], body['TransactionType']),
                         (20000, '254711111111', '174379', 'CustomerPayBillOnline'))
        self.assertLessEqual(len(body['AccountReference']), 12)
        self.assertEqual(self.finish(prompt), 'waiting')
        # A call that only says it is paid changes nothing, because Safaricom does not confirm it
        self.assertEqual(self.call_back(body['CallBackURL'], 'ws_1').status_code, 200)
        prompt.refresh_from_db()
        self.assertEqual(prompt.status, 'waiting')
        self.outcome = (200, {'ResponseCode': '0', 'ResultCode': '0'})
        self.call_back(body['CallBackURL'], 'ws_other')
        prompt.refresh_from_db()
        self.assertEqual(prompt.status, 'waiting')
        for _ in range(2):
            self.call_back(body['CallBackURL'], 'ws_1')
        prompt.payment.refresh_from_db()
        self.assertEqual((prompt.payment.status, prompt.payment.receipt), ('paid', 'TLB4XYZ'))
        self.assertEqual(RoomPayment.objects.filter(user=self.visitor).count(), 1)
        self.assertEqual(self.client.post('/payments/result/forged/', {}).status_code, 404)

    def test_code_comes_later(self):
        prompt, body = self.start()
        self.outcome = (200, {'ResultCode': 0})
        self.assertEqual(self.finish(prompt), 'paid')
        self.call_back(body['CallBackURL'], 'ws_1')
        prompt.payment.refresh_from_db()
        self.assertEqual(prompt.payment.receipt, 'TLB4XYZ')

    def test_cancelled_unknown_and_late(self):
        prompt, body = self.start()
        self.outcome = (200, {'ResultCode': '4999'})
        self.assertEqual(self.finish(prompt), 'waiting')
        age(prompt, minutes=11)
        reminders()
        prompt.refresh_from_db()
        self.assertEqual(prompt.status, 'failed')
        self.outcome = (200, {'ResultCode': '0'})
        self.call_back(body['CallBackURL'], 'ws_1')
        prompt.refresh_from_db()
        self.assertEqual(prompt.status, 'paid')

    def test_no_answer(self):
        with mock.patch('payment.mpesa.call', side_effect=mpesa.NoAnswer()):
            prompt = self.prompt_at(self.book())
        self.assertEqual((prompt.status, prompt.checkout_id), ('waiting', ''))

    def test_refused(self):
        with mock.patch('payment.mpesa.call', side_effect=[(400, {'errorMessage': 'bad'})]):
            prompt = self.prompt_at(self.book())
        self.assertEqual(prompt.status, 'failed')

    def test_numbers(self):
        for text, number in (
                ('0712 345 678', '254712345678'), ('+254 712345678', '254712345678'), ('0110123456', '254110123456'),
                ('254 0712345678', '254712345678'), ('712345678', '254712345678'), ('020123', None), ('+44 7123 456789', None), ('', None)):
            self.assertEqual(mpesa.clean_phone(text), number)


class AdminTest(MoneyTest):
    def test_pages(self):
        admin = self.as_(self.demo)
        for model in ('roompayment', 'bill', 'payout', 'product', 'order', 'prompt'):
            self.assertEqual(admin.get(reverse(f'admin:payment_{model}_changelist')).status_code, 200)

    def test_demo_login_has_bills(self):
        self.assertContains(self.as_(self.demo).get('/payments/'), 'Instalment')
        self.assertEqual(self.as_(self.brian).get('/workspace/payments/').status_code, 200)
