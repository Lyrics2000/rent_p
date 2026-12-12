from django.core.management import call_command
from django.test import Client, override_settings

from bookings.models import Conversation
from homepage.models import ContactMessage, Listing, Room

from .base import SiteTest

PUBLIC = [
    '/', '/services/', '/featured/', '/agents/', '/contact/', '/listing_listview/', '/listings/rent/', '/listings/sale/',
    '/listings/land/', '/listings/commercial/', '/auth/', '/auth/signup/', '/auth/signup/?as=owner', '/auth/forgot_password/',
    '/auth/forgot_password/sent/', '/auth/terms/', '/auth/privacy/']
PRIVATE = [
    '/tours/', '/bookings/', '/messages/', '/notifications/', '/auth/settings/', '/paid_rooms/', '/payments/statement/',
    '/all_saved_rooms/', '/workspace/start/']
WORKSPACE = [
    '/workspace/', '/workspace/profile/', '/workspace/tours/', '/workspace/bookings/', '/workspace/properties/',
    '/workspace/hires/', '/workspace/buildings/new/', '/workspace/listings/new/land/', '/workspace/listings/new/home/',
    '/workspace/listings/new/commercial/']
ADMIN = [
    '/admin/', '/admin/account/agent/', '/admin/account/user/', '/admin/homepage/room/', '/admin/homepage/building/',
    '/admin/homepage/listing/', '/admin/homepage/booktour/', '/admin/homepage/contactmessage/', '/admin/bookings/reservation/',
    '/admin/bookings/agenthire/', '/admin/payment/roompayment/']


class PagesTest(SiteTest):
    def test_public_pages(self):
        for path in PUBLIC:
            with self.subTest(path):
                self.assertEqual(self.client.get(path).status_code, 200)

    def test_every_property_page(self):
        for item in [*Room.objects.filter(approved=True), *Listing.objects.filter(approved=True)]:
            with self.subTest(str(item)):
                self.assertEqual(self.client.get(item.get_absolute_url()).status_code, 200)

    def test_private_pages_ask_to_sign_in(self):
        for path in PRIVATE + WORKSPACE + ['/book/room/1/']:
            with self.subTest(path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertIn('/auth/?next=', response.url)

    def test_private_pages_for_every_role(self):
        for user in (self.demo, self.brian, self.faith, self.zawadi, self.samuel, self.grace, self.mercy):
            browser, has_profile = self.as_(user), hasattr(user, 'agent_profile')
            chats = [f'/messages/{chat.id}/' for chat in Conversation.objects.filter(customer=user)]
            for path in PRIVATE + WORKSPACE + chats:
                redirects = path == '/workspace/start/' if has_profile else path in WORKSPACE
                with self.subTest(path, user=user.email):
                    self.assertEqual(browser.get(path).status_code, 302 if redirects else 200)

    def test_admin(self):
        for path in ADMIN:
            with self.subTest(path):
                self.assertEqual(self.as_(self.demo).get(path).status_code, 200)
                self.assertEqual(self.as_(self.mercy).get(path).status_code, 302)

    def test_missing_things_are_404(self):
        browser = self.as_(self.mercy)
        for path in ('/room_detailed/9999/', '/room_detailed/abc/', '/listing/9999/', '/listings/castles/', '/saved_rentals/9999/',
                     '/room_detailed_paid/9999/', '/agents/9999/', '/map_detailed/9999/', '/nothing/'):
            with self.subTest(path):
                self.assertEqual(browser.get(path).status_code, 404)

    def test_removed_test_pages_are_gone(self):
        for path in ('/payments/lipa_na_mpesa/', '/payments/pay_c2b/', '/payments/confirmation_url/', '/booking_payment/1/',
                     '/get_all_data/', '/all_buildinunsaved_roomgs/', '/post_location_coordinates/', '/call_glovo/'):
            with self.subTest(path):
                self.assertEqual(self.as_(self.mercy).post(path).status_code, 404)

    def test_seeding_twice_adds_nothing(self):
        before = Listing.objects.count(), Room.objects.count()
        call_command('seed_demo', verbosity=0)
        self.assertEqual(before, (Listing.objects.count(), Room.objects.count()))

    def test_card_data_hides_the_account_number(self):
        Room.objects.first().building.__class__.objects.update(account_number='SECRET-ACCOUNT')
        edges = {'xminm': -4.9, 'xmaxm': 4.62, 'yminm': 33.9, 'ymaxm': 41.9, 'criteria_location': ''}
        for path, data in (('/get_all_rooms/', edges), ('/filter_room/', {}), ('/search_with_lat/', {'lat': -1.2921, 'lon': 36.7856})):
            with self.subTest(path):
                response = self.client.post(path, data)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json())
                self.assertNotContains(response, 'SECRET-ACCOUNT')

    def test_bad_map_requests(self):
        for path in ('/get_all_rooms/', '/search_with_lat/'):
            self.assertEqual(self.client.post(path, {'lat': 'x'}).status_code, 400)

    def test_rooms_near_me_are_the_closest_first(self):
        rooms = self.client.post('/search_with_lat/', {'lat': -1.2921, 'lon': 36.7856}).json()
        away = [abs(room['card']['point'][0] + 1.2921) + abs(room['card']['point'][1] - 36.7856) for room in rooms]
        self.assertLess(away[0], 0.02)
        self.assertLess(max(away), 0.1)

    def test_paid_room_page_is_only_for_its_people(self):
        room = Room.objects.get(room_name='A4', building__building_name='Kilimani Heights')
        path = f'/room_detailed_paid/{room.id}/'
        self.assertRedirects(self.as_(self.mercy).get(path), room.get_absolute_url())
        self.assertEqual(self.as_(self.brian).get(path).status_code, 200)

    def test_contact(self):
        with override_settings(CONTACT_EMAIL='team@test.local'):
            data = {'name': 'Ann', 'email': 'ann@test.local', 'message': 'Hello <b>there</b>'}
            self.assertRedirects(self.client.post('/contact/', data), '/contact/')
        self.assertEqual(ContactMessage.objects.get().name, 'Ann')
        for _ in range(6):
            self.client.post('/contact/', data)
        self.assertEqual(ContactMessage.objects.count(), 5)

    def test_forms_need_a_csrf_token(self):
        self.assertEqual(Client(enforce_csrf_checks=True).post('/contact/', {}).status_code, 403)
