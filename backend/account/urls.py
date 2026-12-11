from django.urls import path
from django.views.generic import TemplateView

from .views import (
    ForgotPassword, ResetPassword, account_settings, activate_account, index, logout_user, privacy, signup, terms)

app_name = "account"

urlpatterns = [
    path('', index, name="sign_in"),
    path('signup/', signup, name="sign_up"),
    path('activate/<uidb64>/<token>/', activate_account, name='activate'),
    path('logout_user/', logout_user, name="logout"),
    path('settings/', account_settings, name="settings"),
    path('forgot_password/', ForgotPassword.as_view(), name="forgot_password"),
    path('forgot_password/sent/', TemplateView.as_view(template_name='forgot_password_sent.html'), name="forgot_password_sent"),
    path('reset/<uidb64>/<token>/', ResetPassword.as_view(), name='reset'),
    path('terms/', terms, name="terms"),
    path('privacy/', privacy, name="privacy"),
]
