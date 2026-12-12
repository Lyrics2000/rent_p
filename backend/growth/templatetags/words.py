"""Translating texts that come from Python: labels, choices, messages, and what a card says."""
import re

from django import template
from django.utils.translation import get_language, gettext

register = template.Library()
NUMBER = re.compile(r'\d[\d,./]*\d|\d')

# Texts that JavaScript writes. static/js/room_card.js looks them up with the same rules as "tr"
IN_SCRIPTS = [
    'For rent', 'For sale', 'Home for sale', 'Land for sale', 'Land to lease', 'For lease', 'Verified agent', 'Book tour', 'Book visit',
    'View details', 'Save', 'Remove from saved', '/month', '/year', '# found', 'Nothing matches. Try a wider price range or fewer filters.',
    'The list could not be loaded. Please try again.', 'Nothing here yet', 'Near me', 'Try another place, or pick a county below.', 'Browse by county', 'Link copied', 'Copy this link',
    'The message was not sent. Please try again.', 'This browser does not support geolocation',
    'Single Room', 'Double Room', 'BedSitter', '# Bedroom', '# bath', '# baths', '# bedroom', '# bedrooms', '# bathroom', '# bathrooms',
    '# sqft', '# parking', '# acre', '# acres', 'Balcony', 'TV', 'Security', 'Freehold', 'Leasehold', '# years left', '# year left',
    'Title deed ready', 'Title in process', 'Share certificate', 'Allotment letter', 'Residential', 'Commercial', 'Agricultural',
    'Industrial', 'Mixed use', 'Tarmac road', 'Murram road', 'Earth road', 'Water', 'Electricity', 'Fenced', 'Ready to move in',
    'Off plan', 'Apartment', 'Bungalow', 'Maisonette', 'Townhouse', 'Villa', 'Office', 'Shop', 'Warehouse or godown',
    'Restaurant or cafe', 'Whole building',
    *(f'{kind} {offer}' for offer in ('to let', 'for sale') for kind in (
        'Office', 'Shop', 'Warehouse or godown', 'Restaurant or cafe', 'Whole building'))]


def look_up(text):
    """As it is, then with "#" for each number, then part by part between commas."""
    if not text:
        return text
    found = gettext(text)
    if found != text:
        return found
    numbers = NUMBER.findall(text)
    if numbers:
        found = gettext(NUMBER.sub('#', text))
        if found != NUMBER.sub('#', text):
            for number in numbers:
                found = found.replace('#', number, 1)
            return found
    parts = text.split(', ')
    return ', '.join(look_up(part) for part in parts) if len(parts) > 1 else text


@register.filter(is_safe=True)
def tr(value):
    return value if value is None or get_language() == 'en' else look_up(str(value))


@register.filter
def in_language(field):
    """The field with its options and placeholder in the picked language."""
    if get_language() != 'en':
        widget = field.field.widget
        if 'placeholder' in widget.attrs:
            widget.attrs['placeholder'] = look_up(widget.attrs['placeholder'])
        if field.name != 'country' and getattr(widget, 'choices', None):
            widget.choices = [(value, look_up(str(label))) for value, label in widget.choices]
    return field


@register.simple_tag
def script_words():
    if get_language() == 'en':
        return {}
    return {text: gettext(text) for text in IN_SCRIPTS}
