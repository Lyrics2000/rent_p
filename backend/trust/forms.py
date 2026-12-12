from django import forms

from account.forms import SiteForm

from .models import Report, Review

MAX_MB = 10


class DocumentForm(forms.Form):
    """A photo or PDF. What is inside decides, not the name of the file."""
    document = forms.FileField(error_messages={'required': 'Pick a photo or a PDF.'})

    def clean_document(self):
        file = self.cleaned_data['document']
        if file.size > MAX_MB * 1024 * 1024:
            raise forms.ValidationError(f'The file is over {MAX_MB} MB.')
        ending = file.name.rsplit('.', 1)[-1].lower()
        start = file.read(5)
        file.seek(0)
        if ending == 'pdf' and start == b'%PDF-':
            return file
        if ending not in ('jpg', 'jpeg', 'png', 'webp'):
            raise forms.ValidationError('Send a photo (JPG or PNG) or a PDF.')
        try:
            forms.ImageField().clean(file)
        except forms.ValidationError:
            raise forms.ValidationError('This file is not a photo or a PDF.')
        file.seek(0)
        return file


STARS = [(5, 'Excellent'), (4, 'Good'), (3, 'Fine'), (2, 'Poor'), (1, 'Bad')]


class ReviewForm(SiteForm, forms.Form):
    property_stars = forms.TypedChoiceField(choices=STARS, coerce=int, widget=forms.RadioSelect, label='The property')
    agent_stars = forms.TypedChoiceField(choices=STARS, coerce=int, widget=forms.RadioSelect, label='The agent or owner')
    text = forms.CharField(
        max_length=1500, required=False, label='What should others know? (optional)',
        widget=forms.Textarea(attrs={'rows': 5, 'placeholder': 'Was it like the photos? How are water, noise and security?'}))


class ReportForm(SiteForm, forms.ModelForm):
    class Meta:
        model = Report
        fields = ['reason', 'text', 'email']
        labels = {'reason': 'What is wrong?', 'text': 'What happened?', 'email': 'Your email, so we can ask you more (optional)'}
        widgets = {'text': forms.Textarea(attrs={'rows': 5}), 'reason': forms.RadioSelect}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['reason'].choices = Report.REASONS
        self.fields['reason'].error_messages['required'] = 'Pick what is wrong.'


class ReplyForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ['reply']
