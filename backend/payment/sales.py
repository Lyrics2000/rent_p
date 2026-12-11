"""Plans and featured places that agents, owners and developers buy."""
import datetime

from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from bookings.tell import name_of, tell_manager
from homepage.models import Listing, Room

from . import billing
from .models import NotPossible, Order, Product

MODELS = {'room': Room, 'listing': Listing}


def plans_url():
    return reverse('workspace:plans')


def paid_plan(profile):
    """The order of the plan that runs now, or None."""
    return profile.orders.filter(product__kind=Product.PLAN, ends_at__gt=timezone.now()).order_by('-paid_at').select_related('product').first()


def plan_of(profile):
    """The plan that counts now. Without a paid one that is the free plan, or None when there is no free plan."""
    order = paid_plan(profile)
    return order.product if order else Product.objects.filter(kind=Product.PLAN, price=0, active=True).first()


def rooms_of(profile):
    return Room.objects.filter(building__agent=profile)


def live_count(profile):
    """Properties on the site, or waiting for approval."""
    return rooms_of(profile).filter(paid=False).count() + Listing.objects.filter(agent=profile, taken=False).count()


def check_limit(profile):
    plan = plan_of(profile)
    if plan and plan.property_limit is not None and live_count(profile) >= plan.property_limit:
        raise NotPossible(
            f'The {plan.name} plan has room for {plan.property_limit} properties at a time. Pick a bigger plan to add more.')


def featured_of(profile):
    """The properties in the featured places that come with the plan."""
    order = paid_plan(profile)
    if order is None:
        return []
    return [*rooms_of(profile).filter(featured=True, featured_until=order.ends_at),
            *Listing.objects.filter(agent=profile, featured=True, featured_until=order.ends_at)]


def show_as_featured(item, until):
    item.featured, item.featured_until = True, until
    item.save(update_fields=['featured', 'featured_until', 'updated_at'])


@transaction.atomic
def use_place(profile, item):
    """Gives one of the featured places of the plan to a property, or takes it back."""
    profile.__class__.objects.select_for_update().get(pk=profile.pk)  # one at a time, so nobody gets an extra place
    order, mine = paid_plan(profile), featured_of(profile)
    if item in mine:
        item.featured, item.featured_until = False, None
        item.save(update_fields=['featured', 'featured_until', 'updated_at'])
        return
    if item.featured:
        raise NotPossible('This property is already featured.')
    if order is None or len(mine) >= order.product.featured_places:
        raise NotPossible('All featured places of your plan are in use.')
    show_as_featured(item, order.ends_at)


def buy(profile, product, phone, item=None):
    """Starts an order and sends the M-Pesa request for it."""
    if not product.active or not product.price:
        raise NotPossible('This is not for sale.')
    if product.kind == Product.FEATURED:
        if item is None:
            raise NotPossible('Pick the property to feature.')
        if item.featured and item.featured_until is None:
            raise NotPossible('This property is already featured.')
    target = {} if item is None else {'room': item} if isinstance(item, Room) else {'listing': item}
    order = Order.objects.create(profile=profile, product=product, amount=product.price, **target)
    return billing.ask_for_money(profile.user, phone, product.price, order=order)


def paid(order, receipt=''):
    """The money is in. What was bought starts now, or when the same thing that runs now ends."""
    order = Order.objects.select_for_update(of=['self']).get(id=order.id)
    now = timezone.now()
    product, item = order.product, order.item
    length = datetime.timedelta(days=product.days)
    if order.paid_at:  # two requests for one order both went through, so it lasts twice as long
        order.ends_at += length
    elif product.kind == Product.PLAN:
        running = paid_plan(order.profile)
        same = running and running.product_id == product.id
        order.ends_at = (running.ends_at if same else now) + length
        if running:
            # Featured places move on to the new plan, as far as it has them
            for place, held in enumerate(featured_of(order.profile)):
                held.featured = place < product.featured_places
                held.featured_until = order.ends_at if held.featured else None
                held.save(update_fields=['featured', 'featured_until', 'updated_at'])
    else:
        order.ends_at = max(now, (item and item.featured_until) or now) + length
    order.paid_at, order.receipt = order.paid_at or now, order.receipt or receipt
    order.save()
    if product.kind == Product.FEATURED and item:
        show_as_featured(item, order.ends_at)
    about = f' for {name_of(item)}' if item else ''
    text = f'{product.name}{about} is paid, KSh {order.amount:,}. It runs until {timezone.localtime(order.ends_at):%d %B %Y}.'
    transaction.on_commit(lambda: tell_manager(order.profile, 'Thank you for your order', text, plans_url(), 'fa-star'))


def end_old_places():
    """Runs every minute. Paid places end by themselves, and people hear three days before their plan does."""
    now = timezone.now()
    for model in MODELS.values():
        model.objects.filter(featured_until__lte=now).update(featured=False, featured_until=None)
    soon = Order.objects.filter(
        Q(product__kind=Product.PLAN), reminded=False, ends_at__gt=now, ends_at__lte=now + datetime.timedelta(days=3))
    for order in soon.select_related('product', 'profile__user'):
        if not Order.objects.filter(id=order.id, reminded=False).update(reminded=True):
            continue
        newest = paid_plan(order.profile)
        later = order.profile.orders.filter(product__kind=Product.PLAN, ends_at__gt=order.ends_at).exists()
        if newest and newest.id == order.id and not later:
            tell_manager(
                order.profile, 'Your plan ends soon',
                f'Your {order.product.name} plan ends on {timezone.localtime(order.ends_at):%d %B}. Renew it to keep your places.',
                plans_url(), 'fa-star')
