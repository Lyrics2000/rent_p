"""Talks to M-Pesa (Safaricom's Daraja API). Nothing here touches the database.

MPESA_MODE decides what happens:
  off      the site does not offer M-Pesa
  demo     nothing leaves the site and every payment goes through after a few seconds. Only while DEBUG is on
  sandbox  Safaricom's test system
  live     real money
"""
import base64
import logging
import re

import requests
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

logger = logging.getLogger(__name__)

# The most that one M-Pesa payment can be
LIMIT = 250_000

PAID, WAITING, FAILED = 'paid', 'waiting', 'failed'
# Safaricom's result codes that mean it is over. Anything else counts as "not known yet".
PROBLEMS = {
    '1': 'There was not enough money in the M-Pesa account.',
    '1001': 'Another M-Pesa payment was still busy on this phone. Wait a minute and try again.',
    '1019': 'The request ran out of time. Try again.',
    '1025': 'M-Pesa could not send the request to this phone. Try again.',
    '1032': 'The request was cancelled on the phone.',
    '1037': 'The phone did not answer. Check that it is on and has network, then try again.',
    '2001': 'The PIN was not right.',
    '9999': 'M-Pesa could not send the request to this phone. Try again.',
}


class MpesaError(Exception):
    """M-Pesa said no. The message is for the visitor."""


class NoAnswer(Exception):
    """M-Pesa could not be reached, so nobody knows if it got the request."""


def enabled():
    return settings.MPESA_MODE != 'off'


def clean_phone(text):
    """Returns the number like 254712345678, or None when it cannot have M-Pesa."""
    digits = re.sub(r'\D', '', text or '')
    digits = re.sub(r'^(2540|0)', '254', digits)
    if re.fullmatch(r'[17]\d{8}', digits):
        digits = '254' + digits
    return digits if re.fullmatch(r'254[17]\d{8}', digits) else None


def call(method, path, **options):
    host = 'https://api.safaricom.co.ke' if settings.MPESA_MODE == 'live' else 'https://sandbox.safaricom.co.ke'
    try:
        response = requests.request(method, host + path, timeout=25, **options)
        return response.status_code, response.json()
    except (requests.RequestException, ValueError) as error:
        logger.warning('M-Pesa did not answer %s: %s', path, error)
        raise NoAnswer() from error


def token():
    key = f'mpesa-token-{settings.MPESA_MODE}'
    value = cache.get(key)
    if value is None:
        status, answer = call(
            'GET', '/oauth/v1/generate?grant_type=client_credentials',
            auth=(settings.MPESA_CONSUMER_KEY, settings.MPESA_CONSUMER_SECRET))
        value = answer.get('access_token')
        if not value:
            logger.error('M-Pesa refused our keys (HTTP %s). Check MPESA_CONSUMER_KEY and MPESA_CONSUMER_SECRET.', status)
            raise MpesaError('M-Pesa payments are not working at the moment. Please try again later.')
        cache.set(key, value, 50 * 60)
    return value


def send(path, **body):
    """Adds what every request needs: who we are, and a password made of our number, the passkey and the time."""
    moment = timezone.localtime().strftime('%Y%m%d%H%M%S')
    password = base64.b64encode(f'{settings.MPESA_SHORTCODE}{settings.MPESA_PASSKEY}{moment}'.encode()).decode()
    return call('POST', path, headers={'Authorization': f'Bearer {token()}'}, json={
        'BusinessShortCode': settings.MPESA_SHORTCODE, 'Password': password, 'Timestamp': moment, **body})


def ask(phone, amount, reference, about, callback_url):
    """Puts a payment request on the phone. Returns Safaricom's number for it."""
    status, answer = send(
        '/mpesa/stkpush/v1/processrequest',
        TransactionType='CustomerBuyGoodsOnline' if settings.MPESA_TILL else 'CustomerPayBillOnline',
        Amount=amount, PartyA=phone, PartyB=settings.MPESA_TILL or settings.MPESA_SHORTCODE, PhoneNumber=phone,
        CallBackURL=callback_url, AccountReference=reference[:12], TransactionDesc=about[:13])
    if str(answer.get('ResponseCode')) != '0' or not answer.get('CheckoutRequestID'):
        logger.error('M-Pesa refused a request (HTTP %s): %s', status, answer.get('errorMessage') or answer.get('ResponseDescription'))
        raise MpesaError('M-Pesa could not send the request to your phone. Check the number and try again.')
    return answer['CheckoutRequestID']


def look_up(checkout_id):
    """Asks Safaricom how a request went. Returns PAID, WAITING or FAILED, and a sentence for the customer."""
    try:
        status, answer = send('/mpesa/stkpushquery/v1/query', CheckoutRequestID=checkout_id)
    except (NoAnswer, MpesaError):
        return WAITING, ''
    code = str(answer.get('ResultCode', ''))
    if code == '0':
        return PAID, ''
    if code in PROBLEMS:
        return FAILED, PROBLEMS[code]
    if code:
        logger.info('M-Pesa result %s: %s', code, answer.get('ResultDesc'))
    return WAITING, ''
