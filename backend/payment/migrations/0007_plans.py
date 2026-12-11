from django.db import migrations

# A first set of prices. Change them in the admin, under Payment > Products
PRODUCTS = [
    dict(kind='plan', name='Free', price=0, property_limit=5, featured_places=0, summary='To get started, or for an owner with a few houses.'),
    dict(kind='plan', name='Pro', price=2500, property_limit=40, featured_places=3, summary='For agents with a growing list of properties.'),
    dict(kind='plan', name='Business', price=10000, property_limit=None, featured_places=10, summary='For agencies and developers with many units.'),
    dict(kind='featured', name='Featured for 7 days', price=500, days=7),
    dict(kind='featured', name='Featured for 30 days', price=1500, days=30),
]


def add(apps, schema_editor):
    Product = apps.get_model('payment', 'Product')
    for row in PRODUCTS:
        Product.objects.get_or_create(kind=row['kind'], name=row['name'], defaults=row)


class Migration(migrations.Migration):

    dependencies = [('payment', '0006_money')]

    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
