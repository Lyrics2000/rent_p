from django import forms
from django.contrib.auth.forms import PasswordResetForm
from django.contrib.auth.password_validation import validate_password
from django.db.models import Q
from django.utils import timezone

from .models import Agent, User

# Raise this when the text of templates/account/terms.html or privacy.html changes.
TERMS_VERSION = '2026-12'


class SiteForm:
    """Gives the fields the look of the site. Put it before the form class."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, (forms.CheckboxInput, forms.RadioSelect, forms.CheckboxSelectMultiple, forms.FileInput)):
                continue
            widget.attrs['class'] = 'field field--text' if isinstance(widget, forms.Textarea) else 'field'


class SignInForm(SiteForm, forms.Form):
    email = forms.EmailField(widget=forms.EmailInput(attrs={'autocomplete': 'username'}))
    password = forms.CharField(strip=False, widget=forms.PasswordInput(attrs={'autocomplete': 'current-password'}))


class SignUpForm(SiteForm, forms.ModelForm):
    role = forms.ChoiceField(choices=User.ROLES, initial=User.CUSTOMER)
    name = forms.CharField(max_length=100, label='Full name', widget=forms.TextInput(attrs={'autocomplete': 'name'}))
    password = forms.CharField(
        strip=False, widget=forms.PasswordInput(attrs={'autocomplete': 'new-password'}),
        help_text='At least 8 characters, and not only numbers.')
    terms = forms.BooleanField(error_messages={'required': 'Accept the terms and the privacy policy to sign up.'})

    class Meta:
        model = User
        fields = ['role', 'name', 'email', 'phone', 'country', 'newsletter']
        widgets = {
            'phone': forms.TextInput(attrs={'type': 'tel', 'autocomplete': 'tel', 'placeholder': '07XX XXX XXX'}),
            'email': forms.EmailInput(attrs={'autocomplete': 'email'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['phone'].required = True
        self.fields['country'].required = True
        self.fields['country'].initial = 'KE'

    def clean_email(self):
        email = User.objects.normalize_email(self.cleaned_data['email'])
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError('There is already an account with this email. Sign in instead.')
        return email

    def clean(self):
        data = super().clean()
        if data.get('password'):
            try:
                validate_password(data['password'], User(email=data.get('email', ''), name=data.get('name', '')))
            except forms.ValidationError as error:
                self.add_error('password', error)
        return data

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data['password'])
        user.is_active = False  # until the email is confirmed
        user.terms_accepted_at = timezone.now()
        user.terms_version = TERMS_VERSION
        user.save()
        return user


class ForgotPasswordForm(PasswordResetForm):
    def get_users(self, email):
        """Also people who never confirmed their email. Not accounts that staff closed."""
        users = User.objects.filter(Q(is_active=True) | Q(email_confirmed_at=None), email__iexact=email)
        return [user for user in users if user.has_usable_password()]


class SettingsForm(SiteForm, forms.ModelForm):
    class Meta:
        model = User
        fields = ['name', 'phone', 'country', 'newsletter']
        labels = {'name': 'Full name', 'newsletter': 'Send me news and new listings by email'}
        help_texts = {'newsletter': ''}


class ListWithUsForm(SiteForm, forms.ModelForm):
    """For a customer who wants to start listing properties."""
    role = forms.ChoiceField(choices=User.ROLES[1:], initial=User.OWNER)
    terms = forms.BooleanField(error_messages={'required': 'Accept the terms and the privacy policy to go on.'})

    class Meta:
        model = User
        fields = ['role', 'name', 'phone']
        labels = {'name': 'Full name'}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['name'].required = True
        self.fields['phone'].required = True
        self.initial['role'] = User.OWNER

    def save(self, commit=True):
        user = super().save(commit=False)
        user.terms_accepted_at = timezone.now()
        user.terms_version = TERMS_VERSION
        user.save()
        return user


class ProfileForm(SiteForm, forms.ModelForm):
    class Meta:
        model = Agent
        fields = ['agent_name', 'company', 'licence_number', 'mobile_number', 'email', 'about', 'agent_profile_picture']
        labels = {
            'agent_name': 'Name', 'company': 'Agency or company', 'mobile_number': 'Phone customers call',
            'licence_number': 'Licence or registration number', 'email': 'Email customers see',
            'about': 'About you', 'agent_profile_picture': 'Photo or logo',
        }
        help_texts = {
            'agent_name': '', 'mobile_number': '', 'email': '', 'agent_profile_picture': '', 'company': 'Optional.',
            'about': 'Shown on your public page.', 'licence_number': 'Only our staff see this, to check your account.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['mobile_number'].validators += User._meta.get_field('phone').validators

    def save(self, commit=True):
        from trust.actions import lose_badge
        profile = super().save(commit)
        if 'agent_name' in self.changed_data:
            lose_badge(profile)
        return profile
