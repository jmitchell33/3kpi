"""Rooms already posted from the game count as seen: a step of its own, after 0019 adds the columns,
since Postgres won't add an index and update the same table in one transaction."""
from django.db import migrations
from django.db.models import Q
from django.utils import timezone


def seen_already(apps, schema_editor):
    """Rooms already posted from the game (monsters or items seen in them, or their nouns looked at) count as seen."""
    Room = apps.get_model('data', 'Room')
    Room.objects.filter(Q(monster_sightings__isnull=False) | Q(item_sightings__isnull=False)).update(last_seen=timezone.now())
    Room.objects.exclude(room_details={}).update(last_seen=timezone.now())


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0019_rooms_seen_and_visits'),
    ]

    operations = [
        migrations.RunPython(seen_already, migrations.RunPython.noop),
    ]
