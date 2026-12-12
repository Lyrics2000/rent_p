import logging
from smtplib import SMTPException

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout, views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.sites.shortcuts import get_current_site
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import url_has_allowed_host_and_scheme, urlsafe_base64_decode, urlsafe_base64_encode

from homepage.common.SendEmailThread import SendEmailThread
from .forms import ForgotPasswordForm, SettingsForm, SignInForm, SignUpForm
from .limits import MINUTES_15, client_ip, forget, too_many
from .models import User
from .token import account_activation_token

logger = logging.getLogger(__name__)
PASSWORD_LOGIN = 'django.contrib.auth.backends.ModelBackend'


def next_page(request):
    """Where to go after signing in. Only pages of this site."""
    target = request.POST.get('next') or request.GET.get('next') or ''
    if url_has_allowed_host_and_scheme(target, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return target
    return ''


def home_of(user):
    return reverse('homepage:homepage') if user.role == User.CUSTOMER else reverse('workspace:overview')


def logout_user(request):
    logout(request)
    return redirect("/")


def send_confirmation(request, user):
    path = reverse('account:activate', kwargs={
        'uidb64': urlsafe_base64_encode(force_bytes(user.pk)),
        'token': account_activation_token.make_token(user),
    })
    link = request.build_absolute_uri(path)
    message = render_to_string('activate_account.html', {'user': user, 'link': link})
    SendEmailThread(email=user.email, message=message, subject='Confirm your Rentobay account').start()
    if settings.DEBUG:
        # So sign up can be tried on a computer without working email
        logger.warning('Confirmation link for a new account: %s', link)


def index(request):
    """Sign in."""
    if request.user.is_authenticated:
        return redirect(next_page(request) or home_of(request.user))

    form = SignInForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        email, password = form.cleaned_data['email'], form.cleaned_data['password']
        who = f'{email}:{client_ip(request)}'
        if too_many('sign-in', who, 10, MINUTES_15) or too_many('sign-in', client_ip(request), 100, MINUTES_15):
            form.add_error(None, 'Too many tries. Wait 15 minutes, or reset your password.')
            return render(request, 'signin.html', {
                'form': form, 'next': next_page(request), 'facebook': bool(settings.SOCIAL_AUTH_FACEBOOK_KEY)}, status=429)
        account = User.objects.filter(email__iexact=email).first()
        user = authenticate(request, username=account.email if account else email, password=password)
        if user is not None:
            forget('sign-in', who)
            login(request, user)
            return redirect(next_page(request) or home_of(user))
        if account and not account.is_active and not account.email_confirmed_at and account.check_password(password):
            send_confirmation(request, account)
            return render(request, 'send_email_user.html', {'email': account.email})
        form.add_error(None, 'The email or the password is not right.')
    return render(request, 'signin.html', {
        'form': form, 'next': next_page(request), 'facebook': bool(settings.SOCIAL_AUTH_FACEBOOK_KEY)})


def signup(request):
    if request.user.is_authenticated:
        return redirect('account:settings')
    role = request.GET.get('as')
    form = SignUpForm(request.POST or None, initial={'role': role if role in dict(User.ROLES) else User.CUSTOMER})
    if request.method == 'POST' and form.is_valid():
        if too_many('sign-up', client_ip(request), 20):
            return render(request, 'too_many.html', status=429)
        user = form.save()
        send_confirmation(request, user)
        return render(request, 'send_email_user.html', {'email': user.email})
    return render(request, 'signup.html', {
        'form': form, 'roles': ROLE_CARDS, 'role': form['role'].value(), 'facebook': bool(settings.SOCIAL_AUTH_FACEBOOK_KEY)})


ROLE_CARDS = [
    {'value': User.CUSTOMER, 'icon': 'fa-search', 'title': 'Customer', 'text': 'I want to rent or buy'},
    {'value': User.AGENT, 'icon': 'fa-user-tie', 'title': 'Agent', 'text': 'I list for other people'},
    {'value': User.OWNER, 'icon': 'fa-key', 'title': 'Property owner', 'text': 'I list what I own'},
    {'value': User.DEVELOPER, 'icon': 'fa-city', 'title': 'Developer', 'text': 'I build and sell homes'},
]


def confirm(user):
    user.is_active = True
    user.email_confirmed_at = timezone.now()
    user.save()
    if user.role != User.CUSTOMER:
        user.open_profile()


def activate_account(request, uidb64, token):
    try:
        user = User.objects.get(pk=urlsafe_base64_decode(uidb64).decode())
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None
    if user is None or user.email_confirmed_at or not account_activation_token.check_token(user, token):
        return render(request, 'invalid_link.html', status=400)

    confirm(user)
    login(request, user, backend=PASSWORD_LOGIN)
    return render(request, 'your_account_activated.html', {'home': home_of(user)})


@login_required
def account_settings(request):
    form = SettingsForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Your details are saved.')
        return redirect('account:settings')
    return render(request, 'account_settings.html', {'form': form})


def terms(request):
    return render(request, 'terms.html')


def privacy(request):
    return render(request, 'privacy.html')


class ForgotPassword(auth_views.PasswordResetView):
    form_class = ForgotPasswordForm
    template_name = 'forgot_password.html'
    email_template_name = 'reset_password_email.html'
    subject_template_name = 'reset_password_subject.txt'
    success_url = reverse_lazy('account:forgot_password_sent')

    def form_valid(self, form):
        if too_many('reset', form.cleaned_data['email'], 5) or too_many('reset', client_ip(self.request), 30):
            return render(self.request, 'too_many.html', status=429)
        try:
            return super().form_valid(form)
        except (OSError, SMTPException) as error:
            logger.warning('Password email not sent: %s', error)
            form.add_error(None, 'The email could not be sent right now. Please try again later.')
            return self.form_invalid(form)


class ResetPassword(auth_views.PasswordResetConfirmView):
    template_name = 'password_reset.html'
    success_url = reverse_lazy('account:sign_in')

    def form_valid(self, form):
        response = super().form_valid(form)
        if not self.user.email_confirmed_at:  # opening the link from the email confirms the address
            confirm(self.user)
        messages.success(self.request, 'Your password is changed. Sign in with the new one.')
        return response
