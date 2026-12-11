from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from rest_framework import serializers
from account.models import Agent, User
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
    REFUND_DUE = 'refund_due'
    REFUNDED = 'refunded'
    STATUSES = (
        (PENDING, 'Pending'), (PAID, 'Paid'), (FAILED, 'Not paid'), (REFUND_DUE, 'Refund on its way'), (REFUNDED, 'Refunded'))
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
    bill = models.ForeignKey('Bill',on_delete=models.SET_NULL,blank=True,null=True,related_name='payments')
    manager = models.ForeignKey(Agent,on_delete=models.SET_NULL,blank=True,null=True,related_name='customer_payments',help_text="Who the money is for")
    collected = models.BooleanField(default=False,help_text="Paid through the site, so Rentobay has the money and sends it on to the manager")
    payout = models.ForeignKey('Payout',on_delete=models.SET_NULL,blank=True,null=True,related_name='payments',help_text="When Rentobay sent the money on")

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
    def number(self):
        return f'RB-{self.id:06d}'

    def set_status(self,status):
        self.status = status
        self.save(update_fields=['status','updated_at'])

    @property
    def purpose(self):
        """Example: Rent, June 2026. Land leased by the year only names the year."""
        if not self.rent_month:
            return self.get_kind_display()
        by_year = self.kind == 'rent' and self.listing and self.listing.rent_period == 'year'
        return f"{self.get_kind_display()}, {self.rent_month:{'%Y' if by_year else '%B %Y'}}"


class NotPossible(Exception):
    """The message is for the visitor."""


class Bill(BaseModel):
    """Something a customer still has to pay for a property they booked."""
    KINDS = (('deposit', 'Deposit'), ('rent', 'Rent'), ('instalment', 'Instalment'), ('purchase', 'Full payment'), ('other', 'Other'))

    reservation = models.ForeignKey('bookings.Reservation',on_delete=models.CASCADE,related_name='bills')
    kind = models.CharField(max_length=20,choices=KINDS)
    amount = models.DecimalField(max_digits=20,decimal_places=2)
    due_on = models.DateField()
    paid_at = models.DateTimeField(blank=True,null=True,help_text="When the last part was paid")
    waived_at = models.DateTimeField(blank=True,null=True,help_text="When the manager let the customer off")
    reminded = models.PositiveSmallIntegerField(default=0,editable=False,help_text="How many of the reminders were sent")

    class Meta:
        ordering = ['due_on','id']
        constraints = [models.UniqueConstraint(fields=['reservation','kind','due_on'],name='one_bill_for_each_due_date')]

    def __str__(self):
        return f'{self.purpose}, {self.reservation}'

    @property
    def item(self):
        return self.reservation.item

    @property
    def purpose(self):
        return RoomPayment(
            kind=self.kind,rent_month=self.covers,room=self.reservation.room,listing=self.reservation.listing).purpose

    @property
    def covers(self):
        return self.due_on if self.kind in ('rent','instalment') else None

    @property
    def paid(self):
        return sum(payment.amount for payment in self.payments.all() if payment.status == RoomPayment.PAID)

    @property
    def left(self):
        return max(self.amount - self.paid,0)

    @property
    def is_open(self):
        return not self.paid_at and not self.waived_at

    @property
    def days_late(self):
        return (timezone.localdate() - self.due_on).days


class Payout(BaseModel):
    """Money of customers that Rentobay sent on to an agent, owner or developer."""
    profile = models.ForeignKey(Agent,on_delete=models.PROTECT,related_name='payouts')
    amount = models.DecimalField(max_digits=20,decimal_places=2)
    reference = models.CharField(max_length=150,blank=True,help_text="The M-Pesa code or bank reference of the transfer")
    sent_on = models.DateField(default=timezone.localdate)

    class Meta:
        ordering = ['-sent_on','-id']

    def __str__(self):
        return f'KSh {self.amount:,.0f} to {self.profile}'


class Product(models.Model):
    """What agents, owners and developers can buy: a plan, or a featured place for one property."""
    PLAN, FEATURED = 'plan', 'featured'
    KINDS = ((PLAN, 'Plan for a profile'), (FEATURED, 'Featured place for one property'))

    kind = models.CharField(max_length=10,choices=KINDS)
    name = models.CharField(max_length=60)
    summary = models.CharField(max_length=255,blank=True)
    price = models.PositiveIntegerField(help_text="In whole shillings. The plan that costs 0 is what everybody starts with")
    days = models.PositiveSmallIntegerField(default=30,help_text="How long it lasts")
    property_limit = models.PositiveSmallIntegerField(blank=True,null=True,help_text="For a plan: how many properties can be on the site at once. Empty means no limit")
    featured_places = models.PositiveSmallIntegerField(default=0,help_text="For a plan: how many properties can be featured at no extra cost")
    active = models.BooleanField(default=True,help_text="if false nobody can buy it")

    class Meta:
        ordering = ['kind','price']

    def __str__(self):
        return self.name


class Order(BaseModel):
    """A plan or a featured place that someone bought. It counts once paid_at is set."""
    profile = models.ForeignKey(Agent,on_delete=models.CASCADE,related_name='orders')
    product = models.ForeignKey(Product,on_delete=models.PROTECT,related_name='orders')
    room = models.ForeignKey(Room,on_delete=models.SET_NULL,blank=True,null=True)
    listing = models.ForeignKey(Listing,on_delete=models.SET_NULL,blank=True,null=True)
    amount = models.PositiveIntegerField(help_text="What it cost when it was ordered")
    receipt = models.CharField(max_length=150,blank=True)
    paid_at = models.DateTimeField(blank=True,null=True)
    ends_at = models.DateTimeField(blank=True,null=True)
    reminded = models.BooleanField(default=False,editable=False)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'{self.product} for {self.profile}'

    @property
    def item(self):
        return self.room or self.listing


class Prompt(BaseModel):
    """One M-Pesa request on the phone of a customer. A payment that fails can get another one."""
    WAITING, PAID, FAILED = 'waiting', 'paid', 'failed'
    STATUSES = ((WAITING, 'Waiting for the PIN'), (PAID, 'Paid'), (FAILED, 'Not paid'))

    user = models.ForeignKey(User,on_delete=models.CASCADE,related_name='prompts')
    payment = models.ForeignKey(RoomPayment,on_delete=models.CASCADE,blank=True,null=True,related_name='prompts')
    order = models.ForeignKey(Order,on_delete=models.CASCADE,blank=True,null=True,related_name='prompts')
    phone = models.CharField(max_length=12,help_text="Like 254712345678")
    amount = models.PositiveIntegerField()
    status = models.CharField(max_length=10,choices=STATUSES,default=WAITING)
    mode = models.CharField(max_length=10,help_text="demo, sandbox or live")
    checkout_id = models.CharField(max_length=150,blank=True,db_index=True,help_text="The number Safaricom gave it")
    receipt = models.CharField(max_length=50,blank=True,help_text="The M-Pesa code")
    result = models.CharField(max_length=255,blank=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'KSh {self.amount:,} from {self.phone}'
