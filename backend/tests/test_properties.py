from django.core.files.uploadedfile import SimpleUploadedFile

from bookings.models import AgentHire
from homepage.models import Building, Listing, Room, RoomMorePic

from .base import SiteTest, picture

PLACE = {'area': 'Testville', 'lat': '-1.2', 'lng': '36.9'}
LAND = {
    **PLACE, 'title': 'Plot <script>alert(1)</script>', 'offer': 'sale', 'price': '900000', 'rent_period': 'month', 'description': 'x',
    'acres': '0.5', 'tenure': 'freehold', 'zoning': 'residential', 'title_status': 'ready', 'tour_fee': '300',
    'booking_deposit': '20000', 'booking_terms': 'Pay in 30 days', 'deposit_instructions': 'Paybill 1'}


class PropertyTest(SiteTest):
    def setUp(self):
        super().setUp()
        self.browser = self.as_(self.owner)

    def add(self, kind, data, **files):
        return self.browser.post(f'/workspace/listings/new/{kind}/', {**data, 'picture': picture(), **files})

    def test_add_edit_and_approve_land(self):
        response = self.add('land', LAND, photos=[picture('b.png'), picture('c.png')], approved='on', featured='on')
        self.assertEqual(response.status_code, 302, response.context and response.context['form'].errors)
        listing = Listing.objects.get(title__startswith='Plot <')
        self.assertEqual((listing.approved, listing.featured, listing.photos.count()), (False, False, 2))
        self.assertEqual((listing.agent, listing.owned_by), (self.owner.agent_profile, self.owner.agent_profile))

        # Hidden until staff approve it
        page = listing.get_absolute_url()
        self.assertEqual(self.client.get(page).status_code, 404)
        self.assertEqual(self.browser.get(page).status_code, 200)
        self.assertEqual(self.as_(self.mercy).get(f'/book/listing/{listing.id}/').status_code, 404)
        self.assertEqual(self.client.get(f'/listing/{listing.id}/visit/').status_code, 404)

        edit = f'/workspace/listings/{listing.id}/'
        self.browser.post(edit, {**LAND, 'price': '950000', 'remove': [listing.photos.first().id]})
        listing.refresh_from_db()
        self.assertEqual((listing.price, listing.photos.count()), (950000, 1))
        self.assertEqual(self.as_(self.brian).get(edit).status_code, 404)

        admin = self.as_(self.demo)
        form = admin.get(f'/admin/homepage/listing/{listing.id}/change/').context['adminform'].form
        data = {name: value for name, value in form.initial.items() if value not in (None, False, '') and name != 'picture'}
        admin.post(f'/admin/homepage/listing/{listing.id}/change/', {
            **data, 'approved': 'on', 'geom': '{"type":"Point","coordinates":[36.9,-1.2]}', 'photos-TOTAL_FORMS': 0, 'photos-INITIAL_FORMS': 0})
        self.assertTrue(self.owner.notifications.filter(text__contains='approved').exists())
        public = self.client.get(page)
        self.assertContains(public, 'Visits cost KSh 300')
        self.assertNotContains(public, '<script>alert(1)')

    def test_listing_checks(self):
        def errors(data, **files):
            return self.add('land', data, **files).context['form'].errors
        self.assertIn('acres', errors({**LAND, 'acres': ''}))
        self.assertIn('lng', errors({**LAND, 'lng': ''}))
        self.assertIn('lease_end', errors({**LAND, 'tenure': 'leasehold'}))
        self.assertIn('photos', errors(LAND, photos=[SimpleUploadedFile('x.html', b'<script>', 'image/png')]))
        self.assertIn('photos', errors(LAND, photos=[picture() for _ in range(13)]))

    def test_home_and_shop(self):
        home = {**PLACE, 'title': 'Home', 'price': '5000000', 'kind': 'villa', 'bedrooms': 3, 'completion': 'ready', 'tenure': 'freehold'}
        shop = {**PLACE, 'title': 'Shop', 'offer': 'rent', 'rent_period': 'month', 'price': '50000', 'kind': 'shop'}
        for kind, data in (('home', home), ('commercial', shop)):
            response = self.add(kind, data)
            self.assertEqual(response.status_code, 302, response.context and response.context['form'].errors)

    def test_building_and_room(self):
        self.browser.post('/workspace/buildings/new/', {
            **PLACE, 'building_name': 'Test Court', 'owner': 'Me', 'no_of_floors': 2, 'no_of_Room': 4, 'parking_space': '10',
            'account_number': '1', 'payment_instructions': 'Pay here', 'payment_deadline': '2027-01-05', 'penalties': '5%',
            'building_main_pic': picture()})
        building = Building.objects.get(building_name='Test Court')
        data = {'room_name': 'T1', 'room_type': '1 Bedroom', 'rent': '20000', 'deposit': '20000', 'floor': 1, 'bathtab_np': 1, 'room_size': '500'}
        new = f'/workspace/buildings/{building.id}/rooms/new/'
        self.browser.post(new, {**data, 'room_picture': picture(), 'photos': [picture()]})
        room = Room.objects.get(room_name='T1')
        self.assertEqual((RoomMorePic.objects.filter(room_id=room).count(), room.approved), (2, False))
        self.browser.post(f'/workspace/rooms/{room.id}/', {**data, 'rent': '21000'})
        room.refresh_from_db()
        self.assertEqual(room.rent, 21000)
        self.assertEqual(self.as_(self.brian).get(new).status_code, 404)
        self.assertEqual(self.client.get(room.get_absolute_url()).status_code, 404)

    def test_hire_an_agent(self):
        listing = self.make_listing()
        hire_page = f'/workspace/hire/listing/{listing.id}/'
        response = self.browser.post(hire_page, {'agent': self.grace.agent_profile.agent_id})
        self.assertIn('agent', response.context['form'].errors)  # not approved
        self.browser.post(hire_page, {'agent': self.brian.agent_profile.agent_id, 'commission': '5%'})
        hire = AgentHire.objects.get(listing=listing)
        answer = f'/workspace/hires/{hire.id}/'

        self.assertEqual(self.browser.post(answer, {'answer': 'accept'}).status_code, 404)
        self.as_(self.brian).post(answer, {'answer': 'accept', 'reply': 'ok'})
        listing.refresh_from_db()
        self.assertEqual((listing.agent, listing.owned_by), (self.brian.agent_profile, self.owner.agent_profile))
        self.assertEqual(self.as_(self.brian).get(f'/workspace/listings/{listing.id}/').status_code, 200)
        self.assertEqual(self.browser.get(f'/workspace/listings/{listing.id}/').status_code, 404)
        self.assertContains(self.browser.get('/workspace/properties/'), 'Managed by Brian')
        self.assertEqual(self.as_(self.brian).get(hire_page).status_code, 404)

        self.browser.post(answer, {'answer': 'end'})
        listing.refresh_from_db()
        self.assertEqual(listing.agent, self.owner.agent_profile)
