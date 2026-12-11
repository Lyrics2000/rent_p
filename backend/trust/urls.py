from django.urls import path

from . import views

app_name = 'trust'

urlpatterns = [
    path('safety/', views.safety, name='safety'),
    path('review/<kind>/<int:id>/', views.review, name='review'),
    path('report/<kind>/<int:id>/', views.report, name='report'),
    path('documents/<int:id>/', views.document, name='document'),
]
