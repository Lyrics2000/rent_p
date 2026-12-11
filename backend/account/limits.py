"""Slows down people who guess passwords or make the site send many emails and text messages."""
from django.core.cache import cache

HOUR = 60 * 60
MINUTES_15 = 15 * 60


def client_ip(request):
    # Set by nginx (frontend/nginx.conf), which is the only way in
    return request.META.get('HTTP_X_REAL_IP') or request.META.get('REMOTE_ADDR', '')


def too_many(action, who, limit, seconds=HOUR):
    """Counts this try, and says whether there were more than limit of them in the last while."""
    key = f'limit:{action}:{str(who).strip().lower()}'.replace(' ', '')[:200]
    cache.add(key, 0, seconds)
    try:
        return cache.incr(key) > limit
    except ValueError:  # it expired in between
        return False


def forget(action, who):
    cache.delete(f'limit:{action}:{str(who).strip().lower()}'.replace(' ', '')[:200])
