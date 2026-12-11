from django.urls import path

from . import views

app_name = 'workspace'

urlpatterns = [
    path('', views.overview, name='overview'),
    path('start/', views.start, name='start'),
    path('numbers/', views.numbers, name='numbers'),
    path('profile/', views.profile_page, name='profile'),
    path('tours/', views.tours, name='tours'),
    path('tours/<int:id>/', views.tour_answer, name='tour_answer'),
    path('bookings/', views.bookings, name='bookings'),
    path('bookings/<int:id>/', views.booking_answer, name='booking_answer'),
    path('properties/', views.properties, name='properties'),
    path('listings/new/<category>/', views.listing_new, name='listing_new'),
    path('listings/<int:id>/', views.listing_edit, name='listing_edit'),
    path('buildings/new/', views.building_new, name='building_new'),
    path('buildings/<int:id>/', views.building_edit, name='building_edit'),
    path('buildings/<int:building_id>/rooms/new/', views.room_new, name='room_new'),
    path('rooms/<int:id>/', views.room_edit, name='room_edit'),
    path('<kind>/<int:id>/availability/', views.availability, name='availability'),
    path('payments/', views.payments, name='payments'),
    path('payments/bill/<int:id>/', views.bill_answer, name='bill_answer'),
    path('plans/', views.plans, name='plans'),
    path('plans/<int:id>/buy/', views.plan_buy, name='plan_buy'),
    path('plans/feature/', views.feature, name='feature'),
    path('verification/', views.verification, name='verification'),
    path('reviews/', views.reviews, name='reviews'),
    path('reviews/<int:id>/', views.review_reply, name='review_reply'),
    path('hires/', views.hires, name='hires'),
    path('hires/<int:id>/', views.hire_answer, name='hire_answer'),
    path('hire/<kind>/<int:id>/', views.hire_new, name='hire_new'),
]
