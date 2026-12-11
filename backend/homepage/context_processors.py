from django.conf import settings

from .models import SavedRooms


def contact(request):
    return {'contact': {'email': settings.CONTACT_EMAIL, 'phone': settings.CONTACT_PHONE, 'address': settings.CONTACT_ADDRESS}}


def saved_rooms(request):
    """Card keys of what the signed in user has saved, so every card can show the right heart."""
    user = getattr(request,'user',None)
    if user is None or not user.is_authenticated:
        return {'saved_keys':[]}
    saved = SavedRooms.objects.filter(user = user,liked = True).values_list('room_id','listing_id')
    return {'saved_keys':[f'room-{room}' if room else f'listing-{listing}' for room,listing in saved]}
