from django.urls import path

from . import views

app_name = "payment"
urlpatterns = [
    path("", views.bills, name="bills"),
    path("bill/<int:id>/", views.pay_bill, name="pay_bill"),
    path("<int:id>/again/", views.pay_again, name="pay_again"),
    path("<int:id>/receipt/", views.receipt, name="receipt"),
    path("request/<int:id>/", views.prompt, name="prompt"),
    path("request/<int:id>/status/", views.prompt_status, name="prompt_status"),
    path("result/<token>/", views.mpesa_result, name="mpesa_result"),
    path("statement/", views.statement, name="statement"),
]
