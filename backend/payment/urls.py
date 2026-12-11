from django.urls import path

from .views import statement

app_name = "payment"
urlpatterns = [
    path("statement/", statement, name="statement"),
]
