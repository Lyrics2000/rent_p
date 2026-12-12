import re
from pathlib import Path

from django.conf import settings
from django.utils.translation import gettext, override

from growth import alerts
from growth.templatetags.words import IN_SCRIPTS, look_up
from homepage.models import Listing

from .base import SiteTest

# Read by the team or by email, and not translated yet
ENGLISH = ('/workspace/', 'app.html', 'app_copy.html')
SAME = {'TV', 'Maisonette', 'Townhouse', 'Villa', 'Min', 'Max'}


class SwahiliTest(SiteTest):
    def setUp(self):
        self.client.post('/i18n/setlang/', {'language': 'sw', 'next': '/'})

    def test_switch(self):
        page = self.client.get('/').content.decode()
        self.assertIn('<html lang="sw">', page)
        self.assertIn('Pata nyumba inayokufaa', page)
        self.assertIn('value="en"', page)
        self.client.post('/i18n/setlang/', {'language': 'en', 'next': '/'})
        self.assertContains(self.client.get('/'), 'Find your perfect home')

    def test_public_and_customer_pages(self):
        self.client.force_login(self.demo)
        land = Listing.objects.filter(category=Listing.LAND, approved=True).first()
        for path, text in (
                ('/listings/land/', 'Vichujio'), (land.get_absolute_url(), 'Kuhusu mali hii'), (land.card['tour_url'], 'Panga ziara'),
                (land.card['book_url'], 'Weka nafasi ya mali hii'), ('/areas/', 'Kaunti na mitaa'), ('/safety/', 'Kaa salama'), ('/alerts/', 'Arifa za utafutaji')):
            with self.subTest(path):
                self.assertContains(self.client.get(path), text)

    def test_money_keeps_its_commas(self):
        self.client.force_login(self.demo)
        page = self.client.get('/payments/statement/').content.decode()
        self.assertRegex(page, r'KSh \d{1,3},\d{3}')
        self.assertNotRegex(page, r'KSh \d{4}')

    def test_workspace_stays_english(self):
        self.client.force_login(self.brian)
        page = self.client.get('/workspace/').content.decode()
        self.assertIn('<html lang="en">', page)
        self.assertNotIn('Kiswahili', page)

    def test_texts_with_numbers(self):
        with override('sw'):
            self.assertEqual(look_up('Rent, January 2027'), 'Kodi, Januari 2027')
            self.assertEqual(look_up('1/8 to 1/4 acre'), 'Ekari 1/8 hadi 1/4')
            self.assertEqual(look_up('Only KSh 60,000 is left on this bill.'), 'Bili hii imebaki KSh 60,000 pekee.')
            self.assertEqual(look_up('Sunset Court'), 'Sunset Court')
            self.assertEqual(alerts.describe('rent', {'max': 60000}), 'Nyumba za kupangisha, hadi KSh 60,000')
        self.assertEqual(alerts.describe('rent', {'max': 60000}), 'Houses for rent, up to KSh 60,000')

    def test_no_text_is_forgotten(self):
        texts = set(IN_SCRIPTS)
        for folder in settings.TEMPLATES[0]['DIRS']:
            for file in Path(folder).rglob('*.html'):
                if not any(part in str(file) for part in ENGLISH):
                    for double, single in re.findall(r"""\{% trans (?:"([^"]*)"|'([^']*)')""", file.read_text()):
                        texts.add(double or single)
        self.assertGreater(len(texts), 300)
        with override('sw'):
            self.assertEqual({text for text in texts if gettext(text) == text} - SAME, set())
