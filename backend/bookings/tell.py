"""Who hears about what happens: the bell on the site, an email, and the open pages."""
import logging

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings

from account.models import User
from homepage.common.SendEmailThread import SendEmailThread
from homepage.models import Room

from .models import Notification

logger = logging.getLogger(__name__)


def push(user):
    """Asks the open pages of this user to look for news. They also look when they load, so a failure is harmless."""
    try:
        async_to_sync(get_channel_layer().group_send)(f'user-{user.id}', {'type': 'news'})
    except Exception as error:
        logger.warning('Live update not sent: %s', error)


def notify(user, text, url, icon='fa-bell'):
    Notification.objects.create(user=user, text=text[:255], url=url, icon=icon)
    push(user)


def send_email(address, subject, text, url):
    SendEmailThread(email=address, subject=subject, message=f'{text}\n\n{settings.SITE_URL}{url}\n\nRentobay').start()


def tell_customer(user, email, subject, text, url, icon):
    if user:
        notify(user, text, url, icon)
    send_email(email, subject, text, url)


def tell_manager(profile, subject, text, url, icon):
    if profile.user:
        notify(profile.user, text, url, icon)
    send_email(profile.email, subject, text, url)


def name_of(item):
    return f'{item.building.building_name} {item.room_name}' if isinstance(item, Room) else str(item)


def add_note(text, note):
    return f'{text} "{note}"' if note else text


def tell_staff(text, url, icon='fa-exclamation-circle'):
    for user in User.objects.filter(is_staff=True, is_active=True):
        notify(user, text, url, icon)
