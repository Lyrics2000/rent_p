"""The kinds of property people can search, and the filters that make sense for each.

The search forms, the list pages and the map are all built from CATEGORIES, so a new filter only
has to be added here.
"""
import datetime
import json
import math

import requests
from django.db.models import Max, Min
from django.utils.text import slugify
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from .common.CallLeafet import find_area
from .models import ROOM_TYPES, County, Listing, MapLocations, Room, SavedRooms

RENT_STEPS = [5000, 10000, 15000, 20000, 30000, 50000, 75000, 100000, 150000, 200000, 300000, 500000]
SALE_STEPS = [500000, 1000000, 2000000, 3000000, 5000000, 8000000, 12000000, 20000000, 35000000, 50000000, 100000000]
PRICE_STEPS = {Listing.RENT: RENT_STEPS, Listing.SALE: SALE_STEPS}

# Acres, as (more than, up to)
LAND_SIZES = {
    'eighth': (0, 0.13), 'quarter': (0.13, 0.25), 'half': (0.25, 0.5), 'one': (0.5, 1),
    'five': (1, 5), 'twenty': (5, 20), 'more': (20, None),
}


def field(name, label, anything, options):
    """anything is the text of the choice that leaves the filter off, or None if one must be picked."""
    return {'name': name, 'label': label, 'anything': anything, 'options': list(options)}


def toggle(name, label):
    """A filter that is only on or off."""
    return {**field(name, name, None, [('yes', label)]), 'toggle': True}


PARKING, TOUR = toggle('parking', 'With parking'), toggle('tour', '3D tour or video')

CATEGORIES = {
    'rent': {
        'tab': 'Rent', 'icon': 'fa-key', 'title': 'Houses for rent', 'offer': Listing.RENT,
        'fields': [
            field('beds', 'Room type', 'Any type', ROOM_TYPES), PARKING,
            toggle('security', 'With security'), toggle('balcony', 'With a balcony'), TOUR],
    },
    'sale': {
        'tab': 'Buy', 'icon': 'fa-home', 'title': 'Homes for sale', 'offer': Listing.SALE,
        'fields': [
            field('kind', 'Home type', 'Any type', Listing.HOME_KINDS),
            field('bedrooms', 'Bedrooms', 'Any number', [(str(n), f'{n} or more') for n in range(1, 6)]),
            field('completion', 'Stage', 'Ready or off plan', Listing.COMPLETION), PARKING, TOUR,
        ],
    },
    'land': {
        'tab': 'Land', 'icon': 'fa-map', 'title': 'Land', 'offer': Listing.SALE,
        'fields': [
            field('offer', 'Buy or lease', None, [(Listing.SALE, 'For sale'), (Listing.RENT, 'To lease')]),
            field('zoning', 'Land use', 'Any use', Listing.ZONING),
            field('size', 'Size', 'Any size', [
                ('eighth', 'Up to 1/8 acre (50 x 100)'), ('quarter', '1/8 to 1/4 acre'), ('half', '1/4 to 1/2 acre'),
                ('one', '1/2 to 1 acre'), ('five', '1 to 5 acres'), ('twenty', '5 to 20 acres'), ('more', 'Over 20 acres')]),
            field('tenure', 'Ownership', 'Any ownership', Listing.TENURE),
            field('years_left', 'Lease left', 'Any lease length', [(str(n), f'{n} years or more') for n in (20, 40, 60, 80)]),
            field('title_status', 'Title deed', 'Any title status', Listing.TITLE_STATUS),
            toggle('water', 'With water'), toggle('electricity', 'With electricity'), TOUR,
        ],
    },
    'commercial': {
        'tab': 'Commercial', 'icon': 'fa-store', 'title': 'Commercial space', 'offer': Listing.RENT,
        'fields': [
            field('offer', 'Rent or buy', None, [(Listing.RENT, 'To let'), (Listing.SALE, 'For sale')]),
            field('kind', 'Space type', 'Any type', Listing.COMMERCIAL_KINDS),
            field('floor_space', 'Floor space', 'Any size', [(str(n), f'{n:,} sqft or more') for n in (500, 1000, 2500, 5000, 10000)]),
            PARKING, TOUR,
        ],
    },
}

LISTING_CATEGORIES = {'sale': Listing.HOME, 'land': Listing.LAND, 'commercial': Listing.COMMERCIAL}


def category_of(data):
    return data.get('category') if data.get('category') in CATEGORIES else 'rent'


def number(value):
    """A price someone typed or picked, or None."""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) else None


def choice(slug, name, data):
    """The picked option of a filter, or '' when it is off or not one of the options."""
    for item in CATEGORIES[slug]['fields']:
        if item['name'] == name:
            picked = data.get(name)
            if picked in [value for value, _ in item['options']]:
                return picked
            return CATEGORIES[slug]['offer'] if name == 'offer' else ''
    return ''


def find_place(place):
    """The county and the area of "nairobi" or "nairobi/kilimani". Both are None when there is no such place."""
    county_slug, _, area_slug = (place or '').partition('/')
    county = county_slug and next((county for county in County.objects.all() if county.slug == county_slug), None)
    if not county:
        return None, None
    if not area_slug:
        return county, None
    area = next((area for area in county.maplocations_set.all() if slugify(area.area_name) == area_slug), None)
    return (county, area) if area else (None, None)


def place_name(place):
    county, area = find_place(place)
    return area.area_name if area else county.name if county else ''


def places_for(slug, picked=''):
    """The counties and areas that have this kind of property, for the filter of the list pages."""
    link = 'building__l_name' if slug == 'rent' else 'l_name'
    areas = MapLocations.objects.filter(
        id__in=everything(slug).values(link)).exclude(county=None).select_related('county').order_by('county__name', 'area_name')
    options = []
    for area in areas:
        if not options or options[-1]['name'] != area.county.name:
            options.append({'value': area.county.slug, 'name': area.county.name, 'areas': []})
        options[-1]['areas'].append((f'{area.county.slug}/{slugify(area.area_name)}', area.area_name))
    known = {value for option in options for value in (option['value'], *(value for value, _ in option['areas']))}
    if picked and picked not in known and place_name(picked):
        options.append({'value': picked, 'name': place_name(picked), 'areas': []})
    return options


def offer_of(slug, data):
    return choice(slug, 'offer', data) or CATEGORIES[slug]['offer']


def form_for(slug, data=None):
    """One category with its filters ready for a template. data holds what was picked."""
    data = data or {}
    category = {'slug': slug, **CATEGORIES[slug]}
    category['fields'] = [
        {**item, 'value': choice(slug, item['name'], data),
         'off': item['name'] == 'years_left' and choice(slug, 'tenure', data) != Listing.LEASEHOLD}
        for item in category['fields']]
    category['prices'] = [(str(step), f'KSh {step:,}') for step in PRICE_STEPS[offer_of(slug, data)]]
    category['steps'] = json.dumps(PRICE_STEPS)
    category['min'], category['max'] = str(data.get('min') or ''), str(data.get('max') or '')
    return category


def everything(slug):
    """Every property of a category that can be shown."""
    if slug == 'rent':
        return Room.objects.filter(approved=True, paid=False).select_related('building__l_name', 'building__agent').order_by('id')
    return Listing.objects.filter(
        category=LISTING_CATEGORIES[slug], approved=True, taken=False).select_related('l_name', 'agent').order_by('-featured', 'id')


def matching(slug, data, price=True):
    """The properties of a category that pass the filters in data. Filters that are off are ignored."""
    items = everything(slug)
    column = 'rent' if slug == 'rent' else 'price'
    filters = {}
    if price and number(data.get('min')) is not None:
        filters[column + '__gte'] = number(data['min'])
    if price and number(data.get('max')) is not None:
        filters[column + '__lte'] = number(data['max'])

    link = 'building__l_name' if slug == 'rent' else 'l_name'
    county, area = find_place(data.get('place'))
    if area:
        filters[link] = area
    elif county:
        filters[link + '__county'] = county
    elif data.get('place'):
        return items.none()

    def picked(name):
        return choice(slug, name, data)

    if slug == 'rent':
        if picked('beds'):
            filters['room_type'] = picked('beds')
        if picked('balcony'):
            filters['balcony'] = True
        if picked('security'):
            filters['building__security'] = True
        if picked('parking'):
            items = items.exclude(building__parking_space__iregex=r'^\s*(0|no|none)?\s*$')
        return items.filter(**filters)

    filters['offer'] = offer_of(slug, data)
    for name in ('kind', 'completion', 'zoning', 'tenure', 'title_status'):
        if picked(name):
            filters[name] = picked(name)
    if picked('bedrooms'):
        filters['bedrooms__gte'] = int(picked('bedrooms'))
    if picked('floor_space'):
        filters['floor_space__gte'] = int(picked('floor_space'))
    if picked('parking'):
        filters['parking__gte'] = 1
    for name in ('water', 'electricity'):
        if picked(name):
            filters[name] = True
    if picked('size'):
        more_than, up_to = LAND_SIZES[picked('size')]
        filters['acres__gt'] = more_than
        if up_to:
            filters['acres__lte'] = up_to
    if picked('years_left') and picked('tenure') == Listing.LEASEHOLD:
        filters['lease_end__gte'] = datetime.date.today() + datetime.timedelta(days=365.25 * int(picked('years_left')))
    return items.filter(**filters)


def only_saved(slug, items, user):
    column = 'room_id' if slug == 'rent' else 'listing_id'
    saved = SavedRooms.objects.filter(user=user, liked=True, **{column + '__isnull': False})
    return items.filter(id__in=saved.values(column))


def price_limits(slug, items):
    """The lowest and highest price for each offer, for the price slider."""
    if slug == 'rent':
        groups = {Listing.RENT: items.aggregate(low=Min('rent'), high=Max('rent'))}
    else:
        groups = {offer: items.filter(offer=offer).aggregate(low=Min('price'), high=Max('price'))
                  for offer in (Listing.SALE, Listing.RENT)}
    return {offer: [math.floor(group['low'] or 0), math.ceil(group['high'] or 0)] for offer, group in groups.items()}


def slider(slug, items, data=None):
    limits = price_limits(slug, items)
    low, high = limits[offer_of(slug, data or {})]
    return {'low': low, 'high': high, 'limits': json.dumps(limits)}


AROUND_AREA, AROUND_POINT = 3, 5  # kilometres
KM = 1 / 111.2  # in degrees. Kenya is on the equator, so this is right in both directions


def outlines(area):
    return unary_union([Polygon(ring).buffer(0) for ring in area['coordinates']])


def search_area(place, near=False):
    """Where a search looks: the outline of the place, and some way around it when it has to be near. None when there is no such place."""
    area = find_area(place)
    if not area or (area['coordinates'] and not near):
        return area
    if area['coordinates']:
        shape = outlines(area).buffer(AROUND_AREA * KM)
    else:
        shape = Point(area['lng'], area['lat']).buffer(AROUND_POINT * KM)
    west, south, east, north = shape.bounds
    shapes = getattr(shape.simplify(KM / 20), 'geoms', None) or [shape.simplify(KM / 20)]
    return {**area, 'boundingbox': [south, north, west, east], 'coordinates': [[list(point) for point in shape.exterior.coords] for shape in shapes]}


def inside(items, place, box, near=False):
    """The items in a searched place. box is its south, north, west and east edge."""
    south, north, west, east = map(float, box)
    found = [item for item in items if item.point and south <= item.point.y <= north and west <= item.point.x <= east]

    # A bounding box also covers parts of the neighbouring areas
    try:
        area = search_area(place, near) if place else None
    except requests.RequestException:
        area = None
    if area:
        outline = outlines(area)
        found = [item for item in found if outline.contains(Point(item.point.x, item.point.y))]
    return found


def near(items, lat, lng, km=5):
    """The items within km of a place, the closest first."""
    def distance(item):
        north = (item.point.y - lat) * 111.2
        east = (item.point.x - lng) * 111.2 * math.cos(math.radians(lat))
        return math.hypot(north, east)

    found = [(distance(item), item.id, item) for item in items if item.point]
    return [item for away, _, item in sorted(found) if away <= km]
