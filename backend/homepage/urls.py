

from django.urls import path
from .views import (
    FilterWithCurrentLocation,
    index,
    map_search_view,
    map_detailed_page,
    FilterRoom,
    room_detailed_page,
    listing_listview,
    book_request,
    saved_room,
    all_saved_rooms,
    unsaved_room,
    paid_rooms,
    room_detailed_page_paid,
    SendHTML,
    SendContactMail,
    GetRoomAl,
    SendContactAdminMail,
    services_page,
    contact_page,
    featured_page,
    agents_page,
    agent_detail_page,
    listing_detail,
    listing_visit,
    listing_save
)

app_name = "homepage"
urlpatterns = [
    path('', index,name="homepage"),
    path('contact/',contact_page,name="contact"),
    path('services/',services_page,name="services"),
    path('featured/',featured_page,name="featured"),
    path('agents/',agents_page,name="agents"),
    path('agents/<int:agent_id>/',agent_detail_page,name="agent_detail"),
    path('map_search',map_search_view,name="map_search"),
    path('map_detailed/<int:id>/',map_detailed_page,name="map_detailed"),
    path('filter_room/',FilterRoom.as_view(),name="filtered_data"),
    path('room_detailed/<int:id>/',room_detailed_page,name="room_detailed"),
    path('room_detailed_paid/<int:id>/',room_detailed_page_paid,name="room_detailed_page_paid"),

    path('listing_listview/',listing_listview,name="listing_listview"),
    path('listings/<category>/',listing_listview,name="listings"),
    path('listing/<int:id>/',listing_detail,name="listing_detail"),
    path('listing/<int:id>/visit/',listing_visit,name="listing_visit"),
    path('listing/<int:id>/save/',listing_save,name="listing_save"),
    path('listing/<int:id>/unsave/',listing_save,{'liked':False},name="listing_unsave"),
    path('book_request/<int:id>/',book_request,name="book_request"),
    path('saved_rentals/<int:id>/',saved_room,name="saved_rentals"),
    path('all_saved_rooms/',all_saved_rooms,name="all_saved_rooms"),
    path('unsaved_room/<int:id>/',unsaved_room,name="unsaved_rentals"),
    path("paid_rooms/",paid_rooms,name="paid_rooms"),
    path("send_mail/kanzi/",SendHTML.as_view()),
    path("send_email_contact_kanzi/",SendContactMail.as_view()),
    path("get_all_rooms/",GetRoomAl.as_view(),name="all_rm"),
    path("send_em/",SendContactAdminMail.as_view()),
    path("search_with_lat/",FilterWithCurrentLocation.as_view(),name="search_with_lat_and_lon"),
]

