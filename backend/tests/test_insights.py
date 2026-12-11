import datetime
import logging
import tempfile
import time
from pathlib import Path
from unittest import mock

from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from bookings.models import Reservation
from homepage.models import Listing
from insights import reports, watch
from insights.models import DayCount

from .base import SiteTest

PHONE = {'HTTP_USER_AGENT': 'Mozilla/5.0 (Linux; Android 14)'}


class CountingTest(SiteTest):
    def setUp(self):
        cache.clear()
        DayCount.objects.all().delete()
        self.land = Listing.objects.filter(category=Listing.LAND, approved=True, taken=False, agent__user=self.brian).first() or Listing.objects.filter(
            category=Listing.LAND, approved=True, taken=False).first()
        self.url = self.land.get_absolute_url()

    def numbers(self, kind='view'):
        return sum(DayCount.objects.filter(kind=kind).values_list('number', flat=True))

    def test_a_visitor_counts_once_a_day(self):
        self.client.get(self.url, **PHONE)
        self.client.get(self.url, **PHONE)
        self.assertEqual(self.numbers(), 1)
        self.client.get(self.url, HTTP_X_REAL_IP='41.90.1.1', **PHONE)
        self.assertEqual(self.numbers(), 2)

    def test_robots_staff_and_the_manager_do_not_count(self):
        self.client.get(self.url, HTTP_USER_AGENT='Googlebot/2.1')
        self.client.force_login(self.demo)
        self.client.get(self.url, **PHONE)
        self.client.force_login(self.land.manager.user)
        self.client.get(self.url, **PHONE)
        self.assertEqual(self.numbers(), 0)

    def test_phone_and_share(self):
        self.assertContains(self.client.get(self.url, **PHONE), f'data-subject="listing-{self.land.id}"')
        for kind in ('call', 'share', 'view', 'other'):
            self.assertEqual(self.client.post('/press/', {'subject': f'listing-{self.land.id}', 'kind': kind}, **PHONE).status_code, 204)
        for subject in ('listing-999999', 'user-1', 'listing-x', ''):
            self.assertEqual(self.client.post('/press/', {'subject': subject, 'kind': 'call'}, **PHONE).status_code, 204)
        self.assertEqual((self.numbers('call'), self.numbers('share'), self.numbers()), (1, 1, 1))

    def test_report(self):
        manager, today = self.land.manager, timezone.localdate()
        before = reports.report(manager, 30)['now']
        DayCount.objects.create(day=today, kind='view', number=40, listing=self.land)
        DayCount.objects.create(day=today - datetime.timedelta(days=40), kind='view', number=10, listing=self.land)
        DayCount.objects.create(day=today, kind='call', number=3, listing=self.land)
        Reservation.objects.create(user=self.visitor, listing=self.land, phone='0712345678', status=Reservation.ACCEPTED, answered_at=timezone.now())
        report = reports.report(manager, 30)
        self.assertEqual((report['now']['views'], report['now']['leads']), (40, before['leads'] + 4))
        self.assertEqual(report['now']['booked'], before['booked'] + 1)
        self.assertEqual(report['views_change'], 300)
        row = next(row for row in report['rows'] if row['card']['key'] == f'listing-{self.land.id}')
        self.assertEqual(row['views'], 40)
        self.assertEqual(sum(bar['number'] for bar in report['charts'][0]['bars']), 40)
        self.assertEqual([len(reports.report(manager, days)['charts'][0]['bars']) for days in (7, 30, 90)], [7, 30, 13])
        # Others do not see these numbers
        self.assertEqual(reports.report(self.owner.agent_profile if hasattr(self.owner, 'agent_profile') else self.owner.open_profile(), 30)['now']['views'], 0)

    def test_pages(self):
        for user in (self.brian, self.grace, self.zawadi, self.owner):
            self.client.force_login(user)
            for days in ('7', '90', 'x'):
                self.assertContains(self.client.get('/workspace/numbers/', {'days': days}), 'How people got in touch')
            self.assertEqual(self.client.get('/numbers/').status_code, 302)
        self.client.force_login(self.demo)
        self.assertContains(self.client.get('/numbers/'), 'How people got in touch')


class WatchTest(SiteTest):
    def setUp(self):
        cache.clear()

    def test_health(self):
        self.assertEqual(self.client.get('/health/').json(), {'ok': True})
        with mock.patch('insights.views.connection.cursor', side_effect=OSError):
            self.assertEqual(self.client.get('/health/').status_code, 503)

    @override_settings(ADMINS=[('Me', 'me@test.local')])
    def test_an_error_is_mailed_once(self):
        handler, log = watch.AlertHandler(), logging.getLogger('a.page')
        log.propagate = False  # the site has this handler as well
        log.addHandler(handler)
        self.addCleanup(log.removeHandler, handler)
        with mock.patch('insights.watch.threading.Thread') as thread:
            thread.side_effect = lambda target, args: mock.Mock(start=lambda: target(*args))
            for _ in range(3):
                try:
                    raise ValueError('broken')
                except ValueError:
                    log.exception('Page failed')
            log.warning('Not worth an email')
            log.error('Something else')
        self.assertEqual([message.subject for message in mail.outbox], ['[Rentobay] ValueError: Page failed', '[Rentobay] Error: Something else'])
        self.assertIn("ValueError: broken", mail.outbox[0].body)

    def test_old_backup(self):
        with tempfile.TemporaryDirectory() as folder, override_settings(BACKUP_DIR=folder):
            good = Path(folder) / 'last-good'
            good.write_text(str(int(time.time()) - 3600))
            with self.assertNoLogs('insights.watch', 'ERROR'):
                watch.check_server()
            good.write_text(str(int(time.time()) - 30 * 3600))
            with self.assertLogs('insights.watch', 'ERROR') as seen:
                watch.check_server()
                watch.check_server()
            self.assertEqual(len(seen.output), 1)
