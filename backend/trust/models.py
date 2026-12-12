import os
import uuid

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from account.models import Agent, User
from homepage.models import BaseModel, Building, Listing, Room


def private_files():
    """Outside the media folder, so nginx never serves these. Only trust.views.document does, to staff."""
    return FileSystemStorage(location=settings.PRIVATE_ROOT)


def document_path(check, filename):
    return f'checks/{uuid.uuid4().hex}{os.path.splitext(filename)[1].lower()}'


class Check(BaseModel):
    """A document that someone sent to show who they are or what they own. Staff say if it is right."""
    IDENTITY, LICENCE, TITLE = 'identity', 'licence', 'title'
    KINDS = (
        (IDENTITY, 'National ID or passport'), (LICENCE, 'Licence or company registration'), (TITLE, 'Title deed or proof of ownership'))
    SENT, APPROVED, REFUSED = 'sent', 'approved', 'refused'
    STATUSES = ((SENT, 'Being checked'), (APPROVED, 'Approved'), (REFUSED, 'Not accepted'))

    profile = models.ForeignKey(Agent, on_delete=models.CASCADE, related_name='checks')
    kind = models.CharField(max_length=10, choices=KINDS)
    building = models.ForeignKey(Building, on_delete=models.CASCADE, blank=True, null=True, related_name='checks')
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, blank=True, null=True, related_name='checks')
    document = models.FileField(upload_to=document_path, storage=private_files, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=SENT)
    note = models.CharField(max_length=255, blank=True, help_text="Sent to the person, for example why it was not accepted")
    decided_at = models.DateTimeField(blank=True, null=True, editable=False)
    decided_by = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True, editable=False)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'{self.get_kind_display()} of {self.profile}'

    @property
    def item(self):
        return self.building or self.listing


class Review(BaseModel):
    """What a customer says after a visit or a booking. It is about the property and about who manages it."""
    STARS = [MinValueValidator(1), MaxValueValidator(5)]

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='reviews')
    agent = models.ForeignKey(Agent, on_delete=models.CASCADE, related_name='reviews')
    room = models.ForeignKey(Room, on_delete=models.CASCADE, blank=True, null=True, related_name='reviews')
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, blank=True, null=True, related_name='reviews')
    property_stars = models.PositiveSmallIntegerField(validators=STARS)
    agent_stars = models.PositiveSmallIntegerField(validators=STARS)
    text = models.TextField(max_length=1500, blank=True)
    lived_there = models.BooleanField(default=False, help_text="They booked it, and did not only visit")
    reply = models.TextField(max_length=1000, blank=True, help_text="What the agent or owner answered")
    hidden = models.BooleanField(default=False, help_text="Staff can take an insult or a lie off the site")

    class Meta:
        ordering = ['-id']
        constraints = [
            models.UniqueConstraint(fields=['user', 'room'], name='one_review_for_each_room'),
            models.UniqueConstraint(fields=['user', 'listing'], name='one_review_for_each_listing')]

    def __str__(self):
        return f'{self.property_stars} stars for {self.item}'

    @property
    def author(self):
        """Reviews are public, so only the first name and a letter. Never the email."""
        first, *rest = self.user.name.split() or ['A customer']
        return f'{first} {rest[-1][0]}.' if rest else first

    @property
    def item(self):
        return self.room or self.listing


class Report(BaseModel):
    """Someone says that a property or a profile is not right."""
    REASONS = (
        ('money', 'They asked me to pay before a visit, or outside the site'),
        ('fake', 'The property does not exist or the photos are stolen'),
        ('owner', 'The person does not own or manage it'),
        ('wrong', 'The price or the details are wrong'),
        ('gone', 'It is already taken'),
        ('other', 'Something else'))
    OPEN, TAKEN_DOWN, FINE = 'open', 'taken_down', 'fine'
    STATUSES = ((OPEN, 'To look at'), (TAKEN_DOWN, 'Taken off the site'), (FINE, 'Nothing wrong'))

    user = models.ForeignKey(User, on_delete=models.SET_NULL, blank=True, null=True)
    email = models.EmailField(blank=True)
    room = models.ForeignKey(Room, on_delete=models.CASCADE, blank=True, null=True, related_name='reports')
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, blank=True, null=True, related_name='reports')
    agent = models.ForeignKey(Agent, on_delete=models.CASCADE, blank=True, null=True, related_name='reports')
    reason = models.CharField(max_length=10, choices=REASONS)
    text = models.TextField(max_length=2000, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=OPEN)

    class Meta:
        ordering = ['-id']

    def __str__(self):
        return f'{self.get_reason_display()}: {self.item}'

    @property
    def item(self):
        return self.room or self.listing or self.agent
