from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from rest_framework import serializers
from account.models import User
# from mainapp.models import Booking
from homepage.models import Listing, Room

# Create your models here.
class MpesaResquest(models.Model):
    user_id =  models.ForeignKey(User,on_delete=models.CASCADE)
    room_id =  models.ForeignKey(Room,on_delete=models.CASCADE)
    merchantRequestid =  models.CharField(max_length=255)
    chechoutrequestid =  models.CharField(max_length=255)
    responsecode =  models.CharField(max_length=10)
    responsedescription =  models.TextField()
    customerMessage =  models.TextField()
    status =  models.CharField(max_length=255,blank=True,null=True)
    request_id = models.CharField(max_length=255,blank=True,null=True)
    callback_url =  models.URLField(null=True,blank=True)

    def __str__(self):
        return self.merchantRequestid
class BaseModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True

class MpesaQuery(BaseModel):
    mpesa_request_id =  models.ForeignKey(MpesaResquest,on_delete=models.CASCADE)
    response_code =  models.CharField(max_length=255)
    response_description =  models.TextField()
    merchant_id =  models.CharField(max_length=255)
    checkout_request_id =  models.CharField(max_length=255)
    result_code = models.CharField(max_length=255)
    result_description =  models.TextField()
    status = models.CharField(max_length=255)
    request_id =  models.TextField()


    def __str__(self):
        return self.response_code



class MpesaPayment(BaseModel):
    amount = models.DecimalField(max_digits=30, decimal_places=2)
    result_description = models.TextField()
    merchant_id = models.CharField(max_length=150,blank=True,null=True)
    checkout_request_id = models.CharField(max_length=150,blank=True,null=True)
    mpesaReceiptNumber = models.CharField(max_length=150,blank=True,null=True)
    name = models.CharField(max_length=150,blank=True,null=True)
    transaction_date = models.DateTimeField(blank=True,null=True)
    phone_number = models.CharField(max_length=150,blank=True,null=True)

    class Meta:
        verbose_name = 'Mpesa Payment'
        verbose_name_plural = 'Mpesa Payments'

    def __str__(self):
        return self.merchant_id


class RoomPayment(BaseModel):
    """One line of a customer's statement, for a room or for a listing (land, a home for sale or business space). M-Pesa payments are added by the site, others can be added in the admin."""
    PENDING = 'pending'
    PAID = 'paid'
    FAILED = 'failed'
    STATUSES = ((PENDING, 'Pending'), (PAID, 'Paid'), (FAILED, 'Not paid'))
    KINDS = (('booking', 'Booking'), ('deposit', 'Deposit'), ('rent', 'Rent'), ('instalment', 'Instalment'), ('purchase', 'Full payment'), ('other', 'Other'))
    METHODS = (('mpesa', 'M-Pesa'), ('bank', 'Bank'), ('cash', 'Cash'), ('card', 'Card'))

    user = models.ForeignKey(User,on_delete=models.CASCADE,related_name='room_payments')
    room = models.ForeignKey(Room,on_delete=models.PROTECT,related_name='payments',blank=True,null=True)
    listing = models.ForeignKey(Listing,on_delete=models.PROTECT,related_name='payments',blank=True,null=True,help_text="Pick a room or a listing, not both")
    kind = models.CharField(max_length=20,choices=KINDS,default='rent',help_text="What the money was for")
    rent_month = models.DateField(blank=True,null=True,help_text="For rent and instalments: any day in the month it covers")
    amount = models.DecimalField(max_digits=20,decimal_places=2)
    method = models.CharField(max_length=20,choices=METHODS,default='mpesa')
    status = models.CharField(max_length=20,choices=STATUSES,default=PENDING)
    receipt = models.CharField(max_length=150,blank=True,help_text="M-Pesa code, or the bank or cash receipt number")
    paid_on = models.DateTimeField(default=timezone.now,help_text="When the payment was made")
    checkout_request_id = models.CharField(max_length=150,blank=True,db_index=True,editable=False)

    class Meta:
        ordering = ['-paid_on','-id']

    def __str__(self):
        return f"{self.get_kind_display()} for {self.item}"

    def clean(self):
        if bool(self.room) == bool(self.listing):
            raise ValidationError("Pick a room or a listing, not both.")

    @property
    def item(self):
        return self.room or self.listing

    @property
    def purpose(self):
        """Example: Rent, June 2026. Land leased by the year only names the year."""
        if not self.rent_month:
            return self.get_kind_display()
        by_year = self.kind == 'rent' and self.listing and self.listing.rent_period == 'year'
        return f"{self.get_kind_display()}, {self.rent_month:{'%Y' if by_year else '%B %Y'}}"



