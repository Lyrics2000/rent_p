from django.contrib import admin
from . import billing
from .models import Bill,MpesaResquest,MpesaQuery,MpesaPayment,Order,Payout,Product,Prompt,RoomPayment



class MpesaLipaAdmin(admin.ModelAdmin):
    list_display = ['__str__' , 'user_id','room_id','chechoutrequestid','responsecode','responsedescription']
    class Meta:
        model = MpesaResquest



admin.site.register(MpesaResquest,MpesaLipaAdmin)


class MpesaQueryAdmin(admin.ModelAdmin):
    list_display = ['__str__' ,'mpesa_request_id', 'response_code','response_description','merchant_id','checkout_request_id','result_code','result_description','status','request_id']
    class Meta:
        model = MpesaQuery

admin.site.register(MpesaQuery,MpesaQueryAdmin)
admin.site.register(MpesaPayment)


class RoomPaymentAdmin(admin.ModelAdmin):
    list_display = ['user','room','listing','kind','rent_month','amount','method','status','receipt','paid_on','manager','collected','payout']
    list_filter = ['status','collected',('payout',admin.EmptyFieldListFilter),'kind','method']
    raw_id_fields = ['user','room','listing','bill','manager','payout']
    actions = ['sent_on','refunded']

    @admin.action(description='The money was sent to the manager')
    def sent_on(self,request,queryset):
        count = billing.pay_out(queryset)
        self.message_user(request,f'{count} payouts saved. Add the M-Pesa or bank reference to each.' if count else 'Nothing to send on. Only paid money that the site collected can be.')

    @admin.action(description='The money was sent back to the customer')
    def refunded(self,request,queryset):
        count = queryset.filter(status=RoomPayment.REFUND_DUE).update(status=RoomPayment.REFUNDED)
        self.message_user(request,f'{count} refunds saved.')
    search_fields = ['user__email','room__room_name','room__building__building_name','listing__title','receipt']
    date_hierarchy = 'paid_on'

admin.site.register(RoomPayment,RoomPaymentAdmin)


@admin.register(Bill)
class BillAdmin(admin.ModelAdmin):
    list_display = ['reservation','kind','amount','due_on','paid_at','waived_at']
    list_filter = ['kind',('paid_at',admin.EmptyFieldListFilter),'due_on']
    raw_id_fields = ['reservation']


@admin.register(Payout)
class PayoutAdmin(admin.ModelAdmin):
    list_display = ['profile','amount','reference','sent_on']
    list_editable = ['reference']
    raw_id_fields = ['profile']


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['name','kind','price','days','property_limit','featured_places','active']
    list_editable = ['price','days','property_limit','featured_places','active']
    list_filter = ['kind']


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['profile','product','room','listing','amount','paid_at','ends_at','receipt']
    list_filter = ['product',('paid_at',admin.EmptyFieldListFilter)]
    raw_id_fields = ['profile','room','listing']


@admin.register(Prompt)
class PromptAdmin(admin.ModelAdmin):
    """A log, so nobody can turn a request into money by hand."""
    list_display = ['created_at','user','phone','amount','status','result','receipt','mode']
    list_filter = ['status','mode']
    search_fields = ['phone','receipt','checkout_id','user__email']

    def has_add_permission(self,request):
        return False

    def has_change_permission(self,request,obj=None):
        return False
