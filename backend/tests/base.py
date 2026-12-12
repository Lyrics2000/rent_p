import datetime
import io
import shutil
import tempfile
from unittest import mock

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from PIL import Image

from account.models import User
from homepage.common.SendEmailThread import SendEmailThread
from homepage.models import Listing

MEDIA = tempfile.mkdtemp()
PASSWORD = 'a-demo-password-9'
PEOPLE = {'DEMO_USER_EMAIL': 'demo@example.com', 'DEMO_USER_PASSWORD': PASSWORD}


def picture(name='a.png'):
    data = io.BytesIO()
    Image.new('RGB', (30, 20), 'red').save(data, 'PNG')
    return SimpleUploadedFile(name, data.getvalue(), 'image/png')


def in_days(days, time='10:00'):
    return (timezone.localtime() + datetime.timedelta(days=days)).strftime('%Y-%m-%d') + 'T' + time


class Browser(Client):
    """Runs what waits for the end of the transaction after each request, as on the real site."""
    def request(self, **request):
        with TestCase.captureOnCommitCallbacks(execute=True):
            return super().request(**request)


@override_settings(
    MEDIA_ROOT=MEDIA, PRIVATE_ROOT=MEDIA + '/private', CACHES={'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}},
    CHANNEL_LAYERS={'default': {'BACKEND': 'channels.layers.InMemoryChannelLayer'}},
    STORAGES={'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
              'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}},
    SECURE_SSL_REDIRECT=False, MPESA_MODE='off')
class SiteTest(TestCase):
    """Starts from the demo data. Emails land in mail.outbox at once, and no SMS leaves."""
    client_class = Browser

    @classmethod
    def setUpTestData(cls):
        with mock.patch.dict('os.environ', PEOPLE), cls.captureOnCommitCallbacks(execute=False):
            call_command('seed_demo', verbosity=0)
        cls.demo = User.objects.get(email='demo@example.com')
        for name in ('brian.otieno', 'faith.wanjiru', 'zawadi.njeri', 'samuel.kiptoo', 'grace.achieng', 'mercy.atieno'):
            setattr(cls, name.split('.')[0], User.objects.get(email=f'{name}@example.com'))
        cls.owner = User.objects.create_user('owner@test.local', PASSWORD)
        User.objects.filter(id=cls.owner.id).update(
            name='Test Owner', role=User.OWNER, phone='0712345678', email_confirmed_at=timezone.now())
        cls.owner.refresh_from_db()
        profile = cls.owner.open_profile()
        profile.approved = True
        profile.save()
        cls.visitor = User.objects.create_user('visitor@test.local', PASSWORD)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        cache.clear()
        for target, value in (('start', SendEmailThread.run),):
            patcher = mock.patch.object(SendEmailThread, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch('homepage.common.sendsms.requests.request', side_effect=AssertionError('an SMS was sent'))
        self.sms = mock.patch('homepage.common.sendsms.sendSms.send_sms', return_value=None).start()
        self.addCleanup(mock.patch.stopall)
        patcher.start()
        mock.patch('growth.areas.county_at', return_value='').start()
        mock.patch('growth.areas.time.sleep').start()

    def as_(self, user=None):
        browser = Browser()
        if user:
            browser.force_login(user, backend='django.contrib.auth.backends.ModelBackend')
        return browser

    def make_listing(self, **changes):
        """A plot of self.owner that is on the site."""
        listing = Listing.objects.get(reference='DEMO-LAND-01')
        listing.pk = None
        listing._state.adding = True
        values = {
            'title': 'Test plot', 'reference': '', 'agent': self.owner.agent_profile, 'owned_by': self.owner.agent_profile,
            'tour_fee': 300, 'booking_deposit': 20000, 'booking_terms': 'Pay in 30 days', 'deposit_instructions': 'Paybill 1',
            'approved': True, 'taken': False, **changes}
        for name, value in values.items():
            setattr(listing, name, value)
        listing.save()
        return listing
