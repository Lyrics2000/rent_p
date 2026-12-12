import re
from functools import lru_cache

import requests

# Nominatim answers 403 to the default python-requests User-Agent; its usage policy
# asks every app to identify itself.
NOMINATIM_USER_AGENT = 'Rentobay/1.0'


@lru_cache(maxsize=256)
def search_kenya(**params):
    """Places in Kenya with their boundaries. Cached, as Nominatim allows one request a second."""
    response = requests.get(
        'https://nominatim.openstreetmap.org/search',
        params={'format': 'jsonv2', 'polygon_geojson': 1, 'countrycodes': 'ke', **params},
        headers={'User-Agent': NOMINATIM_USER_AGENT}, timeout=15)
    response.raise_for_status()
    return response.json()


def county_at(lat, lng):
    """The name of the county at a point, or '' outside Kenya."""
    response = requests.get(
        'https://nominatim.openstreetmap.org/reverse',
        params={'format': 'jsonv2', 'zoom': 10, 'lat': float(lat), 'lon': float(lng)},
        headers={'User-Agent': NOMINATIM_USER_AGENT}, timeout=15)
    response.raise_for_status()
    address = response.json().get('address', {})
    return re.sub(r'\s+county$', '', address.get('state', ''), flags=re.IGNORECASE) if address.get('country_code') == 'ke' else ''


def outer_rings(place):
    """The outline(s) of a place as lists of [lon, lat]; empty if it has no boundary."""
    shape = place['geojson']
    if shape['type'] == 'Polygon':
        return [shape['coordinates'][0]]
    if shape['type'] == 'MultiPolygon':
        return [polygon[0] for polygon in shape['coordinates']]
    return []


def is_area(place):
    return (place['category'] in ('boundary', 'place')
            and 'historic' not in place['type'] and bool(outer_rings(place)))


def find_area(query):
    """Find a place in Kenya by name. Returns None when there is no match."""
    query = query.strip()
    places = []
    # Nominatim files counties under "state", and a plain search for "Kwale County"
    # finds banks and schools instead.
    county = re.fullmatch(r'(.+?)\s+county(\s*,\s*kenya)?', query, re.IGNORECASE)
    if county:
        places = [p for p in search_kenya(state=county.group(1), country='Kenya') if is_area(p)]
    if not places and query:
        places = search_kenya(q=query)
    if not places:
        return None

    place = places[0]
    if not is_area(place):
        # Many towns come back as a single point, followed by the area around it.
        lat, lon = float(place['lat']), float(place['lon'])
        for other in places:
            south, north, west, east = map(float, other['boundingbox'])
            if is_area(other) and south <= lat <= north and west <= lon <= east:
                place = other
                break

    return {
        'lat': float(place['lat']),
        'lng': float(place['lon']),
        'boundingbox': place['boundingbox'],
        'coordinates': outer_rings(place) if is_area(place) else [],
    }
