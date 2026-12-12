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
from bookings.forms import AcceptForm, TourAnswerForm
from bookings.models import AgentHire, Reservation
from bookings.views import first_error
from homepage.models import BookTour, Building, Listing, Room
from payment import billing, mpesa, sales
from payment.models import Bill, Product, RoomPayment
from payment.views import send_prompt
from trust import actions as trust
from trust.forms import DocumentForm, ReplyForm
from trust.models import Check

from insights import reports

from .forms import BuildingForm, HireForm, ListingForm, ReceivedForm, RoomForm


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
def numbers(request, profile):
    return page(
        request, 'numbers.html', profile, 'numbers',
        report=reports.report(profile, reports.period(request.GET.get('days'))), tiles=reports.for_role(profile))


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
        today=timezone.localdate(), waiting=[item for item in everything if item.status == Reservation.REQUESTED],
        booked=[item for item in everything if item.status == Reservation.ACCEPTED],
        old=[item for item in everything if item.status in (Reservation.DECLINED, Reservation.CANCELLED)][:30])


@workspace
@require_POST
def booking_answer(request, profile, id):
    reservation = get_object_or_404(bookings_of(profile), id=id)
    answer, reply = request.POST.get('answer'), request.POST.get('reply', '').strip()[:500]
    if answer == 'accept':
        form = AcceptForm(request.POST)
        if form.is_valid():
            data = form.cleaned_data
            attempt(request, 'It is booked. The property no longer shows on the site.', actions.answer_booking, reservation, True, reply,
                    data['starts_on'], data['price'], data['instalments'] or 1)
        else:
            messages.error(request, first_error(form))
    elif answer == 'bills':
        form = AcceptForm(request.POST)
        if reservation.status != Reservation.ACCEPTED or reservation.starts_on:
            messages.error(request, 'This booking already has bills.')
        elif form.is_valid():
            data = form.cleaned_data
            billing.start_bills(reservation, data['starts_on'] or timezone.localdate(),
                                data['price'] or reservation.item.asking_price, data['instalments'] or 1, with_deposit=False)
            messages.success(request, 'The bills are made. We remind the customer before each one is due.')
        else:
            messages.error(request, first_error(form))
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


def no_room_left(request, profile):
    """Sends people whose plan is full to the plans."""
    try:
        sales.check_limit(profile)
    except NotPossible as problem:
        messages.error(request, str(problem))
        return redirect('workspace:plans')


def own(profile):
    """Who a new property belongs to. An agent lists for others, so there it stays empty."""
    return None if profile.user.role == User.AGENT else profile


@workspace
def listing_new(request, profile, category):
    if category not in dict(Listing.CATEGORIES):
        raise Http404
    full = no_room_left(request, profile)
    if full:
        return full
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
    full = no_room_left(request, profile)
    if full:
        return full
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


# ---------- Money ----------
@workspace
def payments(request, profile):
    """Who has to pay what, what came in, and what Rentobay still has to send on."""
    bills = list(billing.open_bills().filter(
        Q(reservation__room__building__agent=profile) | Q(reservation__listing__agent=profile)))
    received = RoomPayment.objects.filter(manager=profile, status=RoomPayment.PAID).select_related(
        'user', 'payout', 'room__building__l_name', 'listing__l_name')
    held = billing.owed_to(profile)
    return page(
        request, 'workspace_payments.html', profile, 'payments',
        late=[bill for bill in bills if bill.days_late > 0], coming=[bill for bill in bills if bill.days_late <= 0][:40],
        late_total=sum(bill.left for bill in bills if bill.days_late > 0),
        month_total=sum(row.amount for row in received.filter(paid_on__gte=timezone.localtime().replace(day=1, hour=0, minute=0, second=0, microsecond=0))),
        held_total=sum(row.amount for row in held), received=received[:30], payouts=profile.payouts.all()[:12],
        today=timezone.localdate(), methods=RoomPayment.METHODS)


@workspace
@require_POST
def bill_answer(request, profile, id):
    """The manager got the money outside the site, or lets the customer off."""
    bill = get_object_or_404(
        Bill, Q(reservation__room__building__agent=profile) | Q(reservation__listing__agent=profile), id=id)
    if request.POST.get('answer') == 'waive':
        if bill.is_open:
            bill.waived_at = timezone.now()
            bill.save(update_fields=['waived_at', 'updated_at'])
        messages.success(request, 'The bill is closed. The customer does not have to pay it.')
        return redirect('workspace:payments')
    form = ReceivedForm(request.POST)
    if form.is_valid():
        data = form.cleaned_data
        attempt(request, 'The payment is saved, and the customer got a receipt.', billing.record_payment,
                bill, profile, data['amount'], data['method'], data['receipt'])
    else:
        messages.error(request, first_error(form))
    return redirect('workspace:payments')


@workspace
def plans(request, profile):
    order = sales.paid_plan(profile)
    in_plan = sales.featured_of(profile)
    products = Product.objects.filter(active=True)
    can_feature = [
        {'item': item, 'kind': kind, 'in_plan': item in in_plan}
        for kind, items in (('room', sales.rooms_of(profile).filter(approved=True, paid=False).select_related('building__l_name')),
                            ('listing', Listing.objects.filter(agent=profile, approved=True, taken=False).select_related('l_name')))
        for item in items]
    return page(
        request, 'plans.html', profile, 'plans', order=order, plan=sales.plan_of(profile), live=sales.live_count(profile),
        plans=[product for product in products if product.kind == Product.PLAN],
        boosts=[product for product in products if product.kind == Product.FEATURED],
        places_left=(order.product.featured_places if order else 0) - len(in_plan),
        properties=can_feature, orders=profile.orders.exclude(paid_at=None).select_related('product', 'room__building', 'listing')[:20],
        phone=profile.user.phone or profile.mobile_number, can_pay=mpesa.enabled())


def own_property(profile, key):
    """The property behind a card key such as room-12, when this profile manages it."""
    kind, _, number = key.partition('-')
    if not number.isdigit():
        return None
    if kind == 'room':
        return sales.rooms_of(profile).filter(id=number, approved=True, paid=False).first()
    return Listing.objects.filter(agent=profile, id=number, approved=True, taken=False).first()


@workspace
@require_POST
def plan_buy(request, profile, id):
    product = get_object_or_404(Product, id=id, active=True)
    item = own_property(profile, request.POST.get('property', '')) if product.kind == Product.FEATURED else None
    return send_prompt(
        request, sales.plans_url(), lambda: sales.buy(profile, product, request.POST.get('phone', ''), item))


@workspace
@require_POST
def feature(request, profile):
    item = own_property(profile, request.POST.get('property', ''))
    if item is None:
        raise Http404
    attempt(request, 'Your featured places are changed.', sales.use_place, profile, item)
    return redirect('workspace:plans')


# ---------- Trust ----------
@workspace
def verification(request, profile):
    """Sends an ID, a licence or a title deed to staff, and shows what they said."""
    owned = [*mine(Listing, profile).exclude(category=Listing.COMMERCIAL, offer=Listing.RENT), *mine(Building, profile)]
    properties = {f'{"building" if isinstance(item, Building) else "listing"}-{item.id}': item for item in owned}
    if request.method == 'POST':
        kind, item = request.POST.get('kind'), properties.get(request.POST.get('property', ''))
        form = DocumentForm(request.POST, request.FILES)
        if kind not in dict(Check.KINDS) or (kind == Check.TITLE) != (item is not None):
            messages.error(request, 'Pick the property the title deed is for.')
        elif not form.is_valid():
            messages.error(request, first_error(form))
        else:
            attempt(request, 'We have your document. We usually check it within two working days.',
                    trust.send_document, profile, kind, form.cleaned_data['document'], item)
        return redirect('workspace:verification')
    checks = list(profile.checks.select_related('listing', 'building'))
    last = lambda kind, item=None: next((check for check in checks if check.kind == kind and check.item == item), None)
    return page(
        request, 'verification.html', profile, 'verification',
        needed=[{'kind': kind, 'label': dict(Check.KINDS)[kind], 'check': last(kind)} for kind in trust.needed_kinds(profile)],
        properties=[{'key': key, 'item': item, 'check': last(Check.TITLE, item)} for key, item in properties.items()])


@workspace
def reviews(request, profile):
    return page(
        request, 'workspace_reviews.html', profile, 'reviews',
        reviews=profile.reviews.filter(hidden=False).select_related('user', 'room__building', 'listing'),
        rating=trust.stars(profile.reviews.filter(hidden=False), 'agent_stars'))


@workspace
@require_POST
def review_reply(request, profile, id):
    form = ReplyForm(request.POST, instance=get_object_or_404(profile.reviews, id=id, hidden=False))
    if form.is_valid():
        form.save()
        messages.success(request, 'Your answer shows under the review.')
    else:
        messages.error(request, first_error(form))
    return redirect('workspace:reviews')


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
