from django.urls import path

from . import views

app_name = 'growth'

urlpatterns = [
    path('alerts/', views.alerts_page, name='alerts'),
    path('alerts/new/', views.alert_new, name='alert_new'),
    path('alerts/<int:id>/', views.alert_change, name='alert_change'),
    path('alerts/stop/<token>/', views.alert_stop, name='alert_stop'),
    path('areas/', views.areas_page, name='areas'),
    path('areas/<slug:county>/', views.area_page, name='county'),
    path('areas/<slug:county>/<slug:area>/', views.area_page, name='area'),
    path('sitemap.xml', views.sitemap, name='sitemap'),
    path('robots.txt', views.robots, name='robots'),
    path('manifest.webmanifest', views.manifest, name='manifest'),
    path('sw.js', views.service_worker, name='service_worker'),
    path('offline/', views.offline, name='offline'),
]
