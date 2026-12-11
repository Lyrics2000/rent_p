from django.db import migrations, models


def unlock(apps, schema_editor):
    """The old password reset switched accounts off and could not switch them on again.

    Migration 0003 gave old accounts their sign up date as the day their email was confirmed. Those that are off
    count as not confirmed from now on, so their owners get back in with a link we email them.
    """
    apps.get_model('account', 'User').objects.filter(
        is_active=False, email_confirmed_at=models.F('date_joined')).update(email_confirmed_at=None)


class Migration(migrations.Migration):

    dependencies = [('account', '0003_roles_and_consent')]

    operations = [migrations.RunPython(unlock, migrations.RunPython.noop)]
