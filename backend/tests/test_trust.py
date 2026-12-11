import datetime

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone

from bookings.models import Conversation, Message, Notification
from homepage.models import BookTour
from trust import actions
from trust.models import Check, Report, Review

from .base import SiteTest, picture


class TrustTest(SiteTest):
    def setUp(self):
        super().setUp()
        self.manager, self.customer, self.staff = self.as_(self.owner), self.as_(self.visitor), self.as_(self.brian)
        type(self.brian).objects.filter(id=self.brian.id).update(is_staff=True, is_superuser=True)
        self.profile = self.owner.agent_profile
        self.listing = self.make_listing(price=500000, featured=False)
        self.page = f'/listing/{self.listing.id}/'

    def send(self, kind, **data):
        self.manager.post('/workspace/verification/', {'kind': kind, 'document': picture('id.png'), **data})
        return Check.objects.filter(profile=self.profile, kind=kind).first()

    def decide(self, check, status, note=''):
        self.staff.post(f'/admin/trust/check/{check.id}/change/', {'status': status, 'note': note})
        check.refresh_from_db()
        self.profile.refresh_from_db()
        self.listing.refresh_from_db()

    def visited(self, days=-2, status=BookTour.CONFIRMED):
        return BookTour.objects.create(
            user=self.visitor, phone='0711111111', email=self.visitor.email, listing=self.listing, status=status,
            starts_at=timezone.now() + datetime.timedelta(days=days))


class DocumentTest(TrustTest):
    def test_badge(self):
        check = self.send('identity')
        self.assertTrue(Notification.objects.filter(user=self.brian, text__contains='to check').exists())
        self.assertContains(self.manager.get('/workspace/verification/'), 'Being checked')
        self.assertNotContains(self.customer.get(self.page), 'class="verified"')
        self.send('identity')
        self.assertEqual(Check.objects.filter(profile=self.profile).count(), 1)

        self.decide(check, 'refused', 'The photo is blurred')
        self.assertIsNone(self.profile.verified_at)
        self.assertContains(self.manager.get('/workspace/verification/'), 'The photo is blurred')
        self.decide(self.send('identity'), 'approved')
        self.assertTrue(self.profile.verified_at)
        self.assertContains(self.customer.get(self.page), 'class="verified"')
        self.assertTrue(self.listing.card['verified'])
        actions.lose_badge(self.profile)
        self.profile.refresh_from_db()
        self.assertIsNone(self.profile.verified_at)

    def test_agents_need_a_licence_too(self):
        grace = self.grace.agent_profile
        actions.decide(grace.checks.get(kind='identity'), True)
        self.assertIsNone(grace.verified_at)
        actions.decide(Check.objects.create(profile=grace, kind='licence'), True)
        self.assertTrue(grace.verified_at)

    def test_only_staff_open_documents(self):
        check = self.send('identity')
        url = f'/documents/{check.id}/'
        for browser in (self.as_(), self.customer, self.manager):
            self.assertEqual(browser.get(url).status_code, 302)
        response = self.staff.get(url)
        self.assertTrue(b''.join(response.streaming_content).startswith(b'\x89PNG'))
        self.assertIn('/private/checks/', check.document.path)

    def test_bad_files(self):
        for name, content in (('a.pdf', b'<html>'), ('a.html', b'%PDF-1'), ('a.png', b'nothing'), ('a.svg', b'<svg/>')):
            self.manager.post('/workspace/verification/', {'kind': 'identity', 'document': SimpleUploadedFile(name, content)})
        self.assertFalse(self.profile.checks.exists())
        self.manager.post('/workspace/verification/', {'kind': 'identity', 'document': SimpleUploadedFile('a.pdf', b'%PDF-1.4 x')})
        self.assertTrue(self.profile.checks.exists())

    def test_title_deed(self):
        other = self.brian.agent_profile.listings.first()
        self.assertIsNone(self.send('title', property=f'listing-{other.id}'))
        self.assertIsNone(self.send('title'))
        self.decide(self.send('title', property=f'listing-{self.listing.id}'), 'approved')
        self.assertTrue(self.listing.title_checked_at)
        self.assertIsNone(self.profile.verified_at)
        self.assertContains(self.customer.get(self.page), 'saw the title deed')

        # Saving without a change keeps it, another title number does not
        edit = f'/workspace/listings/{self.listing.id}/'
        form = self.manager.get(edit).context['form']
        data = {name: form[name].value() for name in form.fields if form[name].value() not in (None, False) and name not in ('picture', 'photos', 'remove')}
        for changes, kept in (({}, True), ({'title_number': 'OTHER/1'}, False)):
            response = self.manager.post(edit, {**data, **changes})
            self.assertEqual(response.status_code, 302, getattr(response, 'context', None) and response.context['form'].errors)
            self.listing.refresh_from_db()
            self.assertEqual(bool(self.listing.title_checked_at), kept)

    def test_files_are_deleted(self):
        check = self.send('identity')
        self.decide(check, 'approved')
        storage, name = check.document.storage, check.document.name
        actions.delete_old_documents()
        self.assertTrue(storage.exists(name))
        Check.objects.filter(id=check.id).update(decided_at=timezone.now() - datetime.timedelta(days=31))
        actions.delete_old_documents()
        check.refresh_from_db()
        self.assertFalse(check.document or storage.exists(name))
        self.assertEqual(self.staff.get(f'/admin/trust/check/{check.id}/change/').status_code, 200)


class ReviewTest(TrustTest):
    def setUp(self):
        super().setUp()
        self.form = f'/review/listing/{self.listing.id}/'
        self.stars = {'property_stars': 4, 'agent_stars': 2, 'text': 'Nice <b>plot</b>'}

    def test_only_after_a_visit(self):
        self.customer.post(self.form, self.stars)
        self.visited(days=2)
        self.visited(status=BookTour.DECLINED)
        self.customer.post(self.form, self.stars)
        self.assertFalse(Review.objects.filter(listing=self.listing).exists())
        self.assertNotContains(self.customer.get(self.page), 'Write a review')

        self.visited()
        self.assertContains(self.customer.get(self.page), 'Write a review')
        self.assertContains(self.customer.get('/tours/'), 'Write a review')
        self.assertContains(self.customer.get(self.form), 'How was it?')
        self.customer.post(self.form, {**self.stars, 'agent_stars': 9})
        self.assertFalse(Review.objects.filter(listing=self.listing).exists())
        self.customer.post(self.form, self.stars)
        self.customer.post(self.form, self.stars)
        review = Review.objects.get(listing=self.listing)
        page = self.as_().get(self.page)
        self.assertContains(page, 'Nice &lt;b&gt;plot')
        self.assertNotContains(page, self.visitor.email.split('@')[0])
        self.assertContains(page, 'A customer')
        agent = f'/agents/{self.profile.agent_id}/'
        self.assertContains(self.as_().get(agent), 'What customers say')
        self.assertContains(self.as_().get('/agents/'), 'from 1 review')

        self.manager.post(f'/workspace/reviews/{review.id}/', {'reply': 'Thanks for coming'})
        self.assertContains(self.as_().get(self.page), 'Thanks for coming')
        self.assertEqual(self.as_(self.faith).post(f'/workspace/reviews/{review.id}/', {'reply': 'x'}).status_code, 404)
        Review.objects.update(hidden=True)
        self.assertNotContains(self.as_().get(self.page), 'Nice')

    def test_asked_once(self):
        self.visited()
        for _ in range(2):
            call_command('send_reminders', stdout=open('/dev/null', 'w'))
        self.assertEqual(Notification.objects.filter(user=self.visitor, text__contains='How was your visit').count(), 1)

    def test_building_shows_its_reviews(self):
        room = self.brian.agent_profile.building_set.first().room_set.first()
        Review.objects.create(user=self.visitor, agent=room.manager, room=room, property_stars=3, agent_stars=3, text='Loud at night')
        for page in (room.get_absolute_url(), room.building.get_absolute_url()):
            self.assertContains(self.as_().get(page), 'Loud at night')


class ReportTest(TrustTest):
    def test_report_and_take_down(self):
        url = f'/report/listing/{self.listing.id}/'
        self.assertContains(self.as_().get(self.page), url)
        self.assertEqual(self.as_().post(url, {'text': 'x'}).status_code, 200)
        self.assertRedirects(self.as_().post(url, {'reason': 'money', 'text': 'Wanted 5,000 first'}), self.page)
        report = Report.objects.get()
        self.assertEqual(self.staff.get('/admin/trust/report/').status_code, 200)
        self.staff.post('/admin/trust/report/', {'action': 'take_down', '_selected_action': report.id})
        self.assertEqual(self.as_().get(self.page).status_code, 404)
        report.refresh_from_db()
        self.assertEqual(report.status, 'taken_down')
        self.assertTrue(Notification.objects.filter(user=self.owner, text__contains='after a report').exists())

    def test_profile_and_limit(self):
        url = f'/report/agent/{self.profile.agent_id}/'
        browser = self.as_()
        for _ in range(12):
            browser.post(url, {'reason': 'fake'})
        self.assertEqual(Report.objects.filter(agent=self.profile).count(), 10)
        actions.take_down(Report.objects.first())
        self.assertEqual(browser.get(url).status_code, 404)


class WarningTest(TrustTest):
    def test_money_words(self):
        for text in ('Send the deposit to my number', 'Use Paybill 247247', 'Please pay a fee of 2,000', 'lipa na mpesa', 'Tuma pesa kwa hii namba'):
            self.assertTrue(actions.asks_for_money(text), text)
        for text in ('See you at 10', 'The gate is open until 6', 'Water is included in the rent', 'It is still available'):
            self.assertFalse(actions.asks_for_money(text), text)

    def test_chat(self):
        chat = Conversation.objects.create(customer=self.visitor, agent=self.profile, listing=self.listing)
        Message.objects.create(conversation=chat, sender=self.owner, text='Send the deposit to my number')
        warning = 'Careful. This message is about money'
        page = f'/messages/{chat.id}/'
        self.assertContains(self.customer.get(page), warning, count=2)  # one is the template for new lines
        self.assertContains(self.manager.get(page), warning, count=1)
        self.assertTrue(self.customer.get(f'{page}new/?after=0').json()['messages'][0]['risky'])
        self.assertFalse(self.manager.get(f'{page}new/?after=0').json()['messages'][0]['risky'])

    def test_pages(self):
        self.assertContains(self.as_().get('/safety/'), 'verified badge')
        self.assertContains(self.as_().get(self.page), 'have not checked the ID')
        self.assertContains(self.customer.get(f'/book/listing/{self.listing.id}/'), 'cannot get this money back')
