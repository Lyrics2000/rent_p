from django import forms
from django.contrib.gis.geos import Point

from account.forms import SiteForm
from account.models import Agent
from payment.models import RoomPayment
from homepage.models import Building, BuildingMorePic, Listing, ListingPhoto, MapLocations, Room, RoomMorePic

MAX_PHOTOS = 12
MAX_PHOTO_MB = 10
RULES = ['tour_fee', 'tour_advice', 'booking_deposit', 'booking_terms', 'deposit_instructions']
RULE_LABELS = {
    'tour_fee': 'Fee for a visit (KSh)', 'tour_advice': 'Advice for visitors',
    'booking_deposit': 'Booking deposit (KSh)', 'booking_terms': 'Booking terms',
    'deposit_instructions': 'How to pay the deposit',
}
MONEY = forms.NumberInput(attrs={'min': 0, 'step': 1})


class PhotosInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class PhotosField(forms.FileField):
    """Several files. PropertyForm.clean_photos checks them one by one."""
    widget = PhotosInput(attrs={'multiple': True, 'accept': 'image/*'})

    def clean(self, data, initial=None):
        return data


class PropertyForm(SiteForm, forms.ModelForm):
    """Shared by the forms for listings, buildings and rooms: more photos, and an optional place on the map."""
    photo_model = None  # the model of the extra photos, and its link back to the property
    photo_link = None
    sections = []

    photos = PhotosField(
        required=False, label='More photos', help_text=f'Up to {MAX_PHOTOS}, each under {MAX_PHOTO_MB} MB.')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk and self.old_photos():
            self.fields['remove'] = forms.ModelMultipleChoiceField(
                queryset=self.old_photos(), required=False, label='Photos to remove', widget=forms.CheckboxSelectMultiple)
        for name in RULES:
            if name in self.fields:
                self.fields[name].label = RULE_LABELS[name]

    def old_photos(self):
        return self.photo_model.objects.filter(**{self.photo_link: self.instance}).order_by('id')

    def clean_photos(self):
        files = self.files.getlist('photos')
        if len(files) > MAX_PHOTOS:
            raise forms.ValidationError(f'Pick at most {MAX_PHOTOS} photos.')
        check = forms.ImageField()
        for file in files:
            self.check_size(file)
            check.clean(file)
            file.seek(0)
        return files

    def check_size(self, file):
        if file and getattr(file, 'size', 0) > MAX_PHOTO_MB * 1024 * 1024:
            raise forms.ValidationError(f'{file.name} is over {MAX_PHOTO_MB} MB.')

    def save_photos(self):
        if self.cleaned_data.get('remove'):
            self.cleaned_data['remove'].delete()
        for file in self.cleaned_data['photos']:
            self.photo_model.objects.create(**{self.photo_link: self.instance}, image=file)

    def save(self, commit=True):
        item = super().save()
        self.save_photos()
        return item

    def grouped(self):
        """The fields under their headings, for the template. Headings without fields are left out."""
        groups = [(title, text, [self[name] for name in names if name in self.fields]) for title, text, names in self.sections]
        return [group for group in groups if group[2]]


class PlacedForm(PropertyForm):
    """For things with a place of their own. The map of the page fills lat and lng."""
    # The title deed was checked for these, so staff have to check it again when they change
    TITLE_FIELDS = {'title_number', 'acres', 'plot_size', 'tenure', 'owner', 'lat', 'lng'}

    area = forms.CharField(max_length=255, label='Area or town', widget=forms.TextInput(attrs={'placeholder': 'Example: Kilimani'}))
    lat = forms.FloatField(min_value=-90, max_value=90, widget=forms.HiddenInput, error_messages={'required': 'Click the map to show where it is.'})
    lng = forms.FloatField(min_value=-180, max_value=180, widget=forms.HiddenInput, error_messages={'required': 'Click the map to show where it is.'})

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.initial['area'] = self.instance.location_name
            if self.instance.geom:
                self.initial.update(lat=self.instance.geom.y, lng=self.instance.geom.x)

    def save(self, commit=True):
        data = self.cleaned_data
        area = data['area'].strip()
        self.instance.geom = Point(data['lng'], data['lat'], srid=4326)
        if self.TITLE_FIELDS & set(self.changed_data):
            self.instance.title_checked_at = None
        self.instance.l_name = MapLocations.objects.filter(area_name__iexact=area).first() or MapLocations.objects.create(
            area_name=area, main_lat=str(data['lat']), main_lng=str(data['lng']))
        return super().save(commit)


PLACE = ('Where it is', 'Type the area, then click the map on the exact spot.', ['area', 'lat', 'lng'])
PHOTOS = ['photos', 'remove']
VISITS = ('Visits', 'What people see when they book a tour. A tour is only a visit and commits them to nothing.', ['tour_fee', 'tour_advice'])
BOOKING = (
    'Booking', 'What a customer does to commit. It counts as booked only after you accept the request.',
    ['booking_deposit', 'deposit_instructions', 'booking_terms'])

# Fields of a listing that only some categories have
CATEGORY_FIELDS = {
    Listing.HOME: ['kind', 'bedrooms', 'bathrooms', 'parking', 'floor_space', 'completion', 'completion_date'],
    Listing.LAND: ['acres', 'plot_size', 'zoning', 'road', 'water', 'electricity', 'fenced'],
    Listing.COMMERCIAL: ['kind', 'floor_space', 'parking'],
}
OWNERSHIP = ['tenure', 'lease_years', 'lease_end', 'title_status', 'title_number']


class ListingForm(PlacedForm):
    photo_model, photo_link = ListingPhoto, 'listing'

    class Meta:
        model = Listing
        fields = [
            'title', 'offer', 'price', 'rent_period', 'negotiable', 'description', 'reference', 'picture',
            'kind', 'bedrooms', 'bathrooms', 'parking', 'floor_space', 'completion', 'completion_date',
            'acres', 'plot_size', 'zoning', 'road', 'water', 'electricity', 'fenced'] + OWNERSHIP + RULES
        widgets = {
            'completion_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'lease_end': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d'),
            'price': MONEY, 'tour_fee': MONEY, 'booking_deposit': MONEY,
            'tour_advice': forms.Textarea(attrs={'rows': 3}), 'booking_terms': forms.Textarea(attrs={'rows': 4}),
            'deposit_instructions': forms.Textarea(attrs={'rows': 3}),
        }
        labels = {
            'price': 'Price (KSh)', 'picture': 'Main photo', 'completion': 'Stage', 'floor_space': 'Floor space (sqft)',
            'completion_date': 'Expected completion', 'lease_years': 'Length of the lease (years)', 'acres': 'Size in acres',
            'tenure': 'Freehold or leasehold', 'title_status': 'Title deed',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        category = self.instance.category
        allowed = CATEGORY_FIELDS[category]
        for names in CATEGORY_FIELDS.values():
            for name in names:
                if name not in allowed:
                    self.fields.pop(name, None)
        if category == Listing.HOME:
            self.instance.offer = Listing.SALE
            del self.fields['offer'], self.fields['rent_period']
        if 'kind' in self.fields:
            kinds = Listing.HOME_KINDS if category == Listing.HOME else Listing.COMMERCIAL_KINDS
            self.fields['kind'] = forms.ChoiceField(
                choices=[('', 'Pick one'), *kinds], label='Type', widget=forms.Select(attrs={'class': 'field'}))
        self.sections = [
            ('About it', '', ['title', 'offer', 'price', 'rent_period', 'negotiable', 'description', 'reference']),
            PLACE,
            ('Details', '', CATEGORY_FIELDS[category]),
            ('Ownership', 'Shown on the site, so buyers can check it.', OWNERSHIP),
            ('Photos', '', ['picture'] + PHOTOS), VISITS, BOOKING,
        ]

    def clean_picture(self):
        self.check_size(self.files.get('picture'))
        return self.cleaned_data['picture']


class BuildingForm(PlacedForm):
    photo_model, photo_link = BuildingMorePic, 'building_id'
    sections = [
        ('About the building', '', ['building_name', 'owner', 'no_of_floors', 'no_of_Room', 'parking_space', 'security', 'tv_connection', 'description']),
        PLACE,
        ('Rent', 'Tenants see this after they have booked.', ['account_number', 'payment_instructions', 'payment_deadline', 'penalties']),
        ('Photos', '', ['building_main_pic'] + PHOTOS),
    ]

    class Meta:
        model = Building
        fields = [
            'building_name', 'owner', 'no_of_floors', 'no_of_Room', 'parking_space', 'security', 'tv_connection', 'description',
            'account_number', 'payment_instructions', 'payment_deadline', 'penalties', 'building_main_pic']
        labels = {
            'owner': 'Name of the owner', 'no_of_floors': 'Floors', 'no_of_Room': 'Rooms in the building', 'parking_space': 'Parking',
            'security': 'Has security, such as guards or CCTV', 'tv_connection': 'Has TV cables',
            'account_number': 'Account number for rent', 'payment_instructions': 'How to pay rent',
            'payment_deadline': 'Next date rent is due', 'penalties': 'Penalty for late rent', 'building_main_pic': 'Main photo',
        }
        help_texts = dict.fromkeys(fields, '')
        widgets = {'payment_deadline': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}

    def clean_building_main_pic(self):
        self.check_size(self.files.get('building_main_pic'))
        return self.cleaned_data['building_main_pic']


class RoomForm(PropertyForm):
    photo_model, photo_link = RoomMorePic, 'room_id'
    sections = [
        ('About it', '', ['room_name', 'room_type', 'rent', 'deposit', 'floor', 'bathtab_np', 'room_size', 'balcony', 'description']),
        ('Photos', '', ['room_picture'] + PHOTOS), VISITS, BOOKING,
    ]

    class Meta:
        model = Room
        fields = [
            'room_name', 'room_type', 'rent', 'deposit', 'floor', 'bathtab_np', 'room_size', 'balcony', 'description',
            'room_picture'] + RULES
        labels = {
            'room_name': 'House or room number', 'room_type': 'Type', 'rent': 'Rent per month (KSh)', 'deposit': 'Rent deposit (KSh)',
            'bathtab_np': 'Bathrooms', 'room_size': 'Size (sqft)', 'balcony': 'Has a balcony', 'room_picture': 'Main photo',
        }
        help_texts = {name: '' for name in fields if name not in RULES} | {
            'deposit': 'Paid with the first rent. The booking deposit below is separate.'}
        widgets = {
            'rent': MONEY, 'deposit': MONEY, 'tour_fee': MONEY, 'booking_deposit': MONEY,
            'tour_advice': forms.Textarea(attrs={'rows': 3}), 'booking_terms': forms.Textarea(attrs={'rows': 4}),
            'deposit_instructions': forms.Textarea(attrs={'rows': 3}),
        }

    def clean_room_picture(self):
        self.check_size(self.files.get('room_picture'))
        return self.cleaned_data['room_picture']

    def save(self, commit=True):
        first = self.instance.pk is None
        room = super().save(commit)
        if first:
            # The slideshow of the room page only shows these
            RoomMorePic.objects.create(room_id=room, image=room.room_picture.name)
        return room


class HireForm(SiteForm, forms.Form):
    agent = forms.ModelChoiceField(queryset=Agent.objects.none(), empty_label='Pick an agent')
    commission = forms.CharField(max_length=100, required=False, help_text='What you offer, for example 5% of the sale price or one month of rent.')
    message = forms.CharField(max_length=1000, required=False, widget=forms.Textarea(attrs={'rows': 4}))

    def __init__(self, *args, agents, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['agent'].queryset = agents
        self.fields['agent'].label_from_instance = lambda agent: f'{agent.agent_name}, {agent.company}' if agent.company else agent.agent_name


class ReceivedForm(forms.Form):
    """Money that the manager got outside the site."""
    amount = forms.DecimalField(min_value=1, max_digits=12, decimal_places=2, error_messages={'required': 'Enter the amount.'})
    method = forms.ChoiceField(choices=RoomPayment.METHODS)
    receipt = forms.CharField(max_length=150, required=False)
