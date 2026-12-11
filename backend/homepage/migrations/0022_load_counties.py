from django.db import migrations

# In official county number order, 1 to 47
COUNTIES = [
    'Mombasa', 'Kwale', 'Kilifi', 'Tana River', 'Lamu', 'Taita-Taveta', 'Garissa', 'Wajir',
    'Mandera', 'Marsabit', 'Isiolo', 'Meru', 'Tharaka-Nithi', 'Embu', 'Kitui', 'Machakos',
    'Makueni', 'Nyandarua', 'Nyeri', 'Kirinyaga', "Murang'a", 'Kiambu', 'Turkana', 'West Pokot',
    'Samburu', 'Trans Nzoia', 'Uasin Gishu', 'Elgeyo-Marakwet', 'Nandi', 'Baringo', 'Laikipia',
    'Nakuru', 'Narok', 'Kajiado', 'Kericho', 'Bomet', 'Kakamega', 'Vihiga', 'Bungoma', 'Busia',
    'Siaya', 'Kisumu', 'Homa Bay', 'Migori', 'Kisii', 'Nyamira', 'Nairobi',
]


def load(apps, schema_editor):
    County = apps.get_model('homepage', 'County')
    County.objects.bulk_create([County(code=n, name=name) for n, name in enumerate(COUNTIES, 1)])


class Migration(migrations.Migration):

    dependencies = [
        ('homepage', '0021_county'),
    ]

    operations = [
        migrations.RunPython(load, migrations.RunPython.noop),
    ]
