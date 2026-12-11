
import json
import threading
import requests
# from django.contrib.gis.geos import Polygon
from fuzzywuzzy import fuzz

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from account.models import  Agent,User
from django.views.decorators.csrf import csrf_exempt
from django.db.models import Count,Q

from django.forms.models import model_to_dict
from django.http import JsonResponse
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from rest_framework.response import Response
from rest_framework.views import APIView
from homepage.common.CallGlovo import CallGlovo
from homepage.common.CallLeafet import GetLeafletDate, find_area
from homepage.common.SendEmailThread import SendEmailThread

from homepage.common.sendsms import sendSms
from homepage.sendEmailT import SendEmailKanzi

from bookings.actions import NotPossible, book_tour, name_of
from bookings.forms import TourForm
from payment.models import RoomPayment
from payment.statement import customer_properties

from .models import Building, BuildingMorePic, Coordinated, County, Listing, MapLocations, Room, RoomMorePic, SavedRooms, Service, SlidingImages
from .property_search import CATEGORIES, LISTING_CATEGORIES, category_of, everything, form_for, inside, matching, only_saved, slider
from .serializers import BuildingSerializer, CoordinatedSerializer, ListingSerializer, RoomSerializer

from django.core.mail import EmailMultiAlternatives
from django.template.loader import get_template
from django.template import Context
from shapely.geometry import Point, Polygon 


# Create your views here.
def home_extras():
    """The search form of the home page, and its row of land, homes for sale and commercial space."""
    listings = Listing.objects.filter(approved = True,taken = False,featured = True).select_related('l_name').order_by('id')
    # One of each kind first, so the row is not all land
    ranked = sorted(listings,key=lambda listing:sum(other.category == listing.category and other.id < listing.id for other in listings))
    return {
        'categories':[form_for(slug) for slug in CATEGORIES],
        'listings':[{'room':listing} for listing in ranked[:6]]
    }


def index(request):

    if request.user.is_authenticated:
            all_room =  Room.objects.filter(approved = True,paid = False).order_by('-featured','id')
            user_obj =  User.objects.get(id = request.user.id)
            all_sliding =  SlidingImages.objects.first()
            all_room_pic =  RoomMorePic.objects.all()
            all_room_pic_count =  RoomMorePic.objects.count()
            saved_rentals =  SavedRooms.objects.filter(user =  user_obj,liked=True)
            print(saved_rentals)
            empty_list = []
            if saved_rentals:
               
                for j in  all_room:
                    try:
                        sv = SavedRooms.objects.get(user =  user_obj,liked=True,room__id = j.id)
                       
                        dicti = {}
                        dicti['room'] = j
                        dicti['saved'] = True
                        empty_list.append(dicti)
                    except SavedRooms.DoesNotExist:
                        dicti = {}
                        dicti['room'] = j
                        dicti['saved'] = False
                        empty_list.append(dicti)



                    


                
                            
                       

            else:
                for i in  all_room:
                        dicti = {}
                        dicti['room'] = i
                        dicti['saved'] = False
                        empty_list.append(dicti)

            print(empty_list)


                    
            
            # get current ip
            
            context = {
                'rooms' :  empty_list[:6],
                'sliding' :  all_sliding,
                'all_room_pic_count' : all_room_pic_count,
                'all_room_pic' : all_room_pic,
                'saved_rentals':saved_rentals,
                'services' : Service.objects.filter(active=True),
                **home_extras()
                
            }
            return render(request,'index.html',context)


    all_room =  Room.objects.filter(approved = True,paid = False).order_by('-featured','id')
    all_sliding =  SlidingImages.objects.first()
    all_room_pic =  RoomMorePic.objects.all()
    all_room_pic_count =  RoomMorePic.objects.count()
    # get current ip
    empty_list= []
    for i in  all_room:
                dicti = {}
                dicti['room'] = i
                dicti['saved'] = False
                empty_list.append(dicti)

    print(empty_list)


    
    context = {
        'rooms' :  empty_list[:6],
        'sliding' :  all_sliding,
        'all_room_pic_count' : all_room_pic_count,
        'all_room_pic' : all_room_pic,
        'saved_rentals':None,
        'services' : Service.objects.filter(active=True),
        **home_extras()
        
    }
    return render(request,'index.html',context)


def for_cards(*groups):
    """Shape rooms and listings for index_files/featured.html."""
    return [{'room':item} for group in groups for item in group]


def available_rooms():
    return Room.objects.filter(approved = True,paid = False).select_related('building__l_name')


def services_page(request):
    return render(request,'services.html',{'services':Service.objects.filter(active=True)})


def featured_page(request):
    rooms = available_rooms().filter(featured = True).order_by('-created_at','-id')
    listings = Listing.objects.filter(approved = True,taken = False,featured = True).select_related('l_name')
    return render(request,'featured.html',{'rooms':for_cards(rooms,listings)})


def agents_page(request):
    # Private owners only show on their own properties
    agents = Agent.objects.filter(approved = True).exclude(user__role = User.OWNER).select_related('user').annotate(
        building_count = Count('building',filter=Q(building__approved=True),distinct=True),
        room_count = Count('building__room',filter=Q(building__room__approved=True,building__room__paid=False),distinct=True),
        listing_count = Count('listings',filter=Q(listings__approved=True,listings__taken=False),distinct=True),
    ).order_by('agent_name')
    return render(request,'agents.html',{'agents':agents})


def agent_detail_page(request,agent_id):
    agent = get_object_or_404(Agent,agent_id = agent_id,approved = True)
    rooms = available_rooms().filter(building__agent = agent).order_by('id')
    listings = agent.listings.filter(approved = True,taken = False).select_related('l_name').order_by('id')
    context = {
        'agent':agent,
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
    formatted = ''
    area = None
    data = request.POST or request.GET
    category = category_of(data)
    title = CATEGORIES[category]['title']
    location = data.get("location_search","").strip()

    try:
        if location:
            area = find_area(location)
            name = location.split(",")[0]
            formatted = f"{title} in {name}" if area else f"We could not find {name} in Kenya"
        if area is None:
            location = ''
            area = find_area("Kenya")
    except requests.RequestException as error:
        print("map lookup failed",error)
        if location:
            formatted = "Map search is not available right now, please try again"
        location = ''

    area = area or KENYA
    boundingbox = area['boundingbox']
    context= {
        'boundingbox':boundingbox,
        'main_lat': area['lat'],
        'main_lng': area['lng'],
        'coordinates' : area['coordinates'],
        'criteria_mk' : location,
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


class GetBUildingAPIVIEW(APIView):
    def get(self, request):
        buidlings = Building.objects.all()
        print(buidlings)
        # the many param informs the serializer that it will be serializing more than a single article.
        serializer = BuildingSerializer(buidlings,many = True)
        return Response(serializer.data)


    def post(self,request):
        id =  request.data['id']
        print("the id",id)
        buidlings = Building.objects.get(id = int(id))
        print("building d",buidlings)
        # the many param informs the serializer that it will be serializing more than a single article.
        serializer = BuildingSerializer(buidlings)
        return Response(serializer.data)



class GetRoomAl(APIView):
    def get(self,request):
        criteria = request.query_params
        print(criteria)
        all_roomms = Room.objects.filter(approved = True,paid = False)
        room_serializer =  RoomSerializer(all_roomms,many = True)
        return Response(room_serializer.data)


    def post(self,request):
        data = request.data
        category = category_of(data)
        box = [data['xminm'],data['xmaxm'],data['yminm'],data['ymaxm']]
        return cards_response(category,inside(matching(category,data),data['criteria_location'],box))


def cards_response(category,items):
    serializer = RoomSerializer if category == 'rent' else ListingSerializer
    return Response(serializer(items,many = True).data)


class GetRoom(APIView):
    def get(self, request):
        rooms = Room.objects.filter(approved = True,paid = False)
        # the many param informs the serializer that it will be serializing more than a single article.
        serializer = RoomSerializer(rooms, many=True)
        return Response(serializer.data)



class FilterRoom(APIView):
    """The cards of a list page for the picked filters. With saved, only those the signed in user saved."""
    def post(self, request):
        category = category_of(request.data)
        items = matching(category,request.data)
        if request.data.get('saved'):
            items = only_saved(category,items,request.user) if request.user.is_authenticated else items.none()
        return cards_response(category,items)


def map_detailed_page(request,id):
    buildingv = get_object_or_404(Building,id=id)
    check_visible(request,buildingv.approved,buildingv.agent,buildingv.owned_by)
    all_rooms =  Room.objects.filter(building = buildingv,approved = True,paid = False )
    more_building_pic =  BuildingMorePic.objects.filter(building_id = buildingv)
    
    context = {
        'building':buildingv,
        'rooms' :all_rooms,
        'building_more_pic' :  more_building_pic
    }
    return render(request,'map_detailed.html',context)


def room_detailed_page(request,id):
    
    all_rooms =  get_object_or_404(Room,id = id )
    check_visible(request,all_rooms.approved,all_rooms.building.agent,all_rooms.building.owned_by)
    other_images =  RoomMorePic.objects.filter(room_id =  all_rooms)
    all_rooms_b =  Room.objects.filter(approved = True,paid = False)
    
    print(model_to_dict(all_rooms))
    
    context = {
        'rooms_data' :all_rooms,
        'other_images':other_images,
        'all_rooms':all_rooms_b

      
    }
    return render(request,'room_detailed.html',context)


def request_booking(request,room_id,agent_id,user_id):
    return render(request,'booking_request.html')




def listing_listview(request,category='rent'):
    if category not in CATEGORIES:
        raise Http404
    items = matching(category,request.GET,price=False)
    context = {
        'items':items,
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
    similar = everything(slug).filter(offer = listing.offer).exclude(id = listing.id)
    context = {
        'listing':listing,
        'category':{'url':category_url(slug),**CATEGORIES[slug]},
        'similar':similar[:3],
        'mine':request.user.is_authenticated and listing.payments.filter(user = request.user,status = RoomPayment.PAID).exists()
    }
    return render(request,'listing_detail.html',context)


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
            return JsonResponse({"error":next(iter(form.errors.values()))[0]},status = 400)
        data = form.cleaned_data
        try:
            tour = book_tour(item,data['starts_at'],data['phone'],data['email'],user)
        except NotPossible as problem:
            return JsonResponse({"error":str(problem)},status = 400)
        message = f"Hello, we sent your request to see {name_of(item)} on {tour.when}. {item.manager.agent_name} will confirm it. Call {item.manager.mobile_number} with any question."
        # In the background, so a slow or broken SMS provider cannot hold up the booking
        threading.Thread(target=sendSms(data['phone'],message).send_sms).start()
        SendEmailThread(email=data['email'],message=message,subject="Tour request").start()
        return JsonResponse({"success":"ok"})

    return render(request,'book_request.html',{'item':item})


def set_room_saved(user,room_id,liked):
    obj,created = SavedRooms.objects.get_or_create(room = Room.objects.get(id = room_id),user = user)
    obj.liked = liked
    obj.save()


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
def book_room_payment(request,id):

    specific_room =  Room.objects.get(id =  id)

    context = {
        'specific_room':specific_room
    }
    
    return render(request,'payment_page.html',context)


@login_required(login_url="account:sign_in")
def payment_waiting(request):
    return render(request,'payment_waiting.html')

@login_required(login_url="account:sign_in")
def paid_rooms(request):
    return render(request,'paid_rooms.html',{'entries':customer_properties(request.user)})



@login_required(login_url="account:sign_in")
def payment_Processing(request):
    return render(request,'payment_proccessing_c2b.html')

@login_required(login_url="account:sign_in")
def room_detailed_page_paid(request,id):
    
    all_rooms =  Room.objects.get(id = id )
    other_images =  RoomMorePic.objects.filter(room_id =  all_rooms)
    all_rooms_b =  Room.objects.filter(approved = True,paid = False)
    
    print(model_to_dict(all_rooms))
    
    context = {
       
        'rooms_data' :all_rooms,
        'other_images':other_images,
        'all_rooms':all_rooms_b

      
    }
    return render(request,'room_detailed_paid.html',context)

# reviews
# responsive out scroller  and no of images to scrooll,the image should reduce
# paginations on site ..


class SendHTML(APIView):
    def post(self,request):
        plaintext = str(request.data)
        htmly     = get_template('app.html')

        fname =  request.data['fname']
        lname =  request.data['lname']
        sname =  request.data['sname']
        dob =  request.data['dob']
        gender =  request.data['gender']
        knwo_abt_kanzi =  request.data['knwo_abt_kanzi']
        gade_intrested = request.data['gade_intrested']
        email_address =  request.data['email_address']
        contact_info = request.data['contact_info']
        person_inquiring =  request.data['person_inquiring']
        physical_address =  request.data['physical_address']
        mobile_number =  request.data['mobile_number']
        current_school =  request.data['current_school']

        d = {"fname":fname,
        "lname":lname,
        "sname":sname,
        "dob":dob,
        "gender":gender,
        "knwo_abt_kanzi":knwo_abt_kanzi,
        "gade_intrested":gade_intrested,
        "email_address":email_address,
        "contact_info":contact_info,
        "person_inquiring":person_inquiring,
        "physical_address":physical_address,
        "mobile_number":mobile_number,
        "current_school":current_school

        }

        print(d)

        SendEmailKanzi("Student Admission","thomasambetsa@gmail.com","admin@kanzischool.sc.ke",d,htmly,plaintext).start()

        return Response({"success":True})





class SendContactMail(APIView):
    def post(self,request):
        plaintext = str(request.data)
        htmly     = get_template('app_copy.html')

        name =  request.data['name']
        email =  request.data['email']
        message =  request.data['message']
        subject =  request.data['subject']
    
        d = {"fname":name,
        "email":email,
        "message":message,
     
        }

        print(d)

        SendEmailKanzi(f"Inquiry {subject}","thomasambetsa@gmail.com","admin@kanzischool.sc.ke",d,htmly,plaintext).start()
        return Response({"success":True})

class SendContactAdminMail(APIView):
    def post(self,request):
        plaintext = str(request.data)
        htmly     = get_template('app_copy.html')

        name =  request.data['name']
        email =  request.data['email']
        message =  request.data['message']
        subject =  request.data['subject']
    
        d = {"fname":name,
        "email":email,
        "message":message,
     
        }

        print(d)

        SendEmailKanzi(f"Inquiry {subject}","thomasambetsa@gmail.com","admin@ghecko.africa",d,htmly,plaintext).start()
        return Response({"success":True})

@login_required(login_url="account:sign_in")
def map_search_view_authenticated(request):
    
    if request.is_ajax and request.method == "POST":
        user_obj =  User.objects.get(id =  request.user.id)
        sv = SavedRooms.objects.filter(user =  user_obj,liked=True)
       
     
        location =  request.POST.get("location_search")
        building =  request.POST.get('building')
        if(building  == "building"):
            print("checking 1")
          
            
            all_rooms =  Room.objects.filter(approved = True,paid = False,building__building_name =location )
            context= {

                'saved_room':sv,
                'type': building,
                'criteria_mk' : location,
                'formatted' : f"Search for : {location}",
                'all_rooms'  : all_rooms
            }
            
            return render(request,'map.html',context)

        elif (building  == "location"):
            print("checking 2")
            all_rooms =  Room.objects.filter(approved = True,paid = False,building__building_name = location )
            context= {
                'saved_room':sv,
                'type': building,
                'criteria_mk' : location,
                'formatted' : f"Search for : {location}",
                'all_rooms'  : all_rooms
            }
            
            return render(request,'map.html',context)
    all_rooms =  Room.objects.filter(approved = True,paid = False)

    context= {
        'saved_room':sv,
        'rooms' :  all_rooms
    }
    
    return render(request,'fullmap.html',context)



class PostLocationCoordinates(APIView):
    def get(self,request):
        all_roomms = Coordinated.objects.all()
        print(all_roomms)
        room_serializer =  CoordinatedSerializer(all_roomms,many = True)
        return Response(room_serializer.data)


    def post(self,request):
        data =  request.data
        features_name = data['features'][0]['properties']['NAME']
        mail_lat = data['features'][0]['properties']['main_lat']
        main_lng = data['features'][0]['properties']['main_lng']

        coordinates = data['features'][0]['geometry']['coordinates']

        obj,created = MapLocations.objects.get_or_create(area_name = features_name )
        obj.main_lat = mail_lat
        obj.main_lng = main_lng
        obj.save()

        for i in coordinates:
            
            for k in i:
                print(k)
                Coordinated.objects.create(
                    map_frame = obj,
                    lat = k[1],
                    lng = k[0]

                )



        
     
        return Response({"success":"ok"})




class CallGlovoAPiview(APIView):
    def post(self,request):
        data =  request.data['name']
        app = CallGlovo(data)
        resp =  app.request_data()
        return Response(resp)



class FilterWithCurrentLocation(APIView):
    def get(self,request):
        criteria = request
        print(criteria)
        all_roomms = Room.objects.filter(approved = True,paid = False)
        room_serializer =  RoomSerializer(all_roomms,many = True)
        return Response(room_serializer.data)


    def post(self,request):
        room_type = request.data['room_type']
      


        if room_type == "RM":
                    criteria_location =  request.data['criteria_location']
                    print(criteria_location)
                    area = find_area(criteria_location)
                    if area is None:
                        return Response([])
                    boundingbox = area['boundingbox']
                    xminn =  float(boundingbox[0])
                    xmaxx =  float(boundingbox[1])
                    yminn =  float(boundingbox[2])
                    ymaxx =  float(boundingbox[3])
                  

                    bbbox = (float(xminn),float(yminn),float(ymaxx),float(xmaxx))

                    pp =  Polygon.from_bounds(xmin=float(xminn),ymin=float(yminn),xmax=float(xmaxx),ymax=float(ymaxx))
                    print("oo",pp)
                    print("xmin",xminn)
                    print("lloo",json.loads(json.dumps((criteria_location))))

                    building_filter  = Building.objects.all()
                    print("buiding filter",building_filter)
            

                    rms =  Room.objects.filter(approved = True,paid = False)
                    empty_list = []
                    for i in rms:
                        for j in building_filter:
                            point = Point(j.geom.y,j.geom.x)
                            print("point",point)
                            if(pp.contains(point)):
                                if(i.building.id) == j.id:

                                    point = Point(j.geom.x,j.geom.y)
                        # if i.building.l_name:
                        #     ratio = fuzz.partial_ratio(i.building.l_name.area_name.lower(),criteria_location.lower())
                        #     if (ratio >=70):
                                    print("jgeom",j.geom.x,j.geom.y)
                                    empty_list.append(i)

                    print(empty_list)
                    room_serializer =  RoomSerializer(empty_list,many = True)
                    return Response(room_serializer.data)


        
        else:
            latitude =  request.data['lat']
            longitude = request.data['lon']
            room_type = request.data.get('beds') or ''

            app = GetLeafletDate("nairobi").leafletReverse(lat=latitude,lon=longitude)
            print("app",app)
            boundingbox = app[0]['boundingbox']
            print("bounding box",boundingbox)

            xmin  = float(boundingbox.split(",")[0])
            xmax = float(boundingbox.split(",")[1])
            ymin   = float(boundingbox.split(",")[2])
            ymax = float(boundingbox.split(",")[3])

    
            pp =  Polygon.from_bounds(xmin=float(xmin),ymin=float(ymin),xmax=float(xmax),ymax=float(ymax))
            print("oo",pp)
            print("xmin",xmin)

            building_filter  = Building.objects.all()
            print("buiding filter",building_filter)

            rms =  matching('rent',{**request.data.dict(),'beds':room_type})
            empty_list = []
            for i in rms:
                for j in building_filter:
                    point = Point(j.geom.y,j.geom.x)
                    print("point",point)
                    if(pp.contains(point)):
                        if(i.building.id) == j.id:

                            point = Point(j.geom.x,j.geom.y)
            
                            print("jgeom",j.geom.x,j.geom.y)
                            empty_list.append(i)

            print(empty_list)
            room_serializer =  RoomSerializer(empty_list,many = True)
            return Response(room_serializer.data)




class GetCoordinatesAndBounds(APIView):
    def get(self,request):
        criteria = request
        print(criteria)
        all_roomms = Room.objects.filter(approved = True,paid = False)
        room_serializer =  RoomSerializer(all_roomms,many = True)
        return Response(room_serializer.data)


    def post(self,request):
        criteria_location =  request.data['criteria_location']
        print(criteria_location)
        area = find_area(criteria_location)
        if area is None:
            return Response({"error":"Place not found"},status=404)
        boundingbox = area['boundingbox']
        context = {
            'boundingbox':boundingbox,
            'main_lat': area['lat'],
            'main_lng': area['lng'],
            'coordinates' : area['coordinates'],
            'criteria_mk' : criteria_location,
            "xmin":float(boundingbox[0]),
            "xmax":float(boundingbox[1]),
            "ymin" : float(boundingbox[2]),
            "ymax" : float(boundingbox[3]),
        }
        
        return Response(context)








