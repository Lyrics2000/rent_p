import logging
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from bookings.actions import send_due_reminders
from growth.alerts import send_alerts
from growth.areas import find_counties
from insights.watch import check_server
from payment import billing, sales
from trust.actions import ask_for_reviews, delete_old_documents

logger = logging.getLogger(__name__)

# Each runs on its own, so one that fails does not stop the others
JOBS = (
    billing.check_waiting, billing.add_due_bills, send_due_reminders, billing.send_bill_reminders, sales.end_old_places,
    ask_for_reviews, delete_old_documents,
    find_counties, send_alerts, check_server)


class Command(BaseCommand):
    help = 'Sends reminders, makes rent bills, checks open M-Pesa requests and ends paid places. With --loop it runs every minute.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')

    def handle(self, *args, **options):
        while True:
            for job in JOBS:
                try:
                    count = job()
                    if count:
                        self.stdout.write(f'{job.__name__}: {count}')
                except Exception:
                    if not options['loop']:
                        raise
                    logger.exception('%s failed, trying again in a minute', job.__name__)
            if not options['loop']:
                return
            close_old_connections()
            time.sleep(60)
