from django.urls import path

from . import views

app_name = 'insights'

urlpatterns = [
    path('press/', views.press, name='press'),
    path('numbers/', views.site_numbers, name='site_numbers'),
    path('health/', views.health, name='health'),
]
