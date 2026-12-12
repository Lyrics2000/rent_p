"""Load fictional listings around Kenya so every page has something to show.

Runs on startup when SEED_DEMO_DATA=True. It adds only the listings that are missing and
leaves other data alone, so it is safe to run again.
"""
import datetime
import os
import shutil

from django.conf import settings
from django.contrib.gis.geos import Point
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from account.models import Agent, User
from homepage.demo_people import PROFILES, create_people, create_profiles
from homepage.demo_plots import draw_plot
from insights.demo import create_counts
from trust.demo import create_trust
from homepage.models import (
    Booking, BookingRequest, Building, BuildingMorePic, County, Listing, ListingPhoto, MapLocations,
    Room, RoomMorePic, SavedRooms, Service, SlidingImages,
)
from bookings.models import Reservation
from payment import billing
from payment.models import Bill, Order, Product, RoomPayment


def media(number, ext='jpg'):
    """A photo that is already in media_cdn."""
    return f'thumbnails/{number}/{number}.{ext}'


# Building exteriors
TOWER = media(207750617681511018)
BLOCK = media(739683859783840273)
BALCONIES = media(170984411051526899)
GREEN_HOUSE = media(241615761104206198)
ROW_HOUSE = media(210696998797108751)
BUNGALOW = media(254526560450249612, 'jpeg')

# Interiors
LOUNGE_WARM = media(12076260698335604)
LOUNGE_RUSTIC = media(157999672513315817)
LOUNGE_MODERN = media(185149379994661882)
LOUNGE_LIBRARY = media(643278768491734226)
LOUNGE_CREAM = media(714311942825057056)
BEDROOM_WHITE = media(725497661170303552)
LOUNGE_STAIRS = media(848177951350370293)
BEDROOM_WOOD = media(878132409566455673)
STUDY_DARK = media(896116168528474863)
STUDY_BLUE = media(916826038658396477)
LOUNGE_GREY = media(995570008814117766)

# Photos from frontend/static/images, copied into media on first run
STATIC_PHOTOS = [
    'pic-1.png', 'pic-2.png', 'pic-3.png', 'pic-4.png', '21.jpg',
    'img-1.jpg', 'img-2.jpg', 'img-3.jpg', 'img-4.jpg', 'img-5.jpg', 'img-6.jpg',
    's-1.png', 's-2.png', 's-3.png',
]
LOUNGE_CHARCOAL = 'demo/21.jpg'
BEDROOM_RED = 'demo/img-1.jpg'
LOUNGE_STONE = 'demo/img-2.jpg'
LOUNGE_YELLOW = 'demo/img-3.jpg'
BEDROOM_GREEN = 'demo/img-4.jpg'
LOUNGE_LEAF = 'demo/img-5.jpg'
LOUNGE_BLUE = 'demo/img-6.jpg'

# title, photo, summary, description
SERVICES = [
    ('Find a home to rent', 'demo/s-1.png',
     'Search approved rooms, apartments and villas by area, price and size.',
     'Browse listings from bedsitters to family villas. Search the map by neighbourhood, filter by rent '
     'and room type, and save the ones you like to compare later.\n\n'
     'An agent is assigned to every building, so you always know who to call.'),
    ('Pay rent and deposits', 'demo/s-2.png',
     'Pay for your new home from your phone with M-Pesa.',
     'Pay the booking amount with M-Pesa from the room page and get a confirmation as soon as it goes through.\n\n'
     'Rooms you have paid for are kept together on your Paid Rooms page.'),
    ('Book a tour', 'demo/s-3.png',
     'Pick a day and time to see a room before you decide.',
     'Choose a date and time on any listing and leave your phone number and email. '
     'You will get a message confirming the tour details.\n\n'
     'See the room, the building and the neighbourhood in person before you commit.'),
]

# Units (as named in ROOMS) that appear on the featured page
FEATURED = {'A4', 'W12', 'Villa 3', 'C7', 'Cottage 2', 'B9', 'W5', 'Villa 7', 'G15'}

# name, phone, email, photo, (latitude, longitude)
AGENTS = [
    ('Brian Otieno', '0700000001', 'brian.otieno@example.com', 'demo/pic-1.png', (-1.2921, 36.7856)),
    ('Faith Wanjiru', '0700000002', 'faith.wanjiru@example.com', 'demo/pic-2.png', (-1.2676, 36.8108)),
    ('Kevin Mutua', '0700000003', 'kevin.mutua@example.com', 'demo/pic-3.png', (-1.2186, 36.8868)),
    ('Amina Hassan', '0700000004', 'amina.hassan@example.com', 'demo/pic-4.png', (-1.3197, 36.7073)),
]

BUILDINGS = [
    {
        'name': 'Kilimani Heights', 'area': 'Kilimani', 'at': (-1.2921, 36.7856), 'agent': 0,
        'floors': 12, 'rooms': 48, 'parking': '1200', 'security': True, 'tv': True,
        'owner': 'Heights Property Ltd', 'pic': TOWER, 'more': [LOUNGE_MODERN, BEDROOM_WOOD],
        'text': 'A modern tower off Argwings Kodhek Road, with lifts, a backup generator and borehole water. '
                'Shopping centres, cafes and matatu stages are a short walk away.',
    },
    {
        'name': 'Westlands Court', 'area': 'Westlands', 'at': (-1.2676, 36.8108), 'agent': 1,
        'floors': 9, 'rooms': 36, 'parking': '900', 'security': True, 'tv': True,
        'owner': 'Court Homes Ltd', 'pic': BLOCK, 'more': [LOUNGE_CREAM, BEDROOM_RED],
        'text': 'Serviced apartments close to offices and nightlife, with a gym, CCTV and covered parking.',
    },
    {
        'name': 'Lavington Green Villas', 'area': 'Lavington', 'at': (-1.2789, 36.7693), 'agent': 1,
        'floors': 2, 'rooms': 10, 'parking': '1500', 'security': True, 'tv': True,
        'owner': 'Green Villas Ltd', 'pic': GREEN_HOUSE, 'more': [LOUNGE_STAIRS, STUDY_DARK],
        'text': 'Gated family villas on a quiet, leafy street, each with its own garden and staff quarters.',
    },
    {
        'name': 'Roysambu Plaza', 'area': 'Roysambu', 'at': (-1.2186, 36.8868), 'agent': 2,
        'floors': 5, 'rooms': 60, 'parking': '400', 'security': True, 'tv': False,
        'owner': 'Plaza Rentals', 'pic': BALCONIES, 'more': [LOUNGE_YELLOW],
        'text': 'Affordable units near Thika Road, popular with students and young professionals.',
    },
    {
        'name': 'Juja Student Residences', 'area': 'Juja', 'at': (-1.1018, 37.0144), 'agent': 2,
        'floors': 1, 'rooms': 24, 'parking': '150', 'security': False, 'tv': False,
        'owner': 'Juja Rentals', 'pic': ROW_HOUSE, 'more': [BEDROOM_WHITE],
        'text': 'Simple, low-cost rooms close to the university, with shared water points and prepaid electricity.',
    },
    {
        'name': 'Karen Garden Cottages', 'area': 'Karen', 'at': (-1.3197, 36.7073), 'agent': 3,
        'floors': 1, 'rooms': 6, 'parking': '2000', 'security': True, 'tv': True,
        'owner': 'Garden Cottages Ltd', 'pic': BUNGALOW, 'more': [LOUNGE_LIBRARY, LOUNGE_STONE],
        'text': 'Stand-alone cottages on a shared half-acre garden, with mature trees and plenty of parking.',
    },
    {
        'name': 'Ruaka Skyline Apartments', 'area': 'Ruaka', 'at': (-1.2059, 36.7790), 'agent': 0,
        'floors': 8, 'rooms': 64, 'parking': '700', 'security': True, 'tv': True,
        'owner': 'Skyline Homes', 'pic': TOWER, 'more': [LOUNGE_BLUE],
        'text': 'New apartments just off Limuru Road, with a rooftop terrace and a children\'s play area.',
    },
    {
        'name': 'South B Gardens', 'area': 'South B', 'at': (-1.3106, 36.8350), 'agent': 3,
        'floors': 6, 'rooms': 40, 'parking': '600', 'security': True, 'tv': False,
        'owner': 'Gardens Estate Ltd', 'pic': BLOCK, 'more': [LOUNGE_GREY],
        'text': 'A gated estate with easy access to Mombasa Road and the city centre.',
    },
    {
        'name': 'Milimani Lakeview', 'area': 'Kisumu', 'at': (-0.1050, 34.7550), 'agent': 2,
        'floors': 5, 'rooms': 20, 'parking': '500', 'security': True, 'tv': True,
        'owner': 'Lakeview Homes', 'pic': BALCONIES, 'more': [LOUNGE_RUSTIC],
        'text': 'Breezy apartments in Milimani, a short drive from Lake Victoria and the town centre.',
    },
    {
        'name': 'Nyali Breeze Apartments', 'area': 'Mombasa', 'at': (-4.0350, 39.7000), 'agent': 3,
        'floors': 7, 'rooms': 28, 'parking': '650', 'security': True, 'tv': True,
        'owner': 'Breeze Coast Ltd', 'pic': BLOCK, 'more': [LOUNGE_CREAM],
        'text': 'Coastal apartments near the beach and the malls in Nyali, with a shared pool.',
    },
    {
        'name': 'Nakuru Garden Estate', 'area': 'Nakuru', 'at': (-0.2850, 36.0750), 'agent': 1,
        'floors': 2, 'rooms': 14, 'parking': '800', 'security': True, 'tv': False,
        'owner': 'Garden Estate Nakuru', 'pic': GREEN_HOUSE, 'more': [LOUNGE_STONE],
        'text': 'Quiet maisonettes with small gardens, close to schools and the national park.',
    },
]

# building, unit, type, rent, floor, bathtubs, balcony, size (sqft), photo, more photos, description
ROOMS = [
    (0, 'A4', '2 Bedroom', 75000, 4, 1, True, 1050, LOUNGE_MODERN, [BEDROOM_WOOD, LOUNGE_GREY],
     'Bright corner unit with an open-plan kitchen and a master en suite.'),
    (1, 'W12', '1 Bedroom', 65000, 3, 1, True, 700, LOUNGE_CREAM, [BEDROOM_RED],
     'Furnished one-bedroom with fast internet, ideal for a working professional.'),
    (2, 'Villa 3', '4 Bedroom', 220000, 1, 2, True, 3200, LOUNGE_STAIRS, [BEDROOM_GREEN, STUDY_DARK],
     'Double-height living room, study, private garden and parking for three cars.'),
    (6, 'C7', '2 Bedroom', 42000, 5, 0, True, 900, LOUNGE_LEAF, [BEDROOM_WHITE],
     'Airy two-bedroom with views over Ruaka and a large balcony.'),
    (5, 'Cottage 2', '3 Bedroom', 150000, 1, 1, False, 1900, LOUNGE_STONE, [BEDROOM_RED, LOUNGE_LIBRARY],
     'Cosy cottage with a stone fireplace, wooden floors and a private patio.'),
    (3, 'R21', 'BedSitter', 14000, 2, 0, False, 300, LOUNGE_YELLOW, [BALCONIES],
     'Compact bedsitter with a fitted kitchenette and its own bathroom.'),
    (0, 'B9', '3 Bedroom', 120000, 9, 2, True, 1600, LOUNGE_CHARCOAL, [BEDROOM_GREEN, LOUNGE_BLUE],
     'High-floor family apartment with city views and a separate laundry room.'),
    (0, 'A2', '1 Bedroom', 50000, 2, 0, True, 650, LOUNGE_GREY, [BEDROOM_WHITE],
     'Neat one-bedroom with built-in wardrobes and good natural light.'),
    (1, 'W5', '2 Bedroom', 95000, 2, 1, True, 1100, LOUNGE_BLUE, [BEDROOM_RED],
     'Serviced two-bedroom, with cleaning twice a week included in the rent.'),
    (2, 'Villa 7', '3 Bedroom', 180000, 1, 2, True, 2600, STUDY_BLUE, [LOUNGE_STAIRS, BEDROOM_WOOD],
     'Recently renovated villa with a home office and a covered terrace.'),
    (3, 'R34', '1 Bedroom', 22000, 3, 0, True, 480, LOUNGE_RUSTIC, [BALCONIES],
     'Spacious one-bedroom with a balcony, five minutes from the stage.'),
    (3, 'R08', 'Single Room', 8500, 1, 0, False, 180, BALCONIES, [],
     'Budget single room with shared washrooms and water included.'),
    (4, 'J3', 'Single Room', 6000, 1, 0, False, 150, ROW_HOUSE, [],
     'Quiet single room within walking distance of campus.'),
    (4, 'J11', 'Double Room', 9500, 1, 0, False, 260, BEDROOM_WHITE, [ROW_HOUSE],
     'Double room suitable for two students sharing.'),
    (5, 'Cottage 5', '2 Bedroom', 110000, 1, 1, False, 1300, LOUNGE_LIBRARY, [BUNGALOW],
     'Furnished cottage with a reading corner overlooking the garden.'),
    (6, 'C2', '1 Bedroom', 30000, 1, 0, True, 600, BEDROOM_GREEN, [LOUNGE_LEAF],
     'Ground-level one-bedroom, handy for the play area and shops.'),
    (6, 'D4', 'BedSitter', 18000, 4, 0, False, 340, BEDROOM_WOOD, [],
     'Stylish studio with warm wooden finishes.'),
    (7, 'G15', '3 Bedroom', 68000, 3, 1, True, 1350, LOUNGE_WARM, [BEDROOM_RED],
     'Family apartment with a pantry and two allocated parking bays.'),
    (7, 'G02', '2 Bedroom', 48000, 1, 0, False, 950, STUDY_DARK, [BEDROOM_WHITE],
     'Ground-floor two-bedroom, pet friendly and close to the gate.'),
    (8, 'K1', '2 Bedroom', 35000, 2, 0, True, 850, LOUNGE_RUSTIC, [BEDROOM_WHITE],
     'Two-bedroom with a balcony that catches the evening lake breeze.'),
    (8, 'K6', 'BedSitter', 12000, 1, 0, False, 280, BEDROOM_WHITE, [BALCONIES],
     'Tidy bedsitter close to the matatu stage.'),
    (9, 'N3', '3 Bedroom', 90000, 3, 1, True, 1500, LOUNGE_CREAM, [BEDROOM_RED],
     'Airy family apartment, ten minutes on foot from the beach.'),
    (9, 'N8', '1 Bedroom', 38000, 5, 0, True, 620, LOUNGE_YELLOW, [BEDROOM_GREEN],
     'Sunny one-bedroom with pool access.'),
    (10, 'H2', '3 Bedroom', 45000, 1, 1, False, 1400, LOUNGE_STONE, [BEDROOM_WOOD],
     'Maisonette with its own garden and parking.'),
    (10, 'H9', '2 Bedroom', 28000, 1, 0, False, 900, LOUNGE_GREY, [BEDROOM_WHITE],
     'Two-bedroom near schools and shops.'),
]

# Already rented, so it only shows under "Paid Rooms". It has the highest rent because the
# "For rent" page counts only available rooms when it looks up the highest price.
PAID_ROOM = (1, 'Penthouse', '4 Bedroom', 260000, 9, 2, True, 3500, BEDROOM_RED, [LOUNGE_CREAM],
             'Top-floor penthouse with a wraparound terrace.')


# title, area, (latitude, longitude), agent, price, acres, plot (width, depth, unit), use, years left on the
# lease (None for freehold) and its full length, title, water, electricity, fenced, road, featured, description.
# A price with "year" is a lease.
LAND = [
    ('50 x 100 plot near JKUAT', 'Juja', (-1.0985, 37.0190), 2, 1850000, '0.125', (50, 100, 'ft'), 'residential', None, None,
     'ready', True, True, False, 'murram', True,
     'Level residential plot in a controlled estate, ten minutes on foot from the university. Beacons are in place.'),
    ('Quarter acre in Runda Mimosa', 'Runda', (-1.2170, 36.8220), 1, 38000000, '0.250', (90, 121, 'ft'), 'residential', 71, 99,
     'ready', True, True, True, 'tarmac', True,
     'Quiet corner plot in a gated estate, ready to build on. Single family homes only.'),
    ('Half acre with a view in Karen', 'Karen', (-1.3330, 36.7150), 3, 52000000, '0.500', (132, 165, 'ft'), 'residential', None, None,
     'ready', True, True, True, 'tarmac', False,
     'Gently sloping half acre with mature trees, on a cul-de-sac off Karen Road.'),
    ('5 acre farm with borehole', 'Nanyuki', (0.0060, 37.0740), 0, 9500000, '5.000', (110, 184, 'm'), 'agricultural', None, None,
     'ready', True, False, True, 'murram', True,
     'Red soil farm with Mt Kenya views and a working borehole. Good for horticulture or a weekend home.'),
    ('Highway commercial plot', 'Kitengela', (-1.4760, 36.9580), 0, 24000000, '0.500', (100, 218, 'ft'), 'commercial', 42, 50,
     'ready', True, True, False, 'tarmac', True,
     'Fronts the Namanga road, suited to a petrol station, showroom or shops.'),
    ('2 acre industrial plot', 'Athi River', (-1.4480, 36.9850), 2, 46000000, '2.000', (80, 101, 'm'), 'industrial', 64, 99,
     'ready', True, True, True, 'tarmac', False,
     'Inside an industrial park with three phase power, close to the railway and Mombasa Road.'),
    ('One acre close to the beach', 'Malindi', (-3.2380, 40.1180), 3, 14500000, '1.000', (64, 63, 'm'), 'mixed', 27, 50,
     'ready', False, True, False, 'murram', False,
     'Third row plot, five minutes from the sea. Could take a small hotel or a set of cottages.'),
    ('40 x 80 plot, title in process', 'Kamulu', (-1.2760, 37.0700), 2, 650000, '0.073', (40, 80, 'ft'), 'residential', None, None,
     'process', False, True, False, 'earth', False,
     'Starter plot in a new subdivision. The seller is processing individual titles.'),
    ('Eighth acre in a housing society', 'Ongata Rongai', (-1.4010, 36.7450), 1, 2300000, '0.125', (50, 100, 'ft'), 'residential', None, None,
     'share', True, True, True, 'murram', False,
     'Society land held on a share certificate, with a perimeter wall and a gate.'),
    ('30 acre ranch land', 'Laikipia', (0.2200, 36.7800), 0, 21000000, '30.000', (300, 405, 'm'), 'agricultural', None, None,
     'ready', False, False, False, 'earth', False,
     'Open grazing land along a seasonal river, good for cattle or a conservancy.'),
    ('Lakeside plot in Dunga', 'Kisumu', (-0.1420, 34.7400), 2, 7800000, '0.250', (100, 109, 'ft'), 'mixed', 83, 99,
     'allotment', False, True, False, 'murram', False,
     'Quarter acre a short walk from Dunga Beach, held on an allotment letter.'),
    ('10 acres to lease for farming', 'Naivasha', (-0.7600, 36.4100), 1, (350000, 'year'), '10.000', (150, 270, 'm'), 'agricultural', None, None,
     'ready', True, True, True, 'murram', False,
     'Irrigated flower and vegetable land near the lake. Leased by the year, at least three years.'),
    ('Yard for storage or parking', 'Embakasi', (-1.3230, 36.9120), 0, (180000, 'month'), '0.750', (50, 61, 'm'), 'industrial', None, None,
     '', True, True, True, 'tarmac', False,
     'Walled yard with a guard house, close to the airport cargo area.'),
]

# title, area, place, agent, price, kind, bedrooms, bathrooms, parking, floor space, stage, years left on the lease, photo, more photos, featured, text
HOMES = [
    ('3 bedroom apartment in Kileleshwa', 'Kileleshwa', (-1.2800, 36.7860), 1, 14500000, 'apartment', 3, 3, 2, 1650, 'ready', 88, LOUNGE_MODERN, [BEDROOM_WHITE, TOWER], True,
     'Corner apartment on the seventh floor, with a maid\'s room, backup power and a heated pool in the compound.'),
    ('4 bedroom townhouse in Syokimau', 'Syokimau', (-1.3680, 36.9290), 2, 17800000, 'townhouse', 4, 4, 2, 2300, 'ready', None, GREEN_HOUSE, [LOUNGE_STAIRS, BEDROOM_WOOD], True,
     'In a gated court of 24 homes, five minutes from the railway station.'),
    ('2 bedroom off plan apartment', 'Ruaka', (-1.2080, 36.7750), 0, 6900000, 'apartment', 2, 2, 1, 980, 'off_plan', 97, BALCONIES, [LOUNGE_LEAF], False,
     'Pay a deposit now and the rest in instalments until the keys are ready.'),
    ('5 bedroom villa in Karen', 'Karen', (-1.3260, 36.7010), 3, 95000000, 'villa', 5, 6, 4, 5200, 'ready', None, LOUNGE_LIBRARY, [LOUNGE_STONE, STUDY_DARK], False,
     'Family villa on half an acre, with staff quarters, solar power and a borehole.'),
    ('3 bedroom bungalow in Nakuru', 'Nakuru', (-0.2960, 36.0900), 1, 8200000, 'bungalow', 3, 2, 2, 1400, 'ready', None, BUNGALOW, [LOUNGE_WARM], False,
     'Stand-alone bungalow on an eighth of an acre, with room to extend.'),
    ('Beach maisonette in Nyali', 'Mombasa', (-4.0420, 39.7110), 3, 27000000, 'maisonette', 4, 4, 2, 2600, 'ready', 58, LOUNGE_CREAM, [BEDROOM_RED, BLOCK], False,
     'Maisonette with a roof terrace and shared beach access.'),
]

# title, area, place, agent, price, kind, floor space, parking, photo, more photos, featured, text
SPACES = [
    ('Open plan office in Upper Hill', 'Upper Hill', (-1.2990, 36.8160), 0, (285000, 'month'), 'office', 3200, 6, STUDY_BLUE, [TOWER], True,
     'Fitted office floor with a server room, two meeting rooms and fibre.'),
    ('Ground floor shop in Westlands', 'Westlands', (-1.2650, 36.8030), 1, (120000, 'month'), 'shop', 850, 2, LOUNGE_YELLOW, [BLOCK], False,
     'Street facing shop with a glass front and a small store at the back.'),
    ('Godown on Mombasa Road', 'Embakasi', (-1.3350, 36.8950), 2, (450000, 'month'), 'warehouse', 12000, 10, ROW_HOUSE, [], False,
     'Eight metre eaves, two loading bays and three phase power.'),
    ('Cafe space by the lake', 'Kisumu', (-0.0960, 34.7480), 2, (95000, 'month'), 'restaurant', 1600, 8, LOUNGE_RUSTIC, [], False,
     'Former cafe with a kitchen, extractor and an outdoor terrace.'),
    ('Four storey commercial block', 'Nakuru', (-0.2870, 36.0660), 1, 68000000, 'building', 14500, 20, BLOCK, [BALCONIES], False,
     'Fully let block in the town centre, with shops on the ground floor and offices above.'),
]

# What the demo login pays for, besides the penthouse. None of it shows as available.
# Rooms are rows like ROOMS, with the months of rent as (first, last) months ago.
CUSTOMER_ROOMS = [
    ((9, 'N11', '2 Bedroom', 55000, 2, 1, True, 880, LOUNGE_BLUE, [BEDROOM_GREEN],
      'Holiday flat with pool access, rented all year.'), (6, 0)),
    ((4, 'J7', 'Single Room', 6500, 1, 0, False, 160, BEDROOM_WOOD, [ROW_HOUSE],
      'Student room near the campus gate.'), (3, 0)),
]

# Reference number and the listing itself, as in LAND, HOMES and SPACES
CUSTOMER_LAND = [
    ('21', ('50 x 100 plot in Joska', 'Joska', (-1.2980, 37.1010), 2, 900000, '0.125', (50, 100, 'ft'), 'residential', None, None,
            'process', True, True, False, 'murram', False, 'Plot in a gated scheme, bought in monthly instalments.')),
    ('22', ('Quarter acre near Nanyuki', 'Nanyuki', (0.0210, 37.0900), 0, 1600000, '0.250', (100, 109, 'ft'), 'residential', None, None,
            'ready', True, True, True, 'murram', False, 'Quarter acre with a view of Mt Kenya. Fully paid, title deed ready.')),
    ('23', ('3 acres leased for farming', 'Naivasha', (-0.7420, 36.4300), 1, (120000, 'year'), '3.000', (90, 135, 'm'), 'agricultural', None, None,
            'ready', True, False, True, 'murram', False, 'Vegetable land leased by the year, with water from a shared borehole.')),
]
CUSTOMER_HOMES = [
    ('21', ('2 bedroom apartment in Ngong Road', 'Ngong Road', (-1.2995, 36.7620), 0, 7500000, 'apartment', 2, 2, 1, 1020, 'off_plan', 96,
            BALCONIES, [LOUNGE_LEAF], False, 'Off plan apartment, paid for in stages while it is being built.')),
]
CUSTOMER_SPACES = [
    ('21', ('Corner shop in Ruaka', 'Ruaka', (-1.2070, 36.7810), 0, (45000, 'month'), 'shop', 420, 1, LOUNGE_YELLOW, [BLOCK], False,
            'Ground floor shop facing the main stage.')),
]
# Listings of the developer, the owner and the agent who waits for approval. Their place in the list is 4, 5 and 6,
# after the four AGENTS. HIRED says who manages it, when that is not the owner.
PEOPLE_LAND = [
    ('31', ('Eighth acre in Ongata Rongai', 'Ongata Rongai', (-1.3960, 36.7440), 5, 2400000, '0.125', (50, 100, 'ft'), 'residential', None, None,
            'ready', True, True, False, 'murram', False, 'Level plot near Maasai Lodge Road, sold by the owner.')),
    ('32', ('Quarter acre near Kisumu airport', 'Kisumu', (-0.0790, 34.7250), 6, 3200000, '0.250', (100, 109, 'ft'), 'residential', None, None,
            'ready', True, True, True, 'murram', False, 'Fenced plot five minutes from the airport.')),
]
PEOPLE_HOMES = [
    ('31', ('2 bedroom apartment in Ruiru', 'Ruiru', (-1.1490, 36.9560), 4, 5200000, 'apartment', 2, 2, 1, 900, 'off_plan', 98,
            BALCONIES, [LOUNGE_CREAM], True, 'Phase two of Zawadi Gardens, with a clubhouse and a kindergarten inside the estate.')),
    ('32', ('3 bedroom townhouse in Kitengela', 'Kitengela', (-1.4750, 36.9600), 4, 9800000, 'townhouse', 3, 3, 2, 1700, 'ready', None,
            GREEN_HOUSE, [LOUNGE_STAIRS, BEDROOM_WHITE], False, 'The last finished house in a gated court of twelve.')),
]
PEOPLE_SPACES = [
    ('31', ('Small office in Kilimani', 'Kilimani', (-1.2905, 36.7900), 5, (55000, 'month'), 'office', 620, 1, STUDY_DARK, [], False,
            'Two rooms and a reception on the second floor, let directly by the owner.')),
]
HIRED = {'DEMO-SALE-32': 1}


# Reference, then payments as (kind, months ago, amount, method). A kind in capitals failed and was paid again.
CUSTOMER_PAYMENTS = {
    'DEMO-LAND-21': [('deposit', 7, 270000, 'bank')] + [('instalment', n, 70000, 'mpesa') for n in range(6, -1, -1)],
    'DEMO-LAND-22': [('booking', 10, 100000, 'mpesa'), ('purchase', 9, 1500000, 'bank')],
    'DEMO-LAND-23': [('rent', 14, 120000, 'bank'), ('rent', 2, 120000, 'bank')],
    'DEMO-SALE-21': [('booking', 12, 200000, 'bank'), ('deposit', 11, 1300000, 'bank')]
                    + [('instalment', n, 750000, 'bank') for n in (8, 5, 2)],
    'DEMO-SPACE-21': [('deposit', 5, 90000, 'bank'), ('rent', 5, 45000, 'mpesa'), ('rent', 4, 45000, 'mpesa'),
                      ('rent', 3, 45000, 'mpesa'), ('RENT', 2, 45000, 'mpesa'), ('rent', 2, 45000, 'mpesa'),
                      ('rent', 1, 45000, 'mpesa'), ('rent', 0, 45000, 'mpesa')],
}


DEMO_DEAL = 'Part of the demo data'


AREA_COUNTIES = {
    'Nairobi': ['Kilimani', 'Westlands', 'Lavington', 'Roysambu', 'Karen', 'South B', 'Runda', 'Embakasi', 'Kileleshwa', 'Upper Hill', 'Ngong Road'],
    'Kiambu': ['Juja', 'Ruaka', 'Ruiru'], 'Kajiado': ['Kitengela', 'Ongata Rongai'],
    'Machakos': ['Athi River', 'Kamulu', 'Syokimau', 'Joska'], 'Nakuru': ['Nakuru', 'Naivasha'],
    'Laikipia': ['Nanyuki', 'Laikipia'], 'Kilifi': ['Malindi'], 'Kisumu': ['Kisumu'], 'Mombasa': ['Mombasa'],
}


class Command(BaseCommand):
    help = 'Adds fictional agents, services, buildings and rooms for trying out the site.'

    def handle(self, *args, **options):
        self.copy_photos()
        with transaction.atomic():
            first_run = not Agent.objects.filter(email=AGENTS[0][2]).exists()
            rooms = self.create_listings()
            if first_run:
                paid_room = rooms.pop()
                self.create_extras()
                self.create_demo_user(rooms, paid_room)
            create_profiles()
            listings = self.create_property_listings()
            self.create_payments()
            self.create_people()
            self.create_bills()
            create_trust()
            create_counts()
            self.set_counties()
        self.stdout.write(f'Demo data: {len(rooms)} available rooms added, {listings} listings for sale, land and commercial.')

    def copy_photos(self):
        target = os.path.join(settings.MEDIA_ROOT, 'demo')
        os.makedirs(target, exist_ok=True)
        for name in STATIC_PHOTOS:
            shutil.copyfile(settings.FRONTEND_DIR / 'static' / 'images' / name, os.path.join(target, name))

    def create_listings(self):
        agents = []
        for n, (name, phone, email, photo, (lat, lng)) in enumerate(AGENTS, 1):
            agents.append(Agent.objects.filter(email=email).first() or Agent.objects.create(
                agent_name=name, mobile_number=phone, email=email, agent_profile_picture=photo,
                approved=True, address=Point(lng, lat, srid=4326), account_number=f'DEMO-AGENT-{n}'))

        today = datetime.date.today()
        deadline = (today.replace(day=1) + datetime.timedelta(days=32)).replace(day=5)
        new_buildings = {}
        for n, b in enumerate(BUILDINGS, 1):
            if Building.objects.filter(account_number=f'DEMO-{n:03d}').exists():
                continue
            lat, lng = b['at']
            location = MapLocations.objects.filter(area_name=b['area']).first() or MapLocations.objects.create(
                area_name=b['area'], main_lat=str(lat), main_lng=str(lng))
            building = Building.objects.create(
                agent=agents[b['agent']], building_name=b['name'], no_of_floors=b['floors'],
                no_of_Room=b['rooms'], l_name=location, geom=Point(lng, lat, srid=4326),
                parking_space=b['parking'], security=b['security'], tv_connection=b['tv'],
                account_number=f'DEMO-{n:03d}', owner=b['owner'], description=b['text'],
                payment_instructions='Demo listing: do not send money.', payment_deadline=deadline,
                penalties='5% of the rent after the 5th', building_main_pic=b['pic'], approved=True)
            for photo in b['more']:
                BuildingMorePic.objects.create(building_id=building, image=photo)
            new_buildings[n - 1] = building

        # The rented room comes last
        return [
            self.create_room(new_buildings[row[0]], row, paid=row is PAID_ROOM)
            for row in ROOMS + [PAID_ROOM] if row[0] in new_buildings
        ]

    def create_property_listings(self):
        agents = [Agent.objects.get(email=person[2]) for person in AGENTS + PROFILES]
        today = datetime.date.today()
        added = 0

        def add(number, area, place, agent, price, years_left, more, **fields):
            nonlocal added
            reference = f'DEMO-{number}'
            if Listing.objects.filter(reference=reference).exists():
                return
            amount, period = price if isinstance(price, tuple) else (price, None)
            lat, lng = place
            location = MapLocations.objects.filter(area_name=area).first() or MapLocations.objects.create(
                area_name=area, main_lat=str(lat), main_lng=str(lng))
            listing = Listing(
                reference=reference, l_name=location, geom=Point(lng, lat, srid=4326), price=amount,
                agent=agents[HIRED.get(reference, agent)], owned_by=agents[agent] if agent in (4, 5) else None,
                offer=Listing.RENT if period else Listing.SALE, rent_period=period or 'month', approved=agents[agent].approved,
                taken=reference in CUSTOMER_PAYMENTS, **fields)
            if years_left:
                listing.tenure = Listing.LEASEHOLD
                listing.lease_years = listing.lease_years or 99
                listing.lease_end = today + datetime.timedelta(days=365.25 * years_left + 120)
            listing.full_clean()
            listing.save()
            for photo in more:
                ListingPhoto.objects.create(listing=listing, image=photo)
            added += 1

        numbered = lambda rows: [(f'{n:02d}', row) for n, row in enumerate(rows, 1)]
        for number, row in numbered(LAND) + CUSTOMER_LAND + PEOPLE_LAND:
            n = int(number)
            (title, area, place, agent, price, acres, (width, depth, unit), zoning, years_left, lease_years,
             status, water, electricity, fenced, road, featured, text) = row
            picture = f'demo/plot-{n}.svg'
            draw_plot(os.path.join(settings.MEDIA_ROOT, picture), title, zoning, width, depth, unit)
            add(f'LAND-{number}', area, place, agent, price, years_left, [], category=Listing.LAND, title=title,
                description=text, picture=picture, acres=acres, plot_size=f'{width} x {depth} {unit}', zoning=zoning,
                water=water, electricity=electricity, fenced=fenced, road=road, title_status=status, featured=featured,
                lease_years=lease_years, tenure='' if years_left else Listing.FREEHOLD, negotiable=n % 3 == 0 and n <= len(LAND),
                title_number=f'DEMO/{area.upper().replace(" ", "")}/{1200 + n * 37}' if status == 'ready' else '')

        for number, row in numbered(HOMES) + CUSTOMER_HOMES + PEOPLE_HOMES:
            n = int(number)
            (title, area, place, agent, price, kind, bedrooms, bathrooms, parking, size, stage, years_left,
             photo, more, featured, text) = row
            add(f'SALE-{number}', area, place, agent, price, years_left, more, category=Listing.HOME, title=title,
                description=text, picture=photo, kind=kind, bedrooms=bedrooms, bathrooms=bathrooms, parking=parking,
                floor_space=size, completion=stage, featured=featured, title_status='ready', negotiable=n % 2 == 0 and n <= len(HOMES),
                tenure='' if years_left else Listing.FREEHOLD,
                completion_date=today + datetime.timedelta(days=540) if stage == 'off_plan' else None)

        for number, row in numbered(SPACES) + CUSTOMER_SPACES + PEOPLE_SPACES:
            title, area, place, agent, price, kind, size, parking, photo, more, featured, text = row
            add(f'SPACE-{number}', area, place, agent, price, None, more, category=Listing.COMMERCIAL, title=title,
                description=text, picture=photo, kind=kind, floor_space=size, parking=parking, featured=featured)
        return added

    def create_extras(self):
        for position, (title, photo, summary, text) in enumerate(SERVICES, 1):
            Service.objects.create(
                title=title, image=photo, summary=summary, description=text, position=position)

        SlidingImages.objects.create(images=LOUNGE_MODERN)

    def create_room(self, building, row, paid=False):
        _, name, kind, rent, floor, bathtubs, balcony, size, photo, more, text = row
        room = Room.objects.create(
            building=building, room_name=name, room_type=kind, rent=rent, deposit=rent,
            floor=floor, bathtab_np=bathtubs, balcony=balcony, room_size=str(size), description=text,
            room_picture=photo, approved=True, paid=paid, featured=name in FEATURED)
        # The detail page slideshow only shows these, so start with the main photo.
        for image in [photo] + more:
            RoomMorePic.objects.create(room_id=room, image=image)
        return room

    def create_payments(self):
        """The properties and statement of the demo login. A property that already has payments is left alone."""
        user = User.objects.filter(email=os.environ.get('DEMO_USER_EMAIL', '')).first()
        if user is None:
            return
        this_month = timezone.localtime().replace(day=1, hour=10, minute=15, second=0, microsecond=0)

        def months_ago(count):
            month = this_month
            for _ in range(count):
                month = (month - datetime.timedelta(days=1)).replace(day=1)
            return month

        def pay(code, lines, **item):
            """lines are like those of CUSTOMER_PAYMENTS."""
            if user.room_payments.filter(**item).exists():
                return
            for number, (kind, ago, amount, method) in enumerate(lines, 1):
                failed, kind, when = kind.isupper(), kind.lower(), months_ago(ago)
                RoomPayment.objects.create(
                    user=user, kind=kind, rent_month=when.date() if kind in ('rent', 'instalment') else None,
                    amount=amount, method=method, status=RoomPayment.FAILED if failed else RoomPayment.PAID,
                    receipt='' if failed else f'DEMO-{code}-{number:03d}',
                    paid_on=when - datetime.timedelta(minutes=12) if failed else when, **item)

        def rent_lines(room, first, last):
            return ([('deposit', first, room.deposit, 'bank')]
                    + [('rent', ago, room.rent, 'mpesa') for ago in range(first, last - 1, -1)])

        # A flat they moved out of, then the rented penthouse
        for unit, building, (first, last) in (('C2', 'DEMO-007', (8, 5)), (PAID_ROOM[1], 'DEMO-002', (4, 0))):
            room = Room.objects.filter(room_name=unit, building__account_number=building).first()
            if room is None:
                continue
            lines = rent_lines(room, first, last)
            if unit == PAID_ROOM[1]:
                lines.insert(-1, ('RENT', 1, room.rent, 'mpesa'))
            pay(unit[:2].upper(), lines, room=room)

        for row, (first, last) in CUSTOMER_ROOMS:
            building = Building.objects.filter(account_number=f'DEMO-{row[0] + 1:03d}').first()
            if building is None or Room.objects.filter(building=building, room_name=row[1]).exists():
                continue
            room = self.create_room(building, row, paid=True)
            self.create_booking(user, room)
            pay(row[1], rent_lines(room, first, last), room=room)

        for reference, lines in CUSTOMER_PAYMENTS.items():
            listing = Listing.objects.filter(reference=reference).first()
            if listing:
                pay(reference[5:].replace('-', ''), lines, listing=listing)

    def set_counties(self):
        """So the county pages are full at once. Other places get theirs from the map within minutes."""
        for county, areas in AREA_COUNTIES.items():
            MapLocations.objects.filter(area_name__in=areas, county=None).update(
                county=County.objects.filter(name=county).first(), county_checked=True)

    def create_people(self):
        user = User.objects.filter(email=os.environ.get('DEMO_USER_EMAIL', '')).first()
        password = os.environ.get('DEMO_USER_PASSWORD')
        if user and password and create_people(user, password):
            self.stdout.write('Demo logins added for agents, an owner, a developer and a second customer.')

    def create_bills(self):
        """Running rentals and instalments of the demo login, so there is something to pay. Also gives agents a plan."""
        user = User.objects.filter(email=os.environ.get('DEMO_USER_EMAIL', '')).first()
        if user is None or user.reservations.filter(message=DEMO_DEAL).exists():
            return
        today = timezone.localdate()
        room = Room.objects.filter(room_name=PAID_ROOM[1], building__account_number='DEMO-002', paid=True).first()
        plot = Listing.objects.filter(reference='DEMO-LAND-21').first()
        deals = [(room, billing.add_months(today.replace(day=1), 1), 1), (plot, today - datetime.timedelta(days=4), 3)]
        for item, starts_on, parts in deals:
            if item is None:
                continue
            target = {'room': item} if isinstance(item, Room) else {'listing': item}
            deal = user.reservations.filter(**target).first() or Reservation(
                user=user, status=Reservation.ACCEPTED, phone='0700000001', message=DEMO_DEAL, answered_at=timezone.now(), **target)
            if deal.status != Reservation.ACCEPTED or deal.starts_on:
                continue
            deal.starts_on, deal.price, deal.instalments = starts_on, item.asking_price, parts
            deal.save()
            if item is room:
                Bill.objects.create(reservation=deal, kind='rent', amount=item.rent, due_on=starts_on)
                continue
            left = int(item.price - sum(row.amount for row in user.room_payments.filter(listing=item, status=RoomPayment.PAID)))
            for n in range(parts if left > 0 else 0):
                Bill.objects.create(
                    reservation=deal, kind='instalment', due_on=billing.add_months(starts_on, n),
                    amount=left // parts if n else left - left // parts * (parts - 1))
        plan = Product.objects.filter(kind=Product.PLAN, price__gt=0).order_by('-price').first()
        for profile in Agent.objects.filter(email__iendswith='@example.com', user__role=User.AGENT, orders=None) if plan else ():
            Order.objects.create(
                profile=profile, product=plan, amount=plan.price, receipt='DEMO', paid_at=timezone.now(),
                ends_at=timezone.now() + datetime.timedelta(days=365))

    def create_booking(self, user, room):
        BookingRequest.objects.create(
            user=user, room=room, name='Demo User', email=user.email, contact_phone='0700000000', paid=True)
        Booking.objects.create(
            building=room.building, property_manager=room.building.agent, user=user, room=room, booking_status=True)

    def create_demo_user(self, rooms, paid_room):
        email = os.environ.get('DEMO_USER_EMAIL')
        password = os.environ.get('DEMO_USER_PASSWORD')
        if not email or not password:
            self.stdout.write('DEMO_USER_EMAIL or DEMO_USER_PASSWORD is empty, so no demo login was created.')
            return
        user = User.objects.filter(email=email).first() or User.objects.create_superuser(email, password)
        for room in (rooms[0], rooms[3], rooms[4]):
            SavedRooms.objects.create(user=user, room=room, liked=True)
        self.create_booking(user, paid_room)
