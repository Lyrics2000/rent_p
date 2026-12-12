from django.contrib.admin.views.decorators import staff_member_required
from django.core.cache import cache
from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import counting, reports
from .models import DayCount


@csrf_exempt  # sent while the page closes, and it can only count a visitor once a day
@require_POST
def press(request):
    item = counting.find(request.POST.get('subject', ''))
    if item and request.POST.get('kind') in (DayCount.CALL, DayCount.SHARE):
        counting.count(request, request.POST['kind'], item)
    return HttpResponse(status=204)


@staff_member_required(login_url='account:sign_in')
def site_numbers(request):
    days = reports.period(request.GET.get('days'))
    return render(request, 'site_numbers.html', {'report': reports.report(None, days), 'site': reports.whole_site(days)})


@never_cache
def health(request):
    """For a service that checks from outside whether the site works."""
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        cache.set('health', 1, 10)
        fine = cache.get('health') == 1
    except Exception:
        fine = False
    return JsonResponse({'ok': fine}, status=200 if fine else 503)
