from django.core.management import call_command
from django.db import migrations


def create_django_cache_table(apps, schema_editor):
    call_command(
        'createcachetable',
        'django_cache',
        database=schema_editor.connection.alias,
        verbosity=0,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('home', '0002_ipuser'),
    ]

    operations = [
        migrations.RunPython(create_django_cache_table, migrations.RunPython.noop),
    ]
