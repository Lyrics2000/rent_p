from django.conf import settings

from .models import SavedRooms


def site(request):
    """How to reach us, and the full address of the page for search engines and shared links."""
    return {
        'site_url': settings.SITE_URL, 'page_url': f'{settings.SITE_URL}{request.path}',
        'contact': {'email': settings.CONTACT_EMAIL, 'phone': settings.CONTACT_PHONE, 'address': settings.CONTACT_ADDRESS}
    }


def saved_rooms(request):
    """Card keys of what the signed in user has saved, so every card can show the right heart."""
    user = getattr(request,'user',None)
    if user is None or not user.is_authenticated:
        return {'saved_keys':[]}
    saved = SavedRooms.objects.filter(user = user,liked = True).values_list('room_id','listing_id')
    return {'saved_keys':[f'room-{room}' if room else f'listing-{listing}' for room,listing in saved]}
