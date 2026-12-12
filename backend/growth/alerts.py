"""Saved searches: what they match, and telling people when something new fits."""
import datetime
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.core import signing
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext

from bookings.tell import name_of, notify, send_email
from homepage.property_search import CATEGORIES, choice, inside, matching, number, place_name, search_area
from payment.models import NotPossible

from .models import SavedSearch
from .templatetags.words import look_up

MOST = 20  # for each person
EVERY = datetime.timedelta(hours=1)


def clean(category, data):
    """Only the filters that are on, so the same search always looks the same."""
    filters = {item['name']: choice(category, item['name'], data) for item in CATEGORIES[category]['fields']}
    for edge in ('min', 'max'):
        if number(data.get(edge)):
            filters[edge] = str(int(number(data[edge])))
    if place_name(data.get('place')):
        filters['place'] = data['place']
    filters['location'] = data.get('location_search', data.get('location', '')).strip()[:200]
    filters['near'] = '1' if filters['location'] and data.get('near') else ''
    return {name: value for name, value in filters.items() if value}


def describe(category, filters):
    text = look_up(CATEGORIES[category]['title'])
    where = place_name(filters.get('place')) or filters.get('location', '').split(',')[0]
    if where:
        words = gettext('%(title)s near %(place_name)s') if filters.get('near') else gettext('%(title)s in %(place_name)s')
        text = words % {'title': text, 'place_name': where}
    picked = [label for item in CATEGORIES[category]['fields'] if item['name'] != 'offer'
              for value, label in item['options'] if value == filters.get(item['name'])]
    if filters.get('offer') and filters['offer'] != CATEGORIES[category]['offer']:
        picked += [label for item in CATEGORIES[category]['fields'] if item['name'] == 'offer'
                   for value, label in item['options'] if value == filters['offer']]
    low, high = (f'KSh {int(filters[edge]):,}' if filters.get(edge) else '' for edge in ('min', 'max'))
    if low and high:
        picked.append(f'{low} to {high}')
    elif low or high:
        picked.append(f'from {low}' if low else f'up to {high}')
    return ', '.join([text, *map(look_up, picked)])


def matches(category, filters):
    items = matching(category, filters)
    if filters.get('location'):
        near = bool(filters.get('near'))
        area = search_area(filters['location'], near)
        items = inside(items, filters['location'], area['boundingbox'], near) if area else []
    return list(items)


def page_of(search):
    """Where the search can be seen again."""
    if search.filters.get('location'):
        values = {**search.filters, 'category': search.category, 'location_search': search.filters['location']}
        values.pop('location')
        return f"{reverse('homepage:map_search')}?{urlencode(values)}"
    page = reverse('homepage:listing_listview') if search.category == 'rent' else reverse('homepage:listings', args=[search.category])
    return f'{page}?{urlencode(search.filters)}' if search.filters else page


def save(user, category, data):
    filters = clean(category, data)
    if user.searches.filter(category=category, filters=filters).exists():
        raise NotPossible('You already get alerts for this search.')
    if user.searches.count() >= MOST:
        raise NotPossible(f'You can keep {MOST} alerts. Remove one first.')
    try:
        seen = [item.id for item in matches(category, filters)]
    except requests.RequestException:
        raise NotPossible('The map is not available right now. Please try again.')
    return SavedSearch.objects.create(user=user, category=category, filters=filters, seen=seen)


def stop_link(search):
    return reverse('growth:alert_stop', args=[signing.dumps(search.id, salt='alert')])


def send_alerts():
    """Looks at each saved search once an hour."""
    due = SavedSearch.objects.filter(checked_at__lte=timezone.now() - EVERY, user__is_active=True)
    told = 0
    for search in due.select_related('user').order_by('checked_at')[:100]:
        search.checked_at = timezone.now()
        search.save(update_fields=['checked_at'])
        try:
            found = matches(search.category, search.filters)
        except requests.RequestException:
            continue  # the map service is down, the next hour will do
        new = [item for item in found if item.id not in search.seen and item.manager.user_id != search.user_id]
        if not new:
            continue
        search.seen = sorted({*search.seen, *(item.id for item in found)})
        search.save(update_fields=['seen'])
        tell(search, new)
        told += 1
    return told


def tell(search, new):
    count = f'{len(new)} new propert{"y" if len(new) == 1 else "ies"}'
    url = new[0].get_absolute_url() if len(new) == 1 else page_of(search)
    notify(search.user, f'{count} for your alert: {search}.', url, 'fa-bell')
    if not search.email:
        return
    lines = [f'{name_of(item)}, {item.card["price"]}{item.card["period"]}' for item in new[:10]]
    if len(new) > 10:
        lines.append(f'and {len(new) - 10} more')
    text = '\n'.join([f'{count} for your alert "{search}":', '', *lines, '', f'Stop this alert: {settings.SITE_URL}{stop_link(search)}', '', 'See them:'])
    send_email(search.user.email, f'{count} on Rentobay', text, url)
