import datetime

from django import forms
from django.utils import timezone

from account.forms import SiteForm
from account.models import validate_phone
from payment.models import RoomPayment


class TourTimeField(forms.DateTimeField):
    """A moment in the next three months, as sent by <input type="datetime-local">."""
    input_formats = ['%Y-%m-%dT%H:%M']
    widget = forms.DateTimeInput(attrs={'type': 'datetime-local'}, format='%Y-%m-%dT%H:%M')
    default_error_messages = {'required': 'Pick a day and a time.', 'invalid': 'Pick a day and a time.'}

    def clean(self, value):
        moment = super().clean(value)
        if moment and moment <= timezone.now():
            raise forms.ValidationError('This time has already passed. Pick a later one.')
        if moment and moment > timezone.now() + datetime.timedelta(days=90):
            raise forms.ValidationError('Pick a day in the next three months.')
        return moment


class TourForm(forms.Form):
    starts_at = TourTimeField()
    phone = forms.CharField(
        max_length=20, validators=[validate_phone], error_messages={'required': 'Enter your phone number.'})
    email = forms.EmailField(error_messages={'required': 'Enter a valid email address.'})


class TourAnswerForm(forms.Form):
    """starts_at is only needed for a new time."""
    starts_at = TourTimeField(required=False)
    reply = forms.CharField(max_length=500, required=False)


class BookForm(SiteForm, forms.Form):
    phone = forms.CharField(max_length=20, validators=[validate_phone], widget=forms.TextInput(attrs={'type': 'tel'}))
    method = forms.ChoiceField(choices=RoomPayment.METHODS, label='How did you pay the deposit?')
    receipt = forms.CharField(
        max_length=150, label='Receipt number', help_text='The M-Pesa code, or the number on the bank or cash receipt.')
    message = forms.CharField(
        max_length=1000, required=False, label='Message (optional)',
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': 'For example, when you want to move in'}))
    terms = forms.BooleanField(error_messages={'required': 'Accept the terms to book.'})

    def __init__(self, *args, deposit=None, **kwargs):
        super().__init__(*args, **kwargs)
        if not deposit:
            del self.fields['method'], self.fields['receipt']
