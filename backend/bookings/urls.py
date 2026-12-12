from django.urls import path

from . import views

app_name = 'bookings'

urlpatterns = [
    path('tours/', views.tours, name='tours'),
    path('tours/<int:id>/', views.tour_update, name='tour_update'),
    path('tours/<int:id>/calendar.ics', views.tour_calendar, name='tour_calendar'),
    path('book/<kind>/<int:id>/', views.book, name='book'),
    path('bookings/', views.bookings, name='bookings'),
    path('bookings/<int:id>/cancel/', views.booking_cancel, name='booking_cancel'),
    path('messages/', views.conversations, name='conversations'),
    path('messages/<int:id>/', views.conversation, name='conversation'),
    path('messages/<int:id>/new/', views.conversation_news, name='conversation_news'),
    path('messages/about/<kind>/<int:id>/', views.conversation_about, name='conversation_about'),
    path('notifications/', views.notifications, name='notifications'),
    path('notifications/<int:id>/', views.notification_open, name='notification_open'),
    path('news/', views.news, name='news'),
]
