from django.urls import path
from bookings.consumers import NewsConsumer
from .consumer import (
PaymentSuccessfullMessage)


ws_urlpattern = [
    path('ws/payment_successfull/',PaymentSuccessfullMessage.as_asgi()),
    path('ws/news/',NewsConsumer.as_asgi())
]

