from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from account.forms import ListWithUsForm, ProfileForm
from account.models import Agent, User
from bookings import actions
from bookings.actions import NotPossible
from bookings.forms import TourAnswerForm
from bookings.models import AgentHire, Reservation
from bookings.views import first_error
from homepage.models import BookTour, Building, Listing, Room

from .forms import BuildingForm, HireForm, ListingForm, RoomForm


def workspace(view):
    """For people with a public profile. Others are sent to the page where they can start one."""
    @login_required
    @wraps(view)
    def guarded(request, *args, **kwargs):
        profile = Agent.objects.filter(user=request.user).first()
        if profile is None:
            return redirect('workspace:start')
        return view(request, profile, *args, **kwargs)
    return guarded


def page(request, template, profile, tab, **context):
    return render(request, template, {
        'profile': profile, 'tab': tab,
        'waiting_tours': tours_of(profile).filter(status=BookTour.PENDING, starts_at__gt=timezone.now()).count(),
        'waiting_bookings': bookings_of(profile).filter(status=Reservation.REQUESTED).count(),
        'waiting_hires': profile.hires_received.filter(status=AgentHire.REQUESTED).count(),
        **context})


def attempt(request, done, action, *args, **kwargs):
    """Runs an action and tells the visitor how it went."""
    try:
        action(*args, **kwargs)
        messages.success(request, done)
    except NotPossible as problem:
        messages.error(request, str(problem))


# ---------- What belongs to a profile ----------
def tours_of(profile):
    return BookTour.objects.filter(Q(room__building__agent=profile) | Q(listing__agent=profile)).select_related(
        'user', 'room__building__l_name', 'listing__l_name')


def bookings_of(profile):
    return Reservation.objects.filter(Q(room__building__agent=profile) | Q(listing__agent=profile)).select_related(
        'user', 'payment', 'room__building__l_name', 'listing__l_name')


def mine(model, profile):
    """Listings or buildings that the profile manages, or owns while an agent manages them."""
    return model.objects.filter(Q(agent=profile) | Q(owned_by=profile)).select_related('agent', 'owned_by', 'l_name')


# ---------- Starting out ----------
@login_required
def start(request):
    """A customer becomes an agent, owner or developer."""
    if Agent.objects.filter(user=request.user).exists():
        return redirect('workspace:overview')
    form = ListWithUsForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save().open_profile()
        messages.success(request, 'Your workspace is ready. Complete your profile so we can approve it.')
        return redirect('workspace:profile')
    return render(request, 'start.html', {'form': form})


@workspace
def overview(request, profile):
    now = timezone.now()
    listings, buildings = mine(Listing, profile), mine(Building, profile)
    rooms = Room.objects.filter(building__in=buildings)
    return page(
        request, 'overview.html', profile, 'overview',
        next_tours=tours_of(profile).filter(status=BookTour.CONFIRMED, starts_at__gt=now).order_by('starts_at')[:5],
        live=listings.filter(approved=True, taken=False).count() + rooms.filter(approved=True, paid=False).count(),
        in_review=listings.filter(approved=False).count() + rooms.filter(approved=False).count(),
        taken=listings.filter(taken=True).count() + rooms.filter(paid=True).count())


@workspace
def profile_page(request, profile):
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your profile is saved.')
        return redirect('workspace:profile')
    return page(request, 'profile.html', Agent.objects.get(pk=profile.pk), 'profile', form=form)


# ---------- Answering customers ----------
@workspace
def tours(request, profile):
    everything = list(tours_of(profile))
    waiting = [tour for tour in everything if tour.is_open and tour.status == BookTour.PENDING]
    coming = [tour for tour in everything if tour.is_open and tour.status != BookTour.PENDING]
    by_time = lambda tour: tour.starts_at or timezone.now()
    return page(
        request, 'workspace_tours.html', profile, 'tours',
        waiting=sorted(waiting, key=by_time), coming=sorted(coming, key=by_time),
        old=[tour for tour in everything if not tour.is_open][:30])


@workspace
@require_POST
def tour_answer(request, profile, id):
    tour = get_object_or_404(tours_of(profile), id=id)
    answer = request.POST.get('answer')
    if answer == 'fee':
        tour.fee_paid = not tour.fee_paid
        tour.save(update_fields=['fee_paid', 'updated_at'])
        messages.success(request, 'The fee is marked as received.' if tour.fee_paid else 'The fee is marked as not received.')
        return redirect('workspace:tours')
    done = {
        BookTour.CONFIRMED: 'The tour is confirmed. We told the customer.',
        BookTour.SUGGESTED: 'We sent the new time to the customer.',
        BookTour.DECLINED: 'The tour is declined. We told the customer.',
    }
    form = TourAnswerForm(request.POST)
    if answer not in done:
        raise Http404
    if answer != BookTour.SUGGESTED:
        form.fields.pop('starts_at')
    if not form.is_valid():
        messages.error(request, first_error(form))
    elif answer == BookTour.SUGGESTED and not form.cleaned_data['starts_at']:
        messages.error(request, 'Pick the new day and time.')
    else:
        attempt(request, done[answer], actions.answer_tour, tour, answer, form.cleaned_data['reply'], form.cleaned_data.get('starts_at'))
    return redirect('workspace:tours')


@workspace
def bookings(request, profile):
    everything = list(bookings_of(profile))
    return page(
        request, 'workspace_bookings.html', profile, 'bookings',
        waiting=[item for item in everything if item.status == Reservation.REQUESTED],
        booked=[item for item in everything if item.status == Reservation.ACCEPTED],
        old=[item for item in everything if item.status in (Reservation.DECLINED, Reservation.CANCELLED)][:30])


@workspace
@require_POST
def booking_answer(request, profile, id):
    reservation = get_object_or_404(bookings_of(profile), id=id)
    answer, reply = request.POST.get('answer'), request.POST.get('reply', '').strip()[:500]
    if answer == 'accept':
        attempt(request, 'It is booked. The property no longer shows on the site.', actions.answer_booking, reservation, True, reply)
    elif answer == 'decline':
        attempt(request, 'The booking is declined. We told the customer.', actions.answer_booking, reservation, False, reply)
    elif answer == 'end':
        attempt(request, 'The booking has ended. The property is on the site again.', actions.cancel_booking, reservation, by_manager=True)
    else:
        raise Http404
    return redirect('workspace:bookings')


# ---------- Properties ----------
def with_hire(items, profile):
    """Says for each property who manages it and which request to an agent is open."""
    for item in items:
        item.managed = item.agent_id == profile.agent_id
        item.hire = next((hire for hire in item.hires.all() if hire.status in (AgentHire.REQUESTED, AgentHire.ACCEPTED)), None)
    return items


@workspace
def properties(request, profile):
    buildings = mine(Building, profile).order_by('building_name').prefetch_related('hires__agent', 'room_set')
    listings = mine(Listing, profile).prefetch_related('hires__agent')
    return page(
        request, 'properties.html', profile, 'properties',
        buildings=with_hire(buildings, profile), listings=with_hire(listings, profile), categories=Listing.CATEGORIES)


def property_form(request, profile, form, title, done, back='workspace:properties'):
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, done)
        return redirect(back)
    return page(request, 'property_form.html', profile, 'properties', form=form, title=title)


NEW = 'Saved. Our team checks it before it shows on the site.'
CHANGED = 'Your changes are saved.'


def own(profile):
    """Who a new property belongs to. An agent lists for others, so there it stays empty."""
    return None if profile.user.role == User.AGENT else profile


@workspace
def listing_new(request, profile, category):
    if category not in dict(Listing.CATEGORIES):
        raise Http404
    listing = Listing(category=category, agent=profile, owned_by=own(profile))
    form = ListingForm(request.POST or None, request.FILES or None, instance=listing)
    return property_form(request, profile, form, f'Add: {listing.get_category_display().lower()}', NEW)


@workspace
def listing_edit(request, profile, id):
    listing = get_object_or_404(Listing, id=id, agent=profile)
    form = ListingForm(request.POST or None, request.FILES or None, instance=listing)
    return property_form(request, profile, form, 'Change this listing', CHANGED)


@workspace
def building_new(request, profile):
    building = Building(agent=profile, owned_by=own(profile))
    initial = {'owner': profile.company or profile.agent_name} if own(profile) else {}
    form = BuildingForm(request.POST or None, request.FILES or None, instance=building, initial=initial)
    return property_form(request, profile, form, 'Add a building with houses for rent', NEW + ' Add its rooms next.')


@workspace
def building_edit(request, profile, id):
    building = get_object_or_404(Building, id=id, agent=profile)
    form = BuildingForm(request.POST or None, request.FILES or None, instance=building)
    return property_form(request, profile, form, 'Change this building', CHANGED)


@workspace
def room_new(request, profile, building_id):
    building = get_object_or_404(Building, id=building_id, agent=profile)
    form = RoomForm(request.POST or None, request.FILES or None, instance=Room(building=building))
    return property_form(request, profile, form, f'Add a room in {building}', NEW)


@workspace
def room_edit(request, profile, id):
    room = get_object_or_404(Room, id=id, building__agent=profile)
    form = RoomForm(request.POST or None, request.FILES or None, instance=room)
    return property_form(request, profile, form, f'Change {room} in {room.building}', CHANGED)


@workspace
@require_POST
def availability(request, profile, kind, id):
    """Takes a property off the site, or puts it back."""
    if kind == 'room':
        item = get_object_or_404(Room, id=id, building__agent=profile)
    else:
        item = get_object_or_404(Listing, id=id, agent=profile)
    available = request.POST.get('available') == 'yes'
    if available and item.reservations.filter(status=Reservation.ACCEPTED).exists():
        messages.error(request, 'A customer has booked this one. End the booking first.')
    else:
        item.set_available(available)
        messages.success(request, 'It is available again.' if available else 'It is marked as taken and no longer shows on the site.')
    return redirect('workspace:properties')


# ---------- Hiring an agent ----------
@workspace
def hires(request, profile):
    return page(
        request, 'hires.html', profile, 'hires',
        received=profile.hires_received.select_related('owner__user', 'building', 'listing'),
        made=profile.hires_made.select_related('agent__user', 'building', 'listing'))


@workspace
def hire_new(request, profile, kind, id):
    item = get_object_or_404({'building': Building, 'listing': Listing}.get(kind, Listing), id=id, agent=profile, owned_by=profile)
    agents = Agent.objects.filter(approved=True, user__role=User.AGENT).exclude(pk=profile.pk).order_by('agent_name')
    form = HireForm(request.POST or None, agents=agents)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        attempt(request, f'We asked {data["agent"].agent_name}. The property stays with you until they accept.',
                actions.hire_agent, profile, data['agent'], item, data['commission'], data['message'])
        return redirect('workspace:hires')
    return page(request, 'hire_new.html', profile, 'properties', item=item, form=form)


@workspace
@require_POST
def hire_answer(request, profile, id):
    hire = get_object_or_404(AgentHire, Q(owner=profile) | Q(agent=profile), id=id)
    answer, reply = request.POST.get('answer'), request.POST.get('reply', '').strip()[:500]
    if answer == 'end':
        attempt(request, 'The arrangement has ended.', actions.end_hire, hire, profile)
    elif answer in ('accept', 'decline') and hire.agent == profile:
        done = f'You now manage {hire.item}.' if answer == 'accept' else 'You declined. We told the owner.'
        attempt(request, done, actions.answer_hire, hire, answer == 'accept', reply)
    else:
        raise Http404
    return redirect('workspace:hires')
