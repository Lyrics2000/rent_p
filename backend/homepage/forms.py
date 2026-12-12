from django import forms

from account.forms import SiteForm
from account.models import validate_phone

from .models import ContactMessage


class ContactForm(SiteForm, forms.ModelForm):
    phone = forms.CharField(
        max_length=20, required=False, label='Phone (optional)', validators=[validate_phone],
        widget=forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel'}))

    class Meta:
        model = ContactMessage
        fields = ['name', 'email', 'phone', 'message']
        widgets = {'message': forms.Textarea(attrs={'rows': 5})}
