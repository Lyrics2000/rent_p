"""Pages for counties and neighbourhoods, and finding out which county a place is in."""
import logging
import statistics
import time

import requests
from django.db.models import Count, Q
from django.utils.text import slugify

from homepage.common.CallLeafet import county_at
from homepage.models import County, Listing, MapLocations, Room
from homepage.property_search import CATEGORIES, matching

logger = logging.getLogger(__name__)
LOOKUPS = 5  # a minute, as the map service allows one a second


def letters(name):
    """The map writes some names with another dash or apostrophe than we do."""
    return ''.join(filter(str.isalpha, name.lower()))


def find_counties():
    """New places get their county from the map, once. Staff can correct it in the admin."""
    found = 0
    for place in MapLocations.objects.filter(county=None, county_checked=False)[:LOOKUPS]:
        try:
            name = county_at(place.main_lat, place.main_lng)
        except (requests.RequestException, ValueError) as error:
            logger.warning('County lookup failed: %s', error)
            return found
        place.county = next((county for county in County.objects.all() if letters(county.name) == letters(name)), None)
        place.county_checked = True
        place.save()
        found += place.county is not None
        time.sleep(1)
    return found


def with_counts(places):
    """The number of properties on the site in each area."""
    return places.annotate(
        rooms=Count('building__room', filter=Q(building__room__approved=True, building__room__paid=False), distinct=True),
        lots=Count('listing', filter=Q(listing__approved=True, listing__taken=False), distinct=True))


def open_areas():
    """Areas that have a property now, as {county: [areas]}. Both carry "total" and "place"."""
    counties = {}
    for area in with_counts(MapLocations.objects.exclude(county=None).select_related('county')).order_by('county__name', 'area_name'):
        area.total = area.rooms + area.lots
        if area.total:
            area.place = f'{area.county.slug}/{slugify(area.area_name)}'
            counties.setdefault(area.county, []).append(area)
    for county, areas in counties.items():
        county.total, county.place = sum(area.total for area in areas), county.slug
    return counties


def rents_of(rooms):
    """The lowest and the usual rent for each type of house."""
    groups = {}
    for room in rooms:
        groups.setdefault(room.room_type, []).append(room.rent)
    return [{'type': kind, 'count': len(rents), 'low': min(rents), 'usual': statistics.median(rents)}
            for kind, rents in sorted(groups.items(), key=lambda group: min(group[1]))]


def sections_of(place):
    """What is on the site in a place, by kind of property."""
    sections = []
    for slug, category in CATEGORIES.items():
        offers = next((item['options'] for item in category['fields'] if item['name'] == 'offer'), [(category['offer'], '')])
        items = [item for offer, _ in offers for item in matching(slug, {'place': place, 'offer': offer})]
        if items:
            sections.append({'slug': slug, 'title': category['title'], 'noun': category['noun'], 'items': items[:6], 'count': len(items), 'rooms': items if slug == 'rent' else []})
    return sections


def newest():
    """For the sitemap: everything that has its own page, with when it last changed."""
    for item in Room.objects.filter(approved=True, paid=False).order_by('-id')[:20000]:
        yield item.get_absolute_url(), item.updated_at
    for item in Listing.objects.filter(approved=True, taken=False).order_by('-id')[:20000]:
        yield item.get_absolute_url(), item.updated_at
