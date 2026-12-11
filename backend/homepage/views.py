import json
import logging
import threading
from urllib.parse import urlencode

import requests
from django.conf import settings


from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from account.limits import client_ip, too_many
from account.models import Agent,User
from django.db.models import Avg,Count,Q

from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.safestring import mark_safe
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView
from homepage.common.CallLeafet import find_area
from homepage.common.SendEmailThread import SendEmailThread

from homepage.common.sendsms import sendSms
from homepage.sendEmailT import SendEmailKanzi

from bookings.actions import NotPossible, book_tour, name_of
from bookings.forms import TourForm
from growth.alerts import clean, describe
from growth.templatetags.words import look_up
from bookings.models import Reservation
from insights.counting import count, subject_of
from insights.models import DayCount
from payment.models import RoomPayment
from payment.statement import customer_properties
from trust.actions import stars, trust_of

from .forms import ContactForm
from .models import Building, County, Listing, Room, SavedRooms, Service, SlidingImages
from .property_search import CATEGORIES, LISTING_CATEGORIES, category_of, everything, form_for, inside, near, matching, only_saved, place_name, places_for, search_area, slider
from .sentence import read_search
from .serializers import ListingSerializer, RoomSerializer

from django.template.loader import get_template


logger = logging.getLogger(__name__)


def home_extras():
    """The search form of the home page, and its row of land, homes for sale and commercial space."""
    listings = Listing.objects.filter(approved = True,taken = False,featured = True).select_related('l_name','agent').order_by('id')
    # One of each kind first, so the row is not all land
    ranked = sorted(listings,key=lambda listing:sum(other.category == listing.category and other.id < listing.id for other in listings))
    return {
        'categories':[form_for(slug) for slug in CATEGORIES],
        'listings':[{'room':listing} for listing in ranked[:6]]
    }


def index(request):
    return render(request,'index.html',{
        'rooms':for_cards(available_rooms().order_by('-featured','id')[:6]),
        'sliding':SlidingImages.objects.first(),
        'services':Service.objects.filter(active=True),
        **home_extras()
    })


def for_cards(*groups):
    """Shape rooms and listings for index_files/featured.html."""
    return [{'room':item} for group in groups for item in group]


def available_rooms():
    return Room.objects.filter(approved = True,paid = False).select_related('building__l_name','building__agent')


def contact_page(request):
    user = request.user
    known = {'name':user.name,'email':user.email,'phone':user.phone} if user.is_authenticated else None
    form = ContactForm(request.POST or None,initial = known)
    if request.method == "POST" and form.is_valid():
        if too_many('contact',client_ip(request),5):
            form.add_error(None,'You have sent several messages already. Please try again in an hour.')
        else:
            note = form.save()
            if settings.CONTACT_EMAIL:
                SendEmailThread(email=settings.CONTACT_EMAIL,subject="Message from the contact page",message=f"{note.name}, {note.email} {note.phone}\n\n{note.message}").start()
            messages.success(request,'Thank you. We have your message and will answer by email.')
            return redirect('homepage:contact')
    return render(request,'contact.html',{'form':form})


def services_page(request):
    return render(request,'services.html',{'services':Service.objects.filter(active=True)})


def featured_page(request):
    rooms = available_rooms().filter(featured = True).order_by('-created_at','-id')
    listings = Listing.objects.filter(approved = True,taken = False,featured = True).select_related('l_name','agent')
    return render(request,'featured.html',{'rooms':for_cards(rooms,listings)})


def agents_page(request):
    # Private owners only show on their own properties
    agents = Agent.objects.filter(approved = True).exclude(user__role = User.OWNER).select_related('user').annotate(
        building_count = Count('building',filter=Q(building__approved=True),distinct=True),
        room_count = Count('building__room',filter=Q(building__room__approved=True,building__room__paid=False),distinct=True),
        listing_count = Count('listings',filter=Q(listings__approved=True,listings__taken=False),distinct=True),
        rating = Avg('reviews__agent_stars',filter=Q(reviews__hidden=False)),
        review_count = Count('reviews',filter=Q(reviews__hidden=False),distinct=True),
    ).order_by('agent_name')
    return render(request,'agents.html',{'agents':agents})


def agent_detail_page(request,agent_id):
    agent = get_object_or_404(Agent,agent_id = agent_id,approved = True)
    rooms = available_rooms().filter(building__agent = agent).order_by('id')
    listings = agent.listings.filter(approved = True,taken = False).select_related('l_name','agent').order_by('id')
    count(request,DayCount.VIEW,agent)
    context = {
        'agent':agent,
        'subject':subject_of(agent),
        'reviews':agent.reviews.filter(hidden = False).select_related('user','room__building','listing')[:20],
        'rating':stars(agent.reviews.filter(hidden = False),'agent_stars'),
        'buildings':Building.objects.filter(agent = agent,approved = True).select_related('l_name').order_by('building_name'),
        'rooms':for_cards(rooms,listings)
    }
    return render(request,'agent_detail.html',context)


# Shown when a search finds nothing or the map service is down.
KENYA = {
    'lat':0.1769,
    'lng':37.9083,
    'boundingbox':['-4.8995','4.6200','33.9097','41.9068'],
    'coordinates':[]
}


def map_search_view(request):
    data,left = read_search(request.GET)
    if left is not None:
        # The address then holds the filters, so it can be shared and changed like any other search
        values = {name:value for name,value in data.items() if value and name not in ('asked','unused')}
        return redirect(f"{reverse('homepage:map_search')}?{urlencode({**values,'asked':request.GET['location_search'][:200],'unused':', '.join(left)[:200]})}")

    formatted = ''
    area = None
    category = category_of(data)
    title = look_up(CATEGORIES[category]['title'])
    location = data.get("location_search","").strip()
    near = bool(data.get('near'))

    try:
        if location:
            area = search_area(location,near)
            name = location.split(",")[0]
            words = gettext("%(title)s near %(place_name)s") if near else gettext("%(title)s in %(place_name)s")
            formatted = (
                words % {'title':title,'place_name':name} if area
                else gettext("We could not find %(name)s in Kenya") % {'name':name})
        if area is None:
            location = ''
            area = find_area("Kenya")
    except requests.RequestException as error:
        logger.warning("Map lookup failed: %s",error)
        if location:
            formatted = gettext("Map search is not available right now, please try again")
        location = ''

    area = area or KENYA
    boundingbox = area['boundingbox']
    context= {
        'boundingbox':boundingbox,
        'main_lat': area['lat'],
        'main_lng': area['lng'],
        'coordinates' : area['coordinates'],
        'criteria_mk' : location,
        'near' : near and bool(location),
        'place_text' : f'near {location}' if near and location else location,
        'asked' : data.get('asked',''),
        'unused' : data.get('unused',''),
        'understood' : describe(category,clean(category,data)),
        "xmin":float(boundingbox[0]),
        "xmax":float(boundingbox[1]),
        "ymin" : float(boundingbox[2]),
        "ymax" : float(boundingbox[3]),
        'formatted' : formatted or title,
        'category' : form_for(category,data),
        'categories' : [{'slug':slug,**CATEGORIES[slug]} for slug in CATEGORIES],
        'counties' : list(County.objects.values_list('name',flat=True))
    }
    return render(request,'map_edited.html',context)


class GetRoomAl(APIView):
    """The properties of one category in the searched place, for the map."""
    def post(self,request):
        data = request.data
        category = category_of(data)
        try:
            box = [float(data[edge]) for edge in ('xminm','xmaxm','yminm','ymaxm')]
        except (KeyError,ValueError):
            return Response({"error":"The edges of the map are missing"},status = 400)
        return cards_response(category,inside(matching(category,data),data.get('criteria_location',''),box,bool(data.get('near'))))


def cards_response(category,items):
    serializer = RoomSerializer if category == 'rent' else ListingSerializer
    return Response(serializer(items,many = True).data)


class FilterRoom(APIView):
    """The cards of a list page for the picked filters. With saved, only those the signed in user saved."""
    def post(self, request):
        category = category_of(request.data)
        items = matching(category,request.data)
        if request.data.get('saved'):
            items = only_saved(category,items,request.user) if request.user.is_authenticated else items.none()
        return cards_response(category,items)


def map_detailed_page(request,id):
    building = get_object_or_404(Building.objects.select_related('agent__user','owned_by','l_name'),id=id)
    check_visible(request,building.approved,building.agent,building.owned_by)
    return render(request,'map_detailed.html',{
        'building':building,
        'rooms':Room.objects.filter(building = building,approved = True,paid = False).select_related('building__l_name','building__agent'),
        'photos':building.buildingmorepic_set.order_by('id'),
        'trust':trust_of(request,building)
    })


def room_detailed_page(request,id):
    room = get_object_or_404(Room.objects.select_related('building__agent__user','building__owned_by','building__l_name'),id = id)
    check_visible(request,room.approved,room.building.agent,room.building.owned_by)
    return detail_page(request,room,'rent',available_rooms().filter(building = room.building),room.paid)


def search_data(item,card,taken):
    """Tells search engines the price and the photo, as schema.org describes it."""
    data = {
        '@context':'https://schema.org','@type':'RealEstateListing',
        'name':f"{card['title']} {card['subtitle']}".strip(),'description':item.description or '',
        'url':settings.SITE_URL + item.get_absolute_url(),'image':settings.SITE_URL + card['photo'],
        'datePosted':item.created_at.date().isoformat(),
        'offers':{
            '@type':'Offer','price':card['amount'],'priceCurrency':'KES',
            'availability':f"https://schema.org/{'SoldOut' if taken else 'InStock'}"}
    }
    # The same escapes as json_script, so a description can not end the script
    text = json.dumps(data).replace('<','\\u003C').replace('>','\\u003E').replace('&','\\u0026')
    return mark_safe(f'<script type="application/ld+json">{text}</script>')


def detail_page(request,item,slug,similar,taken,how_to_pay=False):
    """One page for rooms, land, homes for sale and commercial space."""
    card = item.card
    count(request,DayCount.VIEW,item)
    return render(request,'property_detail.html',{
        'item':item,
        'subject':subject_of(item),
        'agent':item.manager,
        'photos':item.more_photos,
        'taken':taken,
        'category':{'url':category_url(slug),**CATEGORIES[slug]},
        'similar':similar.exclude(id = item.id)[:3],
        'mine':request.user.is_authenticated and item.payments.filter(user = request.user,status = RoomPayment.PAID).exists(),
        'how_to_pay':how_to_pay,
        'share':f"{card['title']} {card['subtitle']}".strip() + f", {card['price']}{card['period']}\n{settings.SITE_URL}{item.get_absolute_url()}",
        'search_data':search_data(item,card,taken),
        'trust':trust_of(request,item)
    })


def listing_listview(request,category='rent'):
    if category not in CATEGORIES:
        raise Http404
    items = matching(category,request.GET)
    place = request.GET.get('place','')
    context = {
        'items':items,
        'place':place,
        'place_name':place_name(place),
        'places':places_for(category,place),
        'category':form_for(category,request.GET),
        'categories':[
            {'slug':slug,'url':category_url(slug),**CATEGORIES[slug]} for slug in CATEGORIES
        ],
        'slider':slider(category,everything(category),request.GET)
    }
    return render(request,'listing_listview.html',context)


def category_url(slug):
    return reverse('homepage:listing_listview') if slug == 'rent' else reverse('homepage:listings',kwargs={'category':slug})


def check_visible(request,approved,*profiles):
    """Before staff approve a property only they and the people behind it can open its page."""
    user = request.user
    if approved or user.is_staff or (user.is_authenticated and any(profile and profile.user_id == user.id for profile in profiles)):
        return
    raise Http404


def listing_detail(request,id):
    listing = get_object_or_404(Listing.objects.select_related('agent__user','l_name'),id = id)
    check_visible(request,listing.approved,listing.agent,listing.owned_by)
    slug = next(slug for slug,category in LISTING_CATEGORIES.items() if category == listing.category)
    return detail_page(request,listing,slug,everything(slug).filter(offer = listing.offer),listing.taken)


def book_request(request,id):
    return book_visit(request,get_object_or_404(Room,id = id,approved = True))


def listing_visit(request,id):
    return book_visit(request,get_object_or_404(Listing,id = id,approved = True))


def book_visit(request,item):
    """Shows the tour form for a room or listing, and saves the tour when it is sent."""
    user = request.user if request.user.is_authenticated else None
    if request.method == "POST":
        form = TourForm(request.POST)
        if not form.is_valid():
            return JsonResponse({"error":look_up(next(iter(form.errors.values()))[0])},status = 400)
        data = form.cleaned_data
        # Each request sends an SMS and an email
        if too_many('tour',client_ip(request),20) or too_many('tour',data['phone'],10):
            return JsonResponse({"error":look_up("That is a lot of requests. Please try again in an hour, or call the agent.")},status = 429)
        try:
            tour = book_tour(item,data['starts_at'],data['phone'],data['email'],user)
        except NotPossible as problem:
            return JsonResponse({"error":look_up(str(problem))},status = 400)
        message = f"Hello, we sent your request to see {name_of(item)} on {tour.when}. {item.manager.agent_name} will confirm it. Call {item.manager.mobile_number} with any question."
        # In the background, so a slow or broken SMS provider cannot hold up the booking
        threading.Thread(target=sendSms(data['phone'],message).send_sms).start()
        SendEmailThread(email=data['email'],message=message,subject="Tour request").start()
        return JsonResponse({"success":"ok"})

    return render(request,'book_request.html',{'item':item})


def set_room_saved(user,room_id,liked):
    SavedRooms.objects.update_or_create(room = get_object_or_404(Room,id = room_id),user = user,defaults = {'liked':liked})


def render_saved_rooms(request):
    category = category_of(request.GET)
    saved = {slug:only_saved(slug,everything(slug),request.user) for slug in CATEGORIES}
    items = saved[category]
    context = {
        'items':only_saved(category,matching(category,request.GET,price=False),request.user),
        'category':form_for(category,request.GET),
        'categories':[
            {'slug':slug,'url':f"{reverse('homepage:all_saved_rooms')}?category={slug}",'count':saved[slug].count(),**CATEGORIES[slug]}
            for slug in CATEGORIES
        ],
        'slider':slider(category,items,request.GET),
        'all_similar':everything(category).exclude(id__in = items.values('id'))[:6]
    }
    return render(request,'all_saved_rooms.html',context)


@login_required(login_url="account:sign_in")
def saved_room(request,id):
    set_room_saved(request.user,id,True)
    return render_saved_rooms(request)


@login_required(login_url="account:sign_in")
def all_saved_rooms(request):
    return render_saved_rooms(request)


@login_required(login_url="account:sign_in")
def unsaved_room(request,id):
    set_room_saved(request.user,id,False)
    return render_saved_rooms(request)


@login_required(login_url="account:sign_in")
def listing_save(request,id,liked=True):
    listing = get_object_or_404(Listing,id = id)
    SavedRooms.objects.update_or_create(listing = listing,user = request.user,defaults = {'liked':liked})
    slug = next(slug for slug,category in LISTING_CATEGORIES.items() if category == listing.category)
    return redirect(f"{reverse('homepage:all_saved_rooms')}?category={slug}")


@login_required(login_url="account:sign_in")
def paid_rooms(request):
    return render(request,'paid_rooms.html',{'entries':customer_properties(request.user)})



@login_required(login_url="account:sign_in")
def room_detailed_page_paid(request,id):
    """Has the account number to pay to, so only the customer, the manager and staff can open it."""
    room = get_object_or_404(Room.objects.select_related('building__agent','building__owned_by'),id = id)
    user = request.user
    people = [profile.user_id for profile in (room.building.agent,room.building.owned_by) if profile]
    customer = room.payments.filter(user = user,status = RoomPayment.PAID).exists() or room.reservations.filter(user = user,status = Reservation.ACCEPTED).exists()
    if not (customer or user.is_staff or user.id in people):
        return redirect(room.get_absolute_url())
    return detail_page(request,room,'rent',available_rooms().filter(building = room.building),room.paid,how_to_pay = True)


class FilterWithCurrentLocation(APIView):
    """Rooms around the visitor, the closest first."""
    def post(self,request):
        try:
            lat,lng = float(request.data['lat']),float(request.data['lon'])
        except (KeyError,TypeError,ValueError):
            return Response({"error":"Your location is missing"},status = 400)
        return cards_response('rent',near(matching('rent',request.data),lat,lng))


# ---------- Forms of the Kanzi school website, which sends its enquiries through this server ----------
class SchoolFormThrottle(AnonRateThrottle):
    rate = '10/hour'


class SchoolForm(APIView):
    throttle_classes = [SchoolFormThrottle]
    template = 'app_copy.html'
    receiver = 'admin@kanzischool.sc.ke'
    fields = ['name','email','message','subject']

    def post(self,request):
        missing = [name for name in self.fields if name not in request.data]
        if missing:
            return Response({"error":f"Missing: {', '.join(missing)}"},status = 400)
        data = {name:str(request.data[name])[:5000] for name in self.fields}
        SendEmailKanzi(self.subject(data),settings.DEFAULT_FROM_EMAIL,self.receiver,{**data,"fname":data.get('fname',data.get('name'))},get_template(self.template),str(data)).start()
        return Response({"success":True})

    def subject(self,data):
        return f"Inquiry {data['subject']}".replace('\n',' ').replace('\r',' ')[:150]


class SendHTML(SchoolForm):
    template = 'app.html'
    fields = ['fname','lname','sname','dob','gender','knwo_abt_kanzi','gade_intrested','email_address','contact_info','person_inquiring','physical_address','mobile_number','current_school']

    def subject(self,data):
        return "Student Admission"


class SendContactMail(SchoolForm):
    pass


class SendContactAdminMail(SchoolForm):
    receiver = 'admin@ghecko.africa'
