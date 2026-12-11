from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from account.limits import client_ip, too_many
from account.models import Agent
from homepage.models import Listing, Room
from payment.models import NotPossible

from . import actions
from .forms import ReportForm, ReviewForm
from .models import Check

MODELS = {'room': Room, 'listing': Listing}


@staff_member_required
def document(request, id):
    check = get_object_or_404(Check, id=id)
    if not check.document:
        raise Http404
    response = FileResponse(check.document.open(), as_attachment=False)
    response['X-Content-Type-Options'] = 'nosniff'
    response['Cache-Control'] = 'private, no-store'
    return response


@login_required
def review(request, kind, id):
    if kind not in MODELS:
        raise Http404
    item = get_object_or_404(MODELS[kind], id=id)
    if not actions.can_review(request.user, item):
        messages.error(request, 'You can review a property once, after you visited or booked it.')
        return redirect(item.get_absolute_url() if item.approved else 'bookings:tours')
    form = ReviewForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        data = form.cleaned_data
        try:
            actions.add_review(request.user, item, data['property_stars'], data['agent_stars'], data['text'])
            messages.success(request, 'Thank you. Your review helps the next person.')
        except NotPossible as problem:
            messages.error(request, str(problem))
        return redirect(item.get_absolute_url() if item.approved else 'bookings:tours')
    return render(request, 'review.html', {'item': item, 'form': form})


def report(request, kind, id):
    """Also without signing in, because a scam has to be easy to report."""
    if kind == 'agent':
        item = get_object_or_404(Agent, agent_id=id, approved=True)
        name, url = item.agent_name, None
    elif kind in MODELS:
        item = get_object_or_404(MODELS[kind], id=id, approved=True)
        name, url = actions.name_of(item), item.get_absolute_url()
    else:
        raise Http404
    user = request.user if request.user.is_authenticated else None
    form = ReportForm(request.POST or None, initial={'email': user.email} if user else None)
    if request.method == 'POST' and form.is_valid():
        if too_many('report', client_ip(request), 10):
            form.add_error(None, 'You have sent several reports already. Please try again in an hour.')
        else:
            data = form.cleaned_data
            actions.report(item, data['reason'], data['text'], user, data['email'])
            messages.success(request, 'Thank you. Our team looks at it, and takes it off the site if something is wrong.')
            return redirect(url or 'homepage:agents')
    return render(request, 'report.html', {'name': name, 'form': form, 'back': url})


def safety(request):
    return render(request, 'safety.html')
