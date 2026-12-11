from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from .statement import paid_properties


@login_required(login_url="account:sign_in")
def statement(request):
    """Every payment the signed in user made, grouped by property. ?property=<card key> shows one of them."""
    entries = paid_properties(request.user)
    chosen = request.GET.get('property','')
    shown = [entry for entry in entries if chosen in ('',entry['key'])]
    context = {
        'choices':entries,
        'chosen':chosen,
        'entries':shown,
        'total':sum(entry['total'] for entry in shown),
        'left':sum(entry['left'] for entry in shown),
        'last_paid':max((entry['last_paid'] for entry in shown if entry['last_paid']),default=None),
        'today':timezone.now()
    }
    return render(request,'statement.html',context)
