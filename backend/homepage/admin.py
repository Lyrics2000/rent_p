from django.contrib import admin
from leaflet.admin import LeafletGeoAdmin
from .models import (
    Building,
    Room,
    RoomMorePic,
    Booking,
    Payment,
    BuildingMorePic,
    SlidingImages,
    BookTour,
    SavedRooms,
    BookingRequest,
    MapLocations,
    Coordinated,
    Service,
    ContactMessage,
    County,
    Listing,
    ListingPhoto
)
from bookings.actions import name_of, tell_manager

# Register your models here.

class BuildingAdmin(LeafletGeoAdmin):
    list_display = ['__str__','agent','no_of_floors','no_of_Room','geom','parking_space','security','tv_connection','account_number','owner','payment_deadline','penalties','building_main_pic','approved']
    list_filter = ['approved']
    class Meta:
        model = Building


class ApprovalAdmin:
    """Tells the people behind a property when staff put it on the site."""
    def save_model(self,request,obj,form,change):
        super().save_model(request,obj,form,change)
        if 'approved' in form.changed_data and obj.approved:
            tell_manager(obj.manager,'Your property is on the site',f'{name_of(obj)} is approved and shows on the site.',obj.get_absolute_url(),'fa-check-circle')


class RoomAdmin(ApprovalAdmin,admin.ModelAdmin):
    list_display = ['room_name','building','room_type','rent','featured','approved','paid']
    list_filter = ['approved','paid','room_type']
    list_editable = ['featured','approved']
    search_fields = ['room_name','building__building_name']


class BookTourAdmin(admin.ModelAdmin):
    list_display = ['item','starts_at','status','email','phone','fee','fee_paid']
    list_filter = ['status']
    search_fields = ['email','phone','room__building__building_name','listing__title']
    raw_id_fields = ['user']


admin.site.register(Building,BuildingAdmin)
admin.site.register(Room,RoomAdmin)
admin.site.register(BookTour,BookTourAdmin)
admin.site.register(RoomMorePic)
admin.site.register(Booking)
admin.site.register(Payment)
admin.site.register(BuildingMorePic)
admin.site.register(SlidingImages)
admin.site.register(SavedRooms)
admin.site.register(BookingRequest)
admin.site.register(MapLocations)
admin.site.register(Coordinated)


class ServiceAdmin(admin.ModelAdmin):
    list_display = ['title','position','active']
    list_editable = ['position','active']


admin.site.register(Service,ServiceAdmin)
admin.site.register(County)


class ListingPhotoInline(admin.TabularInline):
    model = ListingPhoto
    extra = 1


class ListingAdmin(ApprovalAdmin,LeafletGeoAdmin):
    list_display = ['title','category','offer','price','l_name','tenure','lease_end','featured','approved','taken']
    list_filter = ['category','offer','tenure','zoning','title_status','approved','taken']
    list_editable = ['featured','approved','taken']
    search_fields = ['title','reference','title_number','l_name__area_name']
    inlines = [ListingPhotoInline]
    fieldsets = [
        (None,{'fields':['category','offer','title','agent','owned_by','price','rent_period','negotiable','description','picture','reference']}),
        ('Where it is',{'fields':['l_name','geom']}),
        ('Homes and commercial space',{'fields':['kind','bedrooms','bathrooms','parking','floor_space','completion','completion_date']}),
        ('Land',{'fields':['acres','plot_size','zoning','road','water','electricity','fenced']}),
        ('Ownership',{'fields':['tenure','lease_years','lease_end','title_status','title_number']}),
        ('Visits and bookings',{'fields':['tour_fee','tour_advice','booking_deposit','deposit_instructions','booking_terms']}),
        ('On the site',{'fields':['approved','featured','taken']}),
    ]


admin.site.register(Listing,ListingAdmin)


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ['name','email','phone','message','created_at','answered']
    list_filter = ['answered']
    list_editable = ['answered']
