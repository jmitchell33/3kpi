"""Rooms each monster has been seen in (MonsterSighting).

Monsters already stored with a room get one sighting there, so nothing seen
before this is lost.
"""

import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


def sightings_from_known_rooms(apps, schema_editor):
    Monster = apps.get_model('data', 'Monster')
    MonsterSighting = apps.get_model('data', 'MonsterSighting')
    MonsterSighting.objects.bulk_create(
        [MonsterSighting(monster_id=m.id, room_id=m.parent_room_id) for m in Monster.objects.exclude(parent_room=None)],
        ignore_conflicts=True,
    )


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0002_dedupe_rooms_monsters_items'),
    ]

    operations = [
        migrations.CreateModel(
            name='MonsterSighting',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('times_seen', models.PositiveIntegerField(default=1)),
                ('most_at_once', models.PositiveIntegerField(default=1)),
                ('first_seen', models.DateTimeField(default=django.utils.timezone.now)),
                ('last_seen', models.DateTimeField(default=django.utils.timezone.now)),
                ('monster', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='sightings', to='data.monster')),
                ('room', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='monster_sightings', to='data.room')),
            ],
            options={
                'ordering': ['-times_seen', 'room__roomID'],
                'constraints': [models.UniqueConstraint(fields=('monster', 'room'), name='one_sighting_per_monster_and_room')],
            },
        ),
        migrations.RunPython(sightings_from_known_rooms, migrations.RunPython.noop),
    ]
