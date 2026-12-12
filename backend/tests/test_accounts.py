import re

from django.core import mail
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.models import F

from account.models import User

from .base import PASSWORD, SiteTest, picture

NEW = {
    'role': 'owner', 'name': 'New Owner', 'email': 'New.Owner@Test.local', 'phone': '0712345678', 'country': 'UG',
    'password': 'correct-horse-9', 'terms': 'on', 'newsletter': 'on'}


def link_in(message):
    return re.search(r'https?://testserver(/\S+)', message.body).group(1)


class AccountTest(SiteTest):
    def errors(self, **changes):
        return self.client.post('/auth/signup/', {**NEW, **changes}).context['form'].errors

    def sign_up(self):
        self.client.post('/auth/signup/', {**NEW, 'is_staff': '1', 'is_superuser': 'on'})
        return User.objects.get(name='New Owner')

    def sign_in(self, email, password, **more):
        return self.as_().post('/auth/', {'email': email, 'password': password, **more})

    def test_sign_up_checks(self):
        for name in ('name', 'phone', 'country', 'terms', 'email'):
            self.assertIn(name, self.errors(**{name: ''}))
        self.assertIn('password', self.errors(password='12345678'))
        self.assertIn('role', self.errors(role='admin'))
        self.assertIn('email', self.errors(email='DEMO@example.com'))

    def test_sign_up_confirm_and_sign_in(self):
        user = self.sign_up()
        self.assertEqual(
            (user.is_active, user.role, user.country, user.newsletter, user.is_staff, user.is_superuser),
            (False, 'owner', 'UG', True, False, False))
        self.assertTrue(user.terms_accepted_at and user.terms_version)
        self.assertContains(self.sign_in(user.email, NEW['password']), 'Check your email')
        self.assertContains(self.sign_in(user.email, 'wrong'), 'not right')

        link = link_in(mail.outbox[0])
        self.assertContains(self.client.get(link), 'ready')
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertFalse(user.agent_profile.approved)
        self.assertEqual(self.as_().get(link).status_code, 400)
        self.assertEqual(self.sign_in('new.owner@TEST.local', NEW['password'], next='/tours/').url, '/tours/')
        self.assertEqual(self.sign_in(user.email, NEW['password'], next='https://evil.example/').url, '/workspace/')

    def test_closed_account_stays_closed(self):
        User.objects.filter(id=self.owner.id).update(is_active=False)
        self.assertContains(self.sign_in(self.owner.email, PASSWORD), 'not right')
        self.client.post('/auth/forgot_password/', {'email': self.owner.email})
        self.assertEqual(mail.outbox, [])

    def reset(self, user, password='another-horse-9'):
        mail.outbox.clear()
        self.client.post('/auth/forgot_password/', {'email': user.email})
        page = self.client.get(link_in(mail.outbox[0]), follow=True)
        self.assertContains(page, 'Set a new')
        return self.client.post(page.redirect_chain[-1][0], {'new_password1': password, 'new_password2': password})

    def test_password_reset(self):
        self.assertEqual(self.reset(self.owner).status_code, 302)
        self.assertEqual(self.sign_in(self.owner.email, 'another-horse-9').status_code, 302)
        mail.outbox.clear()
        self.client.post('/auth/forgot_password/', {'email': 'nobody@test.local'})
        self.assertEqual(mail.outbox, [])

    def test_password_reset_also_opens_an_unconfirmed_account(self):
        user = self.sign_up()
        self.reset(user)
        user.refresh_from_db()
        self.assertTrue(user.is_active and user.email_confirmed_at and user.agent_profile)
        self.assertEqual(self.sign_in(user.email, 'another-horse-9').status_code, 302)

    def test_accounts_the_old_reset_locked(self):
        User.objects.filter(id=self.visitor.id).update(is_active=False, email_confirmed_at=F('date_joined'))
        migration = MigrationExecutor(connection).loader.get_migration('account', '0004_unlock_old_accounts')
        migration.operations[0].code(MigrationExecutor(connection).loader.project_state().apps, None)
        self.assertContains(self.sign_in(self.visitor.email, PASSWORD), 'Check your email')
        self.reset(self.visitor)
        self.assertEqual(self.sign_in(self.visitor.email, 'another-horse-9').status_code, 302)

    def test_guessing_is_slowed_down(self):
        for _ in range(10):
            self.assertEqual(self.sign_in(self.owner.email, 'wrong').status_code, 200)
        self.assertEqual(self.sign_in(self.owner.email, PASSWORD).status_code, 429)
        self.assertEqual(self.sign_in(self.visitor.email, PASSWORD).status_code, 302)

    def test_reset_emails_are_limited(self):
        for _ in range(8):
            self.client.post('/auth/forgot_password/', {'email': self.owner.email})
        self.assertEqual(len(mail.outbox), 5)

    def test_customer_starts_listing(self):
        browser, data = self.as_(self.visitor), {'role': 'agent', 'name': 'V', 'phone': '0711111111'}
        self.assertEqual(browser.post('/workspace/start/', data).status_code, 200)
        self.assertEqual(browser.post('/workspace/start/', {**data, 'terms': 'on'}).status_code, 302)
        self.visitor.refresh_from_db()
        self.assertEqual(self.visitor.role, 'agent')
        browser.post('/workspace/profile/', {
            'agent_name': 'V', 'mobile_number': '0711111111', 'email': 'v@test.local', 'approved': 'on', 'agent_profile_picture': picture()})
        self.assertFalse(User.objects.get(id=self.visitor.id).agent_profile.approved)

    def test_agents_page(self):
        page = self.client.get('/agents/')
        self.assertContains(page, 'Zawadi')
        self.assertNotContains(page, 'Samuel')  # a private owner
        self.assertNotContains(page, 'Grace')  # not approved
