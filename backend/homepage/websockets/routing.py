from django.urls import path

from bookings.consumers import NewsConsumer

ws_urlpattern = [
    path('ws/news/', NewsConsumer.as_asgi()),
]
