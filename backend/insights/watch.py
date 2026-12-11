"""Tells ALERT_EMAIL when something breaks: an error on a page, a job that fails, an old backup, or a full disk."""
import logging
import shutil
import threading
import time
import traceback
from pathlib import Path

from django.conf import settings
from django.core.cache import cache
from django.core.mail import mail_admins

logger = logging.getLogger(__name__)
HOUR = 60 * 60


class AlertHandler(logging.Handler):
    """Emails errors. The same one at most once an hour, and no details of the visitor."""
    def __init__(self):
        super().__init__(logging.ERROR)
        self.sent = {}

    def is_new(self, key):
        # Kept here and not in Redis, because Redis may be what broke
        now = time.monotonic()
        self.sent = {known: moment for known, moment in self.sent.items() if now - moment < HOUR}
        if key in self.sent or len(self.sent) >= 20:
            return False
        self.sent[key] = now
        return True

    def emit(self, record):
        if not settings.ADMINS or record.name == 'django.security.DisallowedHost':
            return
        try:
            kind = record.exc_info[0].__name__ if record.exc_info and record.exc_info[0] else ''
            place = traceback.extract_tb(record.exc_info[2])[-1] if kind and record.exc_info[2] else None
            key = (record.name, kind, place and (place.filename, place.lineno), '' if kind else str(record.msg))
            if not self.is_new(key):
                return
            request = getattr(record, 'request', None)
            lines = [record.getMessage()]
            if request is not None and hasattr(request, 'method'):
                lines.append(f'Page: {request.method} {request.path}')
            if kind:
                lines.append(''.join(traceback.format_exception(*record.exc_info)))
            lines.append('The same error is not sent again for an hour.')
            subject = f'{kind or "Error"}: {record.getMessage()}'.splitlines()[0][:120]
            threading.Thread(target=self.send, args=(subject, '\n\n'.join(lines))).start()
        except Exception:
            self.handleError(record)

    @staticmethod
    def send(subject, text):
        try:
            mail_admins(subject, text)
        except Exception as error:
            # A warning, so this can not start a circle
            logger.warning('Alert not sent: %s', error)


def once_a_day(key):
    return cache.add(f'told:{key}', 1, 24 * HOUR)


def check_server():
    """Runs each minute with the other jobs, and only speaks up when something is wrong."""
    if settings.BACKUP_DIR:
        good = Path(settings.BACKUP_DIR) / 'last-good'
        age = time.time() - int(good.read_text()) if good.exists() else None
        if age is None and not cache.get('backup-awaited'):
            # A new server gets some time to make the first one
            if cache.add('backup-first-look', 1, 7 * 24 * HOUR):
                cache.set('backup-awaited', 1, 2 * HOUR)
            elif once_a_day('backup'):
                logger.error('There is no backup yet. Look at the log of the backup container.')
        elif age is not None and age > 26 * HOUR and once_a_day('backup'):
            logger.error('The last good backup is %s hours old. Look at the log of the backup container.', round(age / HOUR))
    disk = shutil.disk_usage('/')
    if disk.free < disk.total * .1 and once_a_day('disk'):
        logger.error('The disk is nearly full: %s GB left.', round(disk.free / 1024 ** 3, 1))
