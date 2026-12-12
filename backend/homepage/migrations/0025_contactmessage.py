from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [('homepage', '0024_tours_and_booking_rules')]

    operations = [
        migrations.CreateModel(
            name='ContactMessage',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('name', models.CharField(max_length=100)),
                ('email', models.EmailField(max_length=254)),
                ('phone', models.CharField(blank=True, max_length=20)),
                ('message', models.TextField(max_length=3000)),
                ('answered', models.BooleanField(default=False)),
            ],
            options={'ordering': ['answered', '-id']},
        ),
    ]
