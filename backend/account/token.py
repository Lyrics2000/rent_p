from django.contrib.auth.tokens import PasswordResetTokenGenerator


class TokenGenerator(PasswordResetTokenGenerator):
    """Links that confirm an email address. Once it is confirmed the link stops working, even if staff later disable the account."""
    def _make_hash_value(self, user, timestamp):
        return f'{user.pk}{timestamp}{user.is_active}{user.email_confirmed_at}{user.email}'


account_activation_token = TokenGenerator()
