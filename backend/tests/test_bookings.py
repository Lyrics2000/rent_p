import datetime

from django.core import mail
from django.core.management import call_command
from django.utils import timezone

from bookings.models import Conversation, Reservation
from homepage.models import BookTour

from .base import SiteTest, in_days


class DealTest(SiteTest):
    def setUp(self):
        super().setUp()
        self.listing = self.make_listing()
        self.manager, self.customer = self.as_(self.owner), self.as_(self.visitor)


class TourTest(DealTest):
    def ask(self, browser=None, **changes):
        data = {'starts_at': in_days(3), 'phone': '0711111111', 'email': 'Visitor@test.local', **changes}
        return (browser or self.client).post(f'/listing/{self.listing.id}/visit/', data)

    def test_checks(self):
        for changes, error in (
                ({'starts_at': in_days(-1)}, 'passed'), ({'starts_at': ''}, 'Pick'), ({'starts_at': in_days(200)}, 'three months'),
                ({'phone': ''}, 'phone'), ({'email': 'x'}, 'email')):
            response = self.ask(**changes)
            self.assertEqual(response.status_code, 400)
            self.assertIn(error, response.json()['error'])
        self.assertEqual(self.ask(self.manager).status_code, 400)

    def test_requests_are_limited(self):
        self.assertEqual([self.ask().status_code for _ in range(11)], [200] * 10 + [429])

    def test_whole_tour(self):
        self.assertEqual(self.ask().status_code, 200)
        self.assertEqual({message.to[0] for message in mail.outbox}, {'Visitor@test.local', self.owner.agent_profile.email})
        tour = BookTour.objects.get(email='Visitor@test.local')
        self.assertEqual((tour.fee, tour.status), (300, 'pending'))
        self.customer.get('/tours/')  # signed in with the same email, so it becomes theirs
        tour.refresh_from_db()
        self.assertEqual(tour.user, self.visitor)

        mine, answer = f'/tours/{tour.id}/', f'/workspace/tours/{tour.id}/'
        self.assertEqual(self.as_(self.mercy).post(mine, {'action': 'cancel'}).status_code, 404)
        self.assertEqual(self.as_(self.brian).post(answer, {'answer': 'confirmed'}).status_code, 404)
        self.manager.post(answer, {'answer': 'suggested'})  # without a time
        tour.refresh_from_db()
        self.assertEqual(tour.status, 'pending')
        self.manager.post(answer, {'answer': 'suggested', 'starts_at': in_days(4, '15:30'), 'reply': 'Better'})
        self.assertContains(self.customer.get('/tours/'), 'Accept this time')
        self.customer.post(mine, {'action': 'accept'})
        self.customer.post(mine, {'action': 'reminder', 'remind_before': '3'})
        self.manager.post(answer, {'answer': 'fee'})
        tour.refresh_from_db()
        self.assertEqual((tour.status, tour.fee_paid), ('confirmed', True))
        self.assertEqual(tour.remind_at, tour.starts_at - datetime.timedelta(hours=3))
        self.assertContains(self.customer.get(f'{mine}calendar.ics'), 'DTSTART')
        self.assertEqual(self.as_(self.mercy).get(f'{mine}calendar.ics').status_code, 404)

        BookTour.objects.filter(id=tour.id).update(remind_at=timezone.now() - datetime.timedelta(minutes=1))
        mail.outbox.clear()
        call_command('send_reminders', stdout=open('/dev/null', 'w'))
        call_command('send_reminders', stdout=open('/dev/null', 'w'))
        self.assertEqual(len(mail.outbox), 2)  # one each, once

        self.customer.post(mine, {'action': 'cancel'})
        self.manager.post(answer, {'answer': 'confirmed'})
        tour.refresh_from_db()
        self.assertEqual(tour.status, 'cancelled')


class ChatTest(DealTest):
    def test_chat(self):
        about = f'/messages/about/listing/{self.listing.id}/'
        self.assertEqual(self.customer.get(about).status_code, 200)
        self.assertFalse(Conversation.objects.filter(customer=self.visitor).exists())
        self.customer.post(about, {'text': 'Hi <b>there</b>'})
        chat = Conversation.objects.get(customer=self.visitor)
        page = f'/messages/{chat.id}/'
        self.assertEqual(self.manager.get('/news/').json()['messages'], 1)
        self.assertContains(self.manager.get(page), '&lt;b&gt;')
        self.assertEqual(self.manager.get('/news/').json()['messages'], 0)
        ajax = {'headers': {'x-requested-with': 'XMLHttpRequest'}}
        self.assertTrue(self.manager.post(page, {'text': 'Hello'}, **ajax).json()['success'])
        self.assertEqual(self.manager.post(page, {'text': 'x' * 2001}, **ajax).status_code, 400)
        lines = self.customer.get(f'{page}new/?after={chat.messages.first().id}').json()['messages']
        self.assertEqual([line['mine'] for line in lines], [False])
        for path in (page, f'{page}new/'):
            self.assertEqual(self.as_(self.mercy).get(path).status_code, 404)


class BookingTest(DealTest):
    def setUp(self):
        super().setUp()
        self.page = f'/book/listing/{self.listing.id}/'
        self.data = {'phone': '0711111111', 'terms': 'on', 'receipt': 'QWE123', 'method': 'mpesa', 'message': 'Please'}

    def test_checks(self):
        self.assertContains(self.customer.get(self.page), 'Paybill 1')
        self.assertLessEqual({'terms', 'receipt', 'method'}, set(self.customer.post(self.page, {'phone': '0711111111'}).context['form'].errors))
        self.assertContains(self.manager.post(self.page, self.data), 'You manage')

    def test_accept_and_end(self):
        self.customer.post(self.page, self.data)
        self.assertContains(self.customer.post(self.page, self.data), 'already asked')
        booking = Reservation.objects.get(user=self.visitor)
        self.assertEqual((booking.status, booking.payment.status, booking.terms), ('requested', 'pending', 'Pay in 30 days'))
        self.as_(self.mercy).post(self.page, {**self.data, 'receipt': 'ZZZ'})
        other = Reservation.objects.get(user=self.mercy, listing=self.listing)

        answer = f'/workspace/bookings/{booking.id}/'
        self.assertEqual(self.as_(self.brian).post(answer, {'answer': 'accept'}).status_code, 404)
        self.customer.post(answer, {'answer': 'accept'})
        booking.refresh_from_db()
        self.assertEqual(booking.status, 'requested')

        self.manager.post(answer, {'answer': 'accept', 'reply': 'Welcome'})
        for item in (booking, booking.payment, other, other.payment, self.listing):
            item.refresh_from_db()
        self.assertEqual(
            (booking.status, booking.payment.status, self.listing.taken, other.status, other.payment.status),
            ('accepted', 'paid', True, 'declined', 'failed'))
        self.assertContains(self.customer.get('/payments/statement/'), 'QWE123')
        self.customer.post(f'/bookings/{booking.id}/cancel/')
        self.manager.post(f'/workspace/listing/{self.listing.id}/availability/', {'available': 'yes'})
        booking.refresh_from_db()
        self.listing.refresh_from_db()
        self.assertEqual((booking.status, self.listing.taken), ('accepted', True))

        self.manager.post(answer, {'answer': 'end'})
        self.listing.refresh_from_db()
        self.assertFalse(self.listing.taken)
