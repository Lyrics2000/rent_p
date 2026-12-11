import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from bookings.actions import send_due_reminders


class Command(BaseCommand):
    help = 'Sends the tour reminders that are due. With --loop it checks every minute until it is stopped.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')

    def handle(self, *args, **options):
        while True:
            try:
                count = send_due_reminders()
                if count:
                    self.stdout.write(f'{count} tour reminders sent.')
            except Exception as error:
                if not options['loop']:
                    raise
                self.stderr.write(f'Reminders failed, trying again in a minute: {error}')
            if not options['loop']:
                return
            close_old_connections()
            time.sleep(60)
