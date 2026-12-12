from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core import signing
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext
from django.views.decorators.cache import cache_control
from django.views.decorators.http import require_POST

from account.models import Agent
from homepage.models import Building, County
from homepage.property_search import CATEGORIES, category_of
from homepage.sentence import read_search
from payment.models import NotPossible

from . import alerts, areas
from .models import SavedSearch


# ---------- Alerts ----------
@login_required
def alerts_page(request):
    searches = request.user.searches.all()
    for search in searches:
        search.page = alerts.page_of(search)
    return render(request, 'alerts.html', {'searches': searches})


def alert_new(request):
    """Keeps the search while someone signs in first."""
    if request.method == 'POST':
        data, _ = read_search(request.POST)
        category = category_of(data)
        waiting = {'category': category, 'filters': alerts.clean(category, data)}
        if not request.user.is_authenticated:
            request.session['new_alert'] = waiting
            return redirect_to_login(reverse('growth:alert_new'))
    else:
        waiting = request.session.pop('new_alert', None)
        if not waiting or not request.user.is_authenticated:
            return redirect('growth:alerts')
    try:
        search = alerts.save(request.user, waiting['category'], waiting['filters'])
        messages.success(request, gettext('Alert saved. We tell you when something new fits: %(search)s.') % {'search': search})
    except NotPossible as problem:
        messages.error(request, str(problem))
    return redirect('growth:alerts')


@login_required
@require_POST
def alert_change(request, id):
    search = get_object_or_404(request.user.searches, id=id)
    if request.POST.get('action') == 'remove':
        search.delete()
        messages.success(request, 'Alert removed.')
    else:
        search.email = request.POST.get('email') == 'on'
        search.save(update_fields=['email'])
        messages.success(request, 'You get emails for this alert.' if search.email else 'This alert only shows on the site now.')
    return redirect('growth:alerts')


def alert_stop(request, token):
    """The link in the emails, which also works without signing in."""
    try:
        search = SavedSearch.objects.filter(id=signing.loads(token, salt='alert')).first()
    except signing.BadSignature:
        raise Http404
    if search and request.method == 'POST':
        search.delete()
        search = None
    return render(request, 'alert_stop.html', {'search': search})


# ---------- Counties and neighbourhoods ----------
def areas_page(request):
    return render(request, 'areas.html', {'counties': list(areas.open_areas().items())})


def area_page(request, county, area=None):
    found = next((item for item in County.objects.all() if item.slug == county), None)
    if found is None:
        raise Http404
    open_areas = next((group for other, group in areas.open_areas().items() if other.id == found.id), [])
    here = area and next((item for item in found.maplocations_set.all() if slugify(item.area_name) == area), None)
    if area and not here:
        raise Http404
    place = f'{county}/{area}' if area else county
    sections = areas.sections_of(place)
    return render(request, 'area.html', {
        'county': found, 'area': here, 'place': place, 'name': here.area_name if here else found.name,
        'sections': sections, 'total': sum(section['count'] for section in sections),
        'rents': areas.rents_of(next((section['rooms'] for section in sections if section['slug'] == 'rent'), [])),
        'others': [item for item in open_areas if not here or item.id != here.id]})


# ---------- For search engines ----------
def sitemap(request):
    pages = [(reverse(name), None) for name in (
        'homepage:homepage', 'homepage:featured', 'homepage:agents', 'homepage:services', 'homepage:contact',
        'homepage:listing_listview', 'growth:areas', 'trust:safety')]
    pages += [(reverse('homepage:listings', args=[slug]), None) for slug in CATEGORIES if slug != 'rent']
    for county, group in areas.open_areas().items():
        pages.append((county.get_absolute_url(), None))
        pages += [(reverse('growth:area', args=item.place.split('/')), None) for item in group]
    pages += [(item.get_absolute_url(), item.updated_at) for item in Building.objects.filter(approved=True)[:5000]]
    pages += [(reverse('homepage:agent_detail', args=[id]), None) for id in Agent.objects.filter(approved=True).values_list('agent_id', flat=True)[:4000]]
    return render(request, 'sitemap.xml', {'pages': [*pages, *areas.newest()]}, content_type='application/xml')


def robots(request):
    private = ('admin', 'auth', 'workspace', 'payments', 'messages', 'notifications', 'alerts', 'bookings', 'tours', 'review', 'report', 'social-auth')
    lines = ['User-agent: *', *(f'Disallow: /{path}/' for path in private), '', f'Sitemap: {settings.SITE_URL}/sitemap.xml']
    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain')


# ---------- The app on a phone ----------
@cache_control(max_age=3600)
def manifest(request):
    def icon(name, size, purpose):
        return {'src': static(f'images/{name}.png'), 'sizes': f'{size}x{size}', 'type': 'image/png', 'purpose': purpose}

    return JsonResponse({
        'name': 'Rentobay', 'short_name': 'Rentobay', 'id': '/', 'start_url': '/', 'scope': '/', 'display': 'standalone',
        'description': 'Houses, land and commercial space in Kenya.', 'background_color': '#ffffff', 'theme_color': '#ffffff',
        'icons': [icon('app-192', 192, 'any'), icon('app-512', 512, 'any'), icon('app-maskable', 512, 'maskable')],
        'shortcuts': [
            {'name': 'Search on the map', 'url': reverse('homepage:map_search')},
            {'name': 'Messages', 'url': reverse('bookings:conversations')},
            {'name': 'Bills to pay', 'url': reverse('payment:bills')}],
    }, content_type='application/manifest+json')


@cache_control(no_cache=True)
def service_worker(request):
    """Served from the root of the site, because it only works for pages below its own address."""
    return render(request, 'sw.js', content_type='text/javascript')


def offline(request):
    return render(request, 'offline.html')
