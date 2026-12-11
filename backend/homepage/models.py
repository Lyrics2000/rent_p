# from django.db import models
import datetime
import random
import os
from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.text import slugify
from django.shortcuts import reverse
from account.models import User,Agent
from django.contrib.gis.db import models


# Create your models here.

def get_filename_ext(filepath):
    base_name = os.path.basename(filepath)
    name,ext = os.path.splitext(base_name)
    return name, ext

def upload_image_path(instance,filename):
    new_filename = random.randint(1,999992345677653234)
    name, ext = get_filename_ext(filename)
    final_filename = '{new_filename}{ext}'.format(new_filename=new_filename,ext = ext)
    return "thumbnails/{new_filename}/{final_filename}".format(new_filename=new_filename,final_filename = final_filename )

class BaseModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class VisitAndBookingRules(models.Model):
    """What the agent, owner or developer asks for. Shared by rooms and listings."""
    tour_fee = models.DecimalField(max_digits=20,decimal_places=2,blank=True,null=True,help_text="Leave empty when visits are free")
    tour_advice = models.TextField(blank=True,help_text="Shown to people who book a visit, such as what to bring or where to meet")
    booking_deposit = models.DecimalField(max_digits=20,decimal_places=2,blank=True,null=True,help_text="What a customer pays to book it. Leave empty when accepting the terms is enough")
    booking_terms = models.TextField(blank=True,help_text="What a customer agrees to when booking it")
    deposit_instructions = models.TextField(blank=True,help_text="Where to send the booking deposit, such as a paybill and account number")

    featured_until = models.DateTimeField(blank=True,null=True,help_text="When a paid place among the featured properties ends. Empty means it stays until someone turns it off")

    class Meta:
        abstract = True


class County(models.Model):
    code = models.PositiveSmallIntegerField(unique=True,help_text="The official county number")
    name = models.CharField(max_length=100,unique=True)

    class Meta:
        ordering = ['name']
        verbose_name_plural = 'Counties'

    def __str__(self):
        return self.name

    @property
    def slug(self):
        return slugify(self.name)

    def get_absolute_url(self):
        return reverse('growth:county',args=[self.slug])


class MapLocations(models.Model):
    area_name = models.CharField(max_length=255)
    main_lat = models.CharField(max_length=255)
    main_lng = models.CharField(max_length=255)
    county = models.ForeignKey(County,on_delete=models.SET_NULL,blank=True,null=True,help_text="Found on the map by itself, change it when it is wrong")
    county_checked = models.BooleanField(default=False,editable=False)

    def __str__(self):
        return self.area_name


class Building(BaseModel):
    agent =  models.ForeignKey(Agent,on_delete=models.CASCADE,help_text="Who manages it now and answers customers")
    owned_by = models.ForeignKey(Agent,on_delete=models.SET_NULL,blank=True,null=True,related_name='owned_buildings',help_text="The owner or developer, when they have a profile. They can hand it to an agent")
    building_name = models.CharField(max_length=255,help_text="The building name")
    no_of_floors =  models.IntegerField(help_text="Number of floors of the building")
    no_of_Room =  models.IntegerField(help_text="Number of rooms in the whole building")
    l_name =  models.ForeignKey(MapLocations,on_delete=models.CASCADE,help_text="The location name of the building",blank=True,null=True)
   
    geom = models.PointField(srid=4326,blank=True,null=True)
    parking_space =  models.CharField(max_length=255,help_text="The parking size of the building example 10000 sqm")
    security =  models.BooleanField(default=False,help_text="if true means the building has security example: cctv,guars")
    tv_connection =  models.BooleanField(default=False,help_text="if true the building has tv connections cables")
    account_number =  models.CharField(max_length=255,help_text="The account number for rent payment for the building")
    payment_instructions = models.TextField(blank=True,null=True,help_text="Payment Instructions")
    owner =  models.CharField(max_length=255,help_text="The name of the owner of the building")
    description = models.TextField(blank=True,null=True,help_text="The description of the building")
    payment_deadline =  models.DateField(help_text="The payment deadline when rent is due")
    penalties =  models.CharField(max_length=255,help_text="penalties for late rent payment")
    building_main_pic =  models.ImageField(upload_to = upload_image_path,help_text="The building picture")
    # featured =  models.BooleanField(default=False)
    approved =  models.BooleanField(default=False,help_text="This helps us to know if the building can appear on site or not ")
    title_checked_at = models.DateTimeField(blank=True,null=True,editable=False,help_text="When staff approved the title deed")


    def __str__(self):
        return self.building_name

    def get_absolute_url(self):
        return reverse("homepage:map_detailed", kwargs={
            'id': self.id
        })

    @property
    def location_name(self):
        # Templates and the tour message use building.location_name; the column was
        # dropped in migration 0019 and the area now lives in l_name.
        return self.l_name.area_name if self.l_name else ''

    
ROOM_TYPES = (
    ('Single Room', 'Single Room'),
    ('Double Room', 'Double Room'),
    ('BedSitter', 'BedSitter'),
    ('1 Bedroom', '1 Bedroom'),
    ('2 Bedroom', '2 Bedroom'),
    ('3 Bedroom', '3 Bedroom'),
    ('4 Bedroom', '4 Bedroom'),
    )



class Room(VisitAndBookingRules,BaseModel):
    building =  models.ForeignKey(Building,on_delete=models.CASCADE,help_text="The building name")
    room_name =  models.CharField(max_length=255,help_text="The name of the room or house number example AB1")
    room_type =  models.CharField(choices=ROOM_TYPES, max_length=50,help_text="The type of the room example single room")
    rent =  models.DecimalField(max_digits=20,decimal_places=2,help_text="The total amount of rent per month")
    deposit = models.DecimalField(max_digits=20,decimal_places=2,help_text="The total first time deposite exclusive of the rent") 
    floor =  models.IntegerField(help_text="The floor number of the room ")
    bathtab_np =  models.IntegerField(help_text="The number of bathtab for the room if non input 0 ")
    balcony =  models.BooleanField(default=False,help_text="if true means the room has a balcony ")
    room_size =  models.CharField(max_length=255,help_text="The total area in room example 1000sqm ")
    description = models.TextField(blank=True,null=True,help_text="The description of the room")
    room_picture =  models.ImageField(upload_to = upload_image_path,help_text="The picture of the room ")
    # featured =  models.BooleanField(default=False)
    room_video = models.FileField(upload_to = upload_image_path,help_text="The video of room ",blank=True,null=True)
    featured =  models.BooleanField(default=False,help_text="if true the room appears on the featured page and first on the home page")
    approved =  models.BooleanField(default=False,help_text="if true means the room can appear on site ")
    paid = models.BooleanField(default=False)
    
    def __str__(self):
        return self.room_name


    @property
    def manager(self):
        """The profile that answers tours, bookings and chats."""
        return self.building.agent

    @property
    def asking_price(self):
        return self.rent

    @property
    def for_sale(self):
        return False

    @property
    def available(self):
        return self.approved and not self.paid

    def set_available(self,available):
        self.paid = not available
        self.save(update_fields=['paid','updated_at'])

    @property
    def pay_to(self):
        return self.deposit_instructions or self.building.payment_instructions or ''

    @property
    def point(self):
        return self.building.geom

    @property
    def card(self):
        """What a card shows. Listing.card has the same keys, so one template and one script draw both."""
        facts = [
            ('fa-bed', self.room_type),
            ('fa-bath', self.bathtab_np and f"{self.bathtab_np} bath{'' if self.bathtab_np == 1 else 's'}"),
            ('fa-expand', self.room_size and f"{self.room_size} sqft"),
            ('fa-door-open', self.balcony and 'Balcony'),
            ('fa-tv', self.building.tv_connection and 'TV'),
            ('fa-shield-alt', self.building.security and 'Security'),
        ]
        return {
            'key': f'room-{self.id}',
            'badge': 'For rent',
            'verified': bool(self.manager.verified_at),
            'price': f'KSh {self.rent:,.0f}',
            'amount': float(self.rent),
            'period': '/month',
            'title': self.building.building_name,
            'subtitle': self.room_name,
            'location': self.building.location_name,
            'facts': [{'icon':icon,'text':text} for icon,text in facts if text],
            'photo': self.room_picture.url if self.room_picture else '',
            'url': self.get_absolute_url(),
            'tour_label': 'Book tour',
            'tour_url': self.get_book_request(),
            'book_url': self.get_book_payment(),
            'save_url': self.get_saved_rentals(),
            'unsave_url': self.get_unsaved_rentals(),
            'point': [self.point.y,self.point.x] if self.point else None
        }

    @property
    def details(self):
        """Label and value pairs for the detail page. Empty ones are left out."""
        building = self.building
        rows = [
            ('House number', self.room_name),
            ('Type', self.room_type),
            ('Rent deposit', self.deposit and f'KSh {self.deposit:,.0f}'),
            ('Floor', self.floor),
            ('Bathrooms', self.bathtab_np),
            ('Size', self.room_size and f'{self.room_size} sqft'),
            ('Balcony', 'Yes' if self.balcony else 'No'),
            ('Security', 'Yes' if building.security else 'No'),
            ('TV cables', 'Yes' if building.tv_connection else 'No'),
            ('Parking', building.parking_space),
            ('Houses in the building', building.no_of_Room),
        ]
        return [(label,value) for label,value in rows if value not in ('',None,0)]

    @property
    def more_photos(self):
        """Without the main photo, which the first extra photo usually repeats."""
        return [photo for photo in self.roommorepic_set.order_by('id') if photo.image.name != self.room_picture.name]

    def get_absolute_url(self):
        return reverse("homepage:room_detailed", kwargs={
            'id': self.id
        })

    def get_absolute_room_paid_detailed_url(self):
        return reverse("homepage:room_detailed_page_paid", kwargs={
            'id': self.id
        })


    def get_book_request(self):
        return reverse("homepage:book_request", kwargs={
            'id': self.id
        })

    def get_book_payment(self):
        return reverse("bookings:book", kwargs={
            'kind': 'room', 'id': self.id
        })

    def get_saved_rentals(self):
        return reverse("homepage:saved_rentals", kwargs={
            'id': self.id
        })

    def get_unsaved_rentals(self):
        return reverse("homepage:unsaved_rentals", kwargs={
            'id': self.id
        })


    



class Listing(VisitAndBookingRules,BaseModel):
    """A home for sale, a piece of land, or a commercial space. Houses for rent are Rooms in a Building."""
    HOME, LAND, COMMERCIAL = 'home', 'land', 'commercial'
    CATEGORIES = ((HOME,'Home for sale'),(LAND,'Land'),(COMMERCIAL,'Commercial space'))
    SALE, RENT = 'sale', 'rent'
    OFFERS = ((SALE,'For sale'),(RENT,'To let or lease'))
    HOME_KINDS = (
        ('apartment','Apartment'),('bungalow','Bungalow'),('maisonette','Maisonette'),
        ('townhouse','Townhouse'),('villa','Villa'),
    )
    COMMERCIAL_KINDS = (
        ('office','Office'),('shop','Shop'),('warehouse','Warehouse or godown'),
        ('restaurant','Restaurant or cafe'),('building','Whole building'),
    )
    COMPLETION = (('ready','Ready to move in'),('off_plan','Off plan'))
    ZONING = (
        ('residential','Residential'),('commercial','Commercial'),('agricultural','Agricultural'),
        ('industrial','Industrial'),('mixed','Mixed use'),
    )
    FREEHOLD, LEASEHOLD = 'freehold', 'leasehold'
    TENURE = ((FREEHOLD,'Freehold'),(LEASEHOLD,'Leasehold'))
    TITLE_STATUS = (
        ('ready','Title deed ready'),('process','Title in process'),
        ('share','Share certificate'),('allotment','Allotment letter'),
    )
    ROADS = (('tarmac','Tarmac road'),('murram','Murram road'),('earth','Earth road'))

    category = models.CharField(max_length=20,choices=CATEGORIES)
    offer = models.CharField(max_length=10,choices=OFFERS,default=SALE)
    title = models.CharField(max_length=255,help_text="Example: Quarter acre plot near JKUAT")
    agent = models.ForeignKey(Agent,on_delete=models.CASCADE,related_name='listings',help_text="Who manages it now and answers customers")
    owned_by = models.ForeignKey(Agent,on_delete=models.SET_NULL,blank=True,null=True,related_name='owned_listings',help_text="The owner or developer, when they have a profile. They can hand it to an agent")
    l_name = models.ForeignKey(MapLocations,on_delete=models.SET_NULL,blank=True,null=True,verbose_name='area')
    geom = models.PointField(srid=4326,blank=True,null=True,verbose_name='place on the map',help_text="Listings without a place do not show on the map")
    price = models.DecimalField(max_digits=20,decimal_places=2,help_text="In KSh. The whole price for a sale, or the rent for each period")
    rent_period = models.CharField(max_length=10,choices=(('month','Month'),('year','Year')),default='month',help_text="Only used when the offer is to let or lease")
    negotiable = models.BooleanField(default=False)
    description = models.TextField(blank=True)
    picture = models.ImageField(upload_to = upload_image_path)
    reference = models.CharField(max_length=50,blank=True,help_text="Your own number for this listing")

    # Homes and commercial space
    kind = models.CharField(max_length=20,blank=True,choices=(('Home',HOME_KINDS),('Commercial',COMMERCIAL_KINDS)),help_text="Leave empty for land")
    bedrooms = models.PositiveSmallIntegerField(blank=True,null=True)
    bathrooms = models.PositiveSmallIntegerField(blank=True,null=True)
    parking = models.PositiveSmallIntegerField(blank=True,null=True,help_text="Number of parking bays")
    floor_space = models.PositiveIntegerField(blank=True,null=True,help_text="In square feet")
    completion = models.CharField(max_length=10,choices=COMPLETION,default='ready')
    completion_date = models.DateField(blank=True,null=True,help_text="For off plan homes")

    # Land
    acres = models.DecimalField(max_digits=10,decimal_places=3,blank=True,null=True,help_text="0.125 is an eighth of an acre")
    plot_size = models.CharField(max_length=50,blank=True,help_text="Example: 50 x 100 ft")
    zoning = models.CharField(max_length=20,blank=True,choices=ZONING,verbose_name='land use')
    water = models.BooleanField(default=False,help_text="Piped water or a borehole on site")
    electricity = models.BooleanField(default=False,help_text="Electricity on site")
    fenced = models.BooleanField(default=False)
    road = models.CharField(max_length=10,blank=True,choices=ROADS)

    # Ownership
    tenure = models.CharField(max_length=10,blank=True,choices=TENURE)
    lease_years = models.PositiveSmallIntegerField(blank=True,null=True,help_text="Full length of the lease, example 99")
    lease_end = models.DateField(blank=True,null=True,help_text="The day the lease runs out")
    title_status = models.CharField(max_length=10,blank=True,choices=TITLE_STATUS)
    title_number = models.CharField(max_length=100,blank=True,help_text="LR or parcel number, so buyers can do an official search. It is shown on the site")

    featured = models.BooleanField(default=False,help_text="if true it shows on the home and featured pages")
    approved = models.BooleanField(default=False,help_text="if true it can appear on the site")
    title_checked_at = models.DateTimeField(blank=True,null=True,editable=False,help_text="When staff approved the title deed")
    taken = models.BooleanField(default=False,verbose_name='sold or let',help_text="if true it no longer appears on the site")

    class Meta:
        ordering = ['-created_at','-id']

    def __str__(self):
        return self.title

    def clean(self):
        errors = {}
        if self.category == self.HOME:
            if self.offer != self.SALE:
                errors['offer'] = "Homes here are for sale. Add houses for rent as Rooms."
            if self.kind not in dict(self.HOME_KINDS):
                errors['kind'] = "Pick the type of home."
        if self.category == self.COMMERCIAL and self.kind not in dict(self.COMMERCIAL_KINDS):
            errors['kind'] = "Pick the type of commercial space."
        if self.category == self.LAND:
            if self.kind:
                errors['kind'] = "Leave this empty for land."
            if not self.acres:
                errors['acres'] = "Enter the size of the land."
            if not self.tenure:
                errors['tenure'] = "Say if the land is freehold or leasehold."
        if self.tenure == self.LEASEHOLD and not self.lease_end:
            errors['lease_end'] = "Enter the day the lease runs out."
        if self.tenure != self.LEASEHOLD and (self.lease_end or self.lease_years):
            errors['tenure'] = "Pick leasehold, or empty the lease fields."
        if errors:
            raise ValidationError(errors)

    @property
    def manager(self):
        return self.agent

    @property
    def asking_price(self):
        return self.price

    @property
    def for_sale(self):
        return self.offer == self.SALE

    @property
    def available(self):
        return self.approved and not self.taken

    def set_available(self,available):
        self.taken = not available
        self.save(update_fields=['taken','updated_at'])

    @property
    def pay_to(self):
        return self.deposit_instructions

    @property
    def point(self):
        return self.geom

    @property
    def location_name(self):
        return self.l_name.area_name if self.l_name else ''

    @property
    def years_left(self):
        if not self.lease_end:
            return None
        return max(0,int((self.lease_end - datetime.date.today()).days / 365.25))

    @property
    def size_text(self):
        if not self.acres:
            return ''
        fraction = {125:'1/8',250:'1/4',500:'1/2',750:'3/4'}.get(int(self.acres * 1000))
        if fraction:
            return f'{fraction} acre'
        return f"{self.acres.normalize():f} acre{'' if self.acres <= 1 else 's'}"

    @property
    def tenure_text(self):
        if self.tenure == self.LEASEHOLD and self.lease_end:
            return f"Leasehold, {self.years_left} year{'' if self.years_left == 1 else 's'} left"
        return self.get_tenure_display()

    @property
    def price_per_acre(self):
        if self.category != self.LAND or not self.acres or self.acres <= 1:
            return None
        return self.price / self.acres

    @property
    def badge(self):
        if self.category == self.LAND:
            return 'Land for sale' if self.offer == self.SALE else 'Land to lease'
        if self.category == self.COMMERCIAL:
            return f"{self.get_kind_display()} {'for sale' if self.offer == self.SALE else 'to let'}"
        return 'For sale'

    @property
    def card(self):
        """The same keys as Room.card."""
        if self.category == self.LAND:
            facts = [
                ('fa-ruler-combined', self.size_text),
                ('fa-file-contract', self.tenure_text),
                ('fa-seedling', self.get_zoning_display()),
                ('fa-certificate', self.get_title_status_display()),
                ('fa-road', self.get_road_display()),
                ('fa-tint', self.water and 'Water'),
                ('fa-bolt', self.electricity and 'Electricity'),
            ]
        else:
            facts = [
                ('fa-home', self.category == self.HOME and self.get_kind_display()),
                ('fa-bed', self.bedrooms and f"{self.bedrooms} bedroom{'' if self.bedrooms == 1 else 's'}"),
                ('fa-bath', self.bathrooms and f"{self.bathrooms} bathroom{'' if self.bathrooms == 1 else 's'}"),
                ('fa-expand', self.floor_space and f'{self.floor_space:,} sqft'),
                ('fa-car', self.parking and f'{self.parking} parking'),
                ('fa-hard-hat', self.category == self.HOME and self.completion == 'off_plan' and 'Off plan'),
            ]
        return {
            'key': f'listing-{self.id}',
            'badge': self.badge,
            'verified': bool(self.manager.verified_at),
            'price': f'KSh {self.price:,.0f}',
            'amount': float(self.price),
            'period': f'/{self.rent_period}' if self.offer == self.RENT else '',
            'title': self.title,
            'subtitle': '',
            'location': self.location_name,
            'facts': [{'icon':icon,'text':text} for icon,text in facts if text],
            'photo': self.picture.url if self.picture else '',
            'url': self.get_absolute_url(),
            'tour_label': 'Book visit',
            'tour_url': reverse('homepage:listing_visit',kwargs={'id':self.id}),
            'book_url': reverse('bookings:book',kwargs={'kind':'listing','id':self.id}),
            'save_url': reverse('homepage:listing_save',kwargs={'id':self.id}),
            'unsave_url': reverse('homepage:listing_unsave',kwargs={'id':self.id}),
            'point': [self.geom.y,self.geom.x] if self.geom else None
        }

    @property
    def details(self):
        """Label and value pairs for the detail page. Empty ones are left out."""
        yes_no = lambda value: 'Yes' if value else 'No'
        land = self.category == self.LAND
        rows = [
            ('Size', self.size_text),
            ('Plot', self.plot_size),
            ('Land use', self.get_zoning_display()),
            ('Type', self.get_kind_display()),
            ('Bedrooms', self.bedrooms),
            ('Bathrooms', self.bathrooms),
            ('Floor space', self.floor_space and f'{self.floor_space:,} sqft'),
            ('Parking bays', self.parking),
            ('Stage', self.category == self.HOME and self.get_completion_display()),
            ('Expected completion', self.completion_date and self.completion_date.strftime('%B %Y')),
            ('Water', land and yes_no(self.water)),
            ('Electricity', land and yes_no(self.electricity)),
            ('Fenced', land and yes_no(self.fenced)),
            ('Access road', self.get_road_display()),
            ('Reference', self.reference),
        ]
        return [(label,value) for label,value in rows if value]

    @property
    def more_photos(self):
        return self.photos.all()

    @property
    def ownership(self):
        end = self.lease_end and f'{self.lease_end.day} {self.lease_end:%B %Y}'
        rows = [
            ('Ownership', self.get_tenure_display()),
            ('Lease length', self.lease_years and f'{self.lease_years} years'),
            ('Lease runs out', end),
            ('Years left', self.lease_end and str(self.years_left)),
            ('Title', self.get_title_status_display()),
            ('Title number', self.title_number),
        ]
        return [(label,value) for label,value in rows if value]

    def get_absolute_url(self):
        return reverse('homepage:listing_detail',kwargs={'id':self.id})


class ListingPhoto(BaseModel):
    listing = models.ForeignKey(Listing,on_delete=models.CASCADE,related_name='photos')
    image = models.ImageField(upload_to = upload_image_path)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return str(self.listing)


class RoomMorePic(BaseModel):
    room_id =  models.ForeignKey(Room,on_delete=models.CASCADE,help_text="The room name")
    image =  models.ImageField(upload_to=upload_image_path,help_text="More pictures of the room ")

    def __str__(self):
        return str(self.room_id)


class Booking(BaseModel):
    building =  models.ForeignKey(Building,on_delete=models.CASCADE,help_text="The  name of the building ")
    property_manager =  models.ForeignKey(Agent,on_delete=models.CASCADE,help_text="The property manager for the buidling")
    user =  models.ForeignKey(User,on_delete=models.CASCADE,blank = True,null =  True,help_text="The user id for the building ")
    room =  models.ForeignKey(Room,on_delete=models.CASCADE,help_text="The room name ")
    booking_status =  models.BooleanField(default=False,help_text="if true it means the room is paid for and hence considered booked ")

    def __str__(self):
        return str(self.building_id)

class Payment(BaseModel):
    booking_id =  models.ForeignKey(Building,on_delete=models.CASCADE)
    amount_paid =  models.DecimalField(max_digits=20,decimal_places=2)
    user_id = models.ForeignKey(User,on_delete=models.CASCADE)
    payment_status = models.BooleanField(default=False)
    payment_type =  models.CharField(max_length=255)

    def __str__(self):
        return str(self.booking_id)


class BuildingMorePic(BaseModel):
    building_id = models.ForeignKey(Building,on_delete=models.CASCADE)
    image =  models.ImageField(upload_to = upload_image_path)

    def __str__(self):
        return str(self.building_id)



class Service(BaseModel):
    title = models.CharField(max_length=255,help_text="The name of the service")
    summary = models.TextField(help_text="Short text shown on the home page")
    description = models.TextField(help_text="Full text shown on the services page")
    image = models.ImageField(upload_to = upload_image_path,blank=True,null=True)
    position = models.PositiveIntegerField(default=0,help_text="Lower numbers are shown first")
    active = models.BooleanField(default=True,help_text="if false the service is hidden")

    class Meta:
        ordering = ['position','id']

    def __str__(self):
        return self.title


class SlidingImages(BaseModel):
    images =  models.ImageField(upload_to = upload_image_path)


class BookTour(BaseModel):
    """A visit to a property. The customer asks, and whoever manages the property confirms it or suggests another time."""
    PENDING, SUGGESTED, CONFIRMED = 'pending', 'suggested', 'confirmed'
    DECLINED, CANCELLED = 'declined', 'cancelled'
    STATUSES = (
        (PENDING,'Waiting for the agent'),(SUGGESTED,'New time suggested'),(CONFIRMED,'Confirmed'),
        (DECLINED,'Declined'),(CANCELLED,'Cancelled'),
    )
    REMINDERS = ((0,'No reminder'),(1,'1 hour before'),(3,'3 hours before'),(24,'1 day before'),(48,'2 days before'))

    user = models.ForeignKey(User,on_delete=models.SET_NULL,blank=True,null=True,related_name='tours',help_text="Empty when it was booked without signing in")
    room = models.ForeignKey(Room,on_delete=models.CASCADE,blank=True,null=True,help_text="For a house for rent")
    listing = models.ForeignKey(Listing,on_delete=models.CASCADE,blank=True,null=True,help_text="For a home for sale, land or commercial space")
    starts_at = models.DateTimeField(blank=True,null=True)
    phone = models.CharField(max_length=255)
    email = models.CharField(max_length=255)
    status = models.CharField(max_length=20,choices=STATUSES,default=PENDING)
    reply = models.TextField(blank=True,help_text="What the agent wrote when answering, such as the meeting point")
    fee = models.DecimalField(max_digits=20,decimal_places=2,blank=True,null=True,help_text="The fee when it was booked. Empty for a free visit")
    fee_paid = models.BooleanField(default=False)
    remind_before = models.PositiveSmallIntegerField(choices=REMINDERS,default=24,help_text="Hours before the tour")
    remind_at = models.DateTimeField(blank=True,null=True,editable=False)
    review_asked = models.BooleanField(default=False,editable=False)

    class Meta:
        ordering = ['-starts_at','-id']

    def __str__(self):
        return f"{self.item} by {self.email}"

    @property
    def item(self):
        return self.room or self.listing

    @property
    def manager(self):
        return self.item.manager

    @property
    def is_past(self):
        return bool(self.starts_at and self.starts_at < timezone.now())

    @property
    def is_open(self):
        """Still to come, and neither declined nor cancelled."""
        return not self.is_past and self.status in (self.PENDING,self.SUGGESTED,self.CONFIRMED)

    @property
    def when(self):
        if not self.starts_at:
            return 'a time to be agreed'
        start = timezone.localtime(self.starts_at)
        return f"{start:%A} {start.day} {start:%B} at {start:%I:%M %p}".replace(' 0',' ')

    def plan_reminder(self):
        """Call after changing the time, the status or the reminder. A moment that has already passed gets no reminder."""
        self.remind_at = None
        if self.status == self.CONFIRMED and self.starts_at and self.remind_before:
            moment = self.starts_at - datetime.timedelta(hours=self.remind_before)
            if moment > timezone.now():
                self.remind_at = moment



class SavedRooms(models.Model):
    user =  models.ForeignKey(User,on_delete=models.CASCADE)
    room = models.ForeignKey(Room,on_delete=models.CASCADE,blank=True,null=True)
    listing = models.ForeignKey(Listing,on_delete=models.CASCADE,blank=True,null=True)
    liked = models.BooleanField(default=False)


    def __str__(self):
        return str(self.user)


class BookingRequest(BaseModel):
    user = models.ForeignKey(User,on_delete=models.CASCADE,blank=True,null=True)
    room = models.ForeignKey(Room,on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    email = models.EmailField()
    contact_phone = models.CharField(max_length=255)
    paid = models.BooleanField(default=False)

    def __str__(self):
        return self.name





class Coordinated(models.Model):
    map_frame = models.ForeignKey(MapLocations,on_delete=models.CASCADE)
    lat = models.CharField(max_length=255)
    lng = models.CharField(max_length=255)

    def __str__(self):
        return str(self.map_frame)


class ContactMessage(BaseModel):
    """What someone wrote on the contact page."""
    name = models.CharField(max_length=100)
    email = models.EmailField()
    phone = models.CharField(max_length=20,blank=True)
    message = models.TextField(max_length=3000)
    answered = models.BooleanField(default=False)

    class Meta:
        ordering = ['answered','-id']

    def __str__(self):
        return f"{self.name}, {self.created_at:%d %B %Y}"
