from django.core.exceptions import ValidationError
from django.db import models

from account.models import Agent, User
from homepage.models import BaseModel, Building, Listing, Room


class Reservation(BaseModel):
    """A customer commits to a property, with a deposit or by accepting the terms. Once the manager accepts, it is booked."""
    REQUESTED, ACCEPTED, DECLINED, CANCELLED = 'requested', 'accepted', 'declined', 'cancelled'
    STATUSES = (
        (REQUESTED, 'Waiting for an answer'), (ACCEPTED, 'Booked'), (DECLINED, 'Declined'), (CANCELLED, 'Cancelled'))

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reservations')
    room = models.ForeignKey(Room, on_delete=models.CASCADE, blank=True, null=True, related_name='reservations')
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, blank=True, null=True, related_name='reservations')
    status = models.CharField(max_length=20, choices=STATUSES, default=REQUESTED)
    phone = models.CharField(max_length=20)
    message = models.TextField(blank=True, help_text="What the customer wrote")
    reply = models.TextField(blank=True, help_text="What the agent or owner answered")
    # As they were when the customer agreed, because the property can change later
    terms = models.TextField(blank=True)
    deposit = models.DecimalField(max_digits=20, decimal_places=2, blank=True, null=True)
    payment = models.OneToOneField(
        'payment.RoomPayment', on_delete=models.SET_NULL, blank=True, null=True, related_name='reservation',
        help_text="The deposit on the customer's statement")
    answered_at = models.DateTimeField(blank=True, null=True)
    # Agreed when the manager accepts. The bills come from these
    price = models.DecimalField(
        max_digits=20, decimal_places=2, blank=True, null=True,
        help_text="The agreed rent for each period, or the agreed price of a sale")
    starts_on = models.DateField(blank=True, null=True, help_text="The day the first payment is due")
    instalments = models.PositiveSmallIntegerField(default=1, help_text="For a sale: how many monthly payments")

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'{self.item} by {self.user}'

    def clean(self):
        if bool(self.room) == bool(self.listing):
            raise ValidationError('Pick a room or a listing, not both.')

    @property
    def item(self):
        return self.room or self.listing

    @property
    def manager(self):
        return self.item.manager


class AgentHire(BaseModel):
    """An owner or developer asks an agent to sell or let a property for them."""
    REQUESTED, ACCEPTED, DECLINED, ENDED = 'requested', 'accepted', 'declined', 'ended'
    STATUSES = (
        (REQUESTED, 'Waiting for the agent'), (ACCEPTED, 'Managed by the agent'), (DECLINED, 'Declined'), (ENDED, 'Ended'))

    owner = models.ForeignKey(Agent, on_delete=models.CASCADE, related_name='hires_made')
    agent = models.ForeignKey(Agent, on_delete=models.CASCADE, related_name='hires_received')
    building = models.ForeignKey(Building, on_delete=models.CASCADE, blank=True, null=True, related_name='hires')
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, blank=True, null=True, related_name='hires')
    status = models.CharField(max_length=20, choices=STATUSES, default=REQUESTED)
    commission = models.CharField(max_length=100, blank=True, help_text="Example: 5% of the sale price")
    message = models.TextField(blank=True)
    reply = models.TextField(blank=True)

    class Meta:
        ordering = ['-created_at', '-id']

    def __str__(self):
        return f'{self.agent} for {self.item}'

    @property
    def item(self):
        return self.building or self.listing


class Conversation(BaseModel):
    """A chat between a customer and the manager of a property, about one property or about nothing in particular."""
    customer = models.ForeignKey(User, on_delete=models.CASCADE, related_name='conversations')
    agent = models.ForeignKey(Agent, on_delete=models.CASCADE, related_name='conversations')
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, blank=True, null=True)
    listing = models.ForeignKey(Listing, on_delete=models.SET_NULL, blank=True, null=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f'{self.customer} and {self.agent}'

    @property
    def item(self):
        return self.room or self.listing

    def other_side(self, user):
        """Who this user is talking to: the login that gets the message. None if the agent has no login yet."""
        return self.agent.user if user == self.customer else self.customer

    def other_name(self, user):
        return self.agent.agent_name if user == self.customer else self.customer.display_name


class Message(BaseModel):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(User, on_delete=models.CASCADE)
    text = models.TextField(max_length=2000)
    read_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.text[:60]

    @property
    def is_risky(self):
        """The other side asks the customer for money, which belongs on the site."""
        from trust.actions import asks_for_money
        return self.sender_id != self.conversation.customer_id and asks_for_money(self.text)


class Notification(BaseModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='notifications')
    icon = models.CharField(max_length=40, default='fa-bell')
    text = models.CharField(max_length=255)
    url = models.CharField(max_length=255, blank=True)
    read_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return self.text
