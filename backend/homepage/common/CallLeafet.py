import re
from functools import lru_cache

import requests
import xml.etree.ElementTree as ET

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


class GetLeafletDate:
    def __init__(self,quer):
        self.quer =  quer

    def get_data(self):
        rep = self.quer.split(",")[0]
        print(rep)
  
        url = f"https://nominatim.openstreetmap.org/search?q={rep}&format=json&countrycodes=254"

        payload={}
        headers = {'User-Agent': NOMINATIM_USER_AGENT}

        response = requests.request("GET", url, headers=headers, data=payload)

        return response.json()
    def get_osm(self,osm):
        url = f"https://www.openstreetmap.org/api/0.6/way/{osm}/full"
        payload={}
        headers = {
            'authority': 'www.openstreetmap.org',
            'pragma': 'no-cache',
            'cache-control': 'no-cache',
            'sec-ch-ua': '" Not A;Brand";v="99", "Chromium";v="99", "Google Chrome";v="99"',
            'dnt': '1',
            'x-csrf-token': 'Sm2RTOrPWlLPModP2c7dZ4MdLmbumBPo1EMc3_ZCfiojHTYdrS8-3V9JNbofEqPwqIaUUsDCBwOeVDODExY78Q',
            'sec-ch-ua-mobile': '?0',
            'user-agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/99.0.4844.82 Safari/537.36',
            'accept': 'application/xml, text/xml, */*; q=0.01',
            'x-requested-with': 'XMLHttpRequest',
            'sec-ch-ua-platform': '"Linux"',
            'sec-fetch-site': 'same-origin',
            'sec-fetch-mode': 'cors',
            'sec-fetch-dest': 'empty',
            'referer': 'https://www.openstreetmap.org/way/98663668',
            'accept-language': 'en-US,en;q=0.9',
            'cookie': '_pk_id.1.cf09=c949fda44be20261.1648915018.; _osm_directions_engine=fossgis_osrm_bike; _osm_session=a96c6ce5e61124d2e39a13adcb2839db; _pk_ref.1.cf09=%5B%22%22%2C%22%22%2C1648921386%2C%22https%3A%2F%2Fmedium.com%2F%22%5D; _pk_ses.1.cf09=1; _osm_welcome=hide; _osm_location=37.0895|-1.0469|13|M'
            }

        response = requests.request("GET", url, headers=headers, data=payload)
        data  = []

        try:
            myroot = ET.fromstring(response.text)
            print(myroot[0].attrib)
            
        
            for x in myroot:
                if(str(x.tag) == "node"):
                    data.append(x.attrib)
        except:
            pass


        return data


    def getLeafletPolygon(self):
        rep = self.quer.replace(" ","%20")
        url = f"https://nominatim.openstreetmap.org/search.php?q={rep}&polygon_geojson=1&format=jsonv2"
        payload={}
        headers = {
        'authority': 'nominatim.openstreetmap.org',
        'pragma': 'no-cache',
        'cache-control': 'no-cache',
        'sec-ch-ua': '" Not A;Brand";v="99", "Chromium";v="99", "Google Chrome";v="99"',
        'dnt': '1',
        'sec-ch-ua-mobile': '?0',
        'user-agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/99.0.4844.82 Safari/537.36',
        'sec-ch-ua-platform': '"Linux"',
        'accept': '*/*',
        'sec-fetch-site': 'same-origin',
        'sec-fetch-mode': 'cors',
        'sec-fetch-dest': 'empty',
        'referer': 'https://nominatim.openstreetmap.org/ui/search.html?q=juja',
        'accept-language': 'en-US,en;q=0.9'
        }

        response = requests.request("GET", url, headers=headers, data=payload)

    

        return response.json()


    def leafletReverse(self,lat,lon):
        url = f"https://nominatim.openstreetmap.org/reverse?lat={lat}&lon={lon}"

        payload={}
        headers = {'User-Agent': NOMINATIM_USER_AGENT}

        response = requests.request("GET", url, headers=headers, data=payload)

        myroot = ET.fromstring(response.text)
        print(myroot[0].attrib)
        data  = []
        for x in myroot:
            data.append(x.attrib)
                
        return data









