import datetime
import json
import re
from unittest import mock

import requests
from django.core import mail
from django.utils import timezone

from bookings.models import Notification
from growth import alerts, areas
from growth.models import SavedSearch
from homepage.models import MapLocations

from .base import SiteTest


class AlertTest(SiteTest):
    def setUp(self):
        super().setUp()
        self.customer = self.as_(self.visitor)
        self.search = {'category': 'land', 'offer': 'sale', 'place': 'kiambu/juja', 'max': '3000000', 'zoning': 'nonsense'}

    def an_hour_later(self):
        SavedSearch.objects.update(checked_at=timezone.now() - datetime.timedelta(hours=2))
        mail.outbox.clear()
        return alerts.send_alerts()

    def test_tells_once(self):
        self.customer.post('/alerts/new/', self.search)
        saved = SavedSearch.objects.get()
        self.assertEqual(saved.filters, {'offer': 'sale', 'place': 'kiambu/juja', 'max': '3000000'})
        self.assertEqual(str(saved), 'Land in Juja, up to KSh 3,000,000')
        self.assertContains(self.customer.get('/alerts/'), 'Land in Juja')
        self.customer.post('/alerts/new/', self.search)
        self.assertEqual(SavedSearch.objects.count(), 1)

        self.assertEqual(alerts.send_alerts(), 0)
        self.assertEqual(self.an_hour_later(), 0)
        new = self.make_listing(price=2000000)
        self.make_listing(price=9000000, title='Too dear')
        self.make_listing(price=2000000, title='Not approved', approved=False)
        self.assertEqual(self.an_hour_later(), 1)
        self.assertEqual(Notification.objects.get(user=self.visitor).url, new.get_absolute_url())
        body = mail.outbox[0].body
        self.assertIn('Test plot, KSh 2,000,000', body)
        self.assertNotIn('Too dear', body)
        self.assertEqual(self.an_hour_later(), 0)

        stop = re.search(r'/alerts/stop/\S+', body).group()
        self.assertContains(self.as_().get(stop), 'Stop this alert?')
        self.assertTrue(SavedSearch.objects.exists())
        self.assertContains(self.as_().post(stop), 'The alert is off')
        self.assertFalse(SavedSearch.objects.exists())
        self.assertEqual(self.as_().get('/alerts/stop/x:y:z/').status_code, 404)

    def test_sign_in_first(self):
        browser = self.as_()
        response = browser.post('/alerts/new/', self.search)
        self.assertIn('next=/alerts/new/', response.url)
        browser.force_login(self.visitor, backend='django.contrib.auth.backends.ModelBackend')
        browser.get('/alerts/new/')
        self.assertTrue(self.visitor.searches.exists())

    def test_change(self):
        self.customer.post('/alerts/new/', self.search)
        saved = SavedSearch.objects.get()
        url = f'/alerts/{saved.id}/'
        self.assertEqual(self.as_(self.mercy).post(url, {'action': 'remove'}).status_code, 404)
        self.customer.post(url, {})
        self.make_listing(price=2000000)
        self.assertEqual(self.an_hour_later(), 1)
        self.assertFalse(mail.outbox)
        self.customer.post(url, {'action': 'remove'})
        self.assertFalse(SavedSearch.objects.exists())

    def test_map_search(self):
        box = {'lat': -1.1, 'lng': 37.0, 'boundingbox': ['-1.2', '-1.0', '36.9', '37.1'], 'coordinates': []}
        with mock.patch('growth.alerts.find_area', return_value=box), mock.patch('homepage.property_search.find_area', return_value=box):
            self.customer.post('/alerts/new/', {'category': 'land', 'location_search': 'Juja, Kiambu'})
            saved = SavedSearch.objects.get()
            self.assertEqual(str(saved), 'Land in Juja')
            self.assertIn('/map_search?', alerts.page_of(saved))
            self.make_listing(price=1)
            self.assertEqual(self.an_hour_later(), 1)
        with mock.patch('growth.alerts.find_area', side_effect=requests.ConnectionError):
            self.make_listing(price=2)
            self.assertEqual(self.an_hour_later(), 0)


class AreaTest(SiteTest):
    def test_pages(self):
        self.assertContains(self.as_().get('/areas/'), '/areas/nairobi/kilimani/')
        for page, text in (('/areas/nairobi/', 'Rent in Nairobi'), ('/areas/nairobi/kilimani/', 'Property in Kilimani'),
                           ('/areas/muranga/', 'Nothing here right now'), ('/listing_listview/?place=nairobi/kilimani', 'Houses for rent in Kilimani')):
            self.assertContains(self.as_().get(page), text)
        self.assertContains(self.as_().get('/areas/muranga/'), 'noindex')
        for page in ('/areas/atlantis/', '/areas/nairobi/mombasa/', '/areas/nairobi/nowhere/'):
            self.assertEqual(self.as_().get(page).status_code, 404)

    def test_filter(self):
        count = lambda place: len(self.as_().post('/filter_room/', {'category': 'rent', 'place': place}).json())
        self.assertTrue(0 < count('nairobi/kilimani') < count('nairobi') < count(''))
        self.assertEqual(count('atlantis'), 0)
        page = self.as_().get('/listing_listview/?min=50000&max=80000')
        self.assertTrue(all(50000 <= room.rent <= 80000 for room in page.context['items']))
        self.assertContains(page, 'value="50000"')

    def test_counties_are_found(self):
        place = MapLocations.objects.create(area_name='Wundanyi', main_lat='-3.4', main_lng='38.36')
        with mock.patch('growth.areas.county_at', return_value='Taita–Taveta'):
            areas.find_counties()
        place.refresh_from_db()
        self.assertEqual((place.county and place.county.name, place.county_checked), ('Taita-Taveta', True))


class SharingTest(SiteTest):
    def test_property_page(self):
        listing = self.make_listing(price=500000, description='</script><script>alert(1)</script>')
        page = self.as_().get(listing.get_absolute_url())
        self.assertContains(page, 'https://wa.me/?text=Test%20plot')
        self.assertContains(page, f'<link rel="canonical" href="http://localhost:8000{listing.get_absolute_url()}">')
        self.assertNotContains(page, '<script>alert(1)')
        data = re.search(r'<script type="application/ld\+json">(.*?)</script>', page.content.decode()).group(1)
        self.assertEqual(json.loads(data)['offers']['price'], 500000)

    def test_sitemap(self):
        hidden = self.make_listing(approved=False)
        page = self.as_().get('/sitemap.xml')
        self.assertContains(page, '/areas/nairobi/kilimani/</loc>')
        self.assertNotContains(page, f'{hidden.get_absolute_url()}<')
        self.assertContains(self.as_().get('/robots.txt'), 'Disallow: /workspace/')

    def test_app(self):
        icons = self.as_().get('/manifest.webmanifest').json()['icons']
        self.assertEqual(len(icons), 3)
        worker = self.as_().get('/sw.js')
        self.assertEqual(worker['Content-Type'].split(';')[0], 'text/javascript')
        self.assertContains(worker, "'/offline/'")
        self.assertContains(self.as_().get('/offline/'), 'You are offline')
