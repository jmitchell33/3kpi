"""One record per room, per monster and per item.

Rooms are keyed on roomID (the map vnum). Monsters and items get a fingerprint
(see data/models.py) of what makes them "the same one".

Existing rows get their fingerprint here before uniqueness is switched on. If two
rows already share a key, the oldest keeps it and the others are left without one
(NULL never clashes), so this can't fail on old duplicates. Clean those up in the
admin.
"""
from django.db import migrations, models

from data.models import item_fingerprint, monster_fingerprint


def fill_fingerprints(apps, schema_editor):
    Room = apps.get_model('data', 'Room')
    Monster = apps.get_model('data', 'Monster')
    Item = apps.get_model('data', 'Item')

    seen = set()
    for room in Room.objects.exclude(roomID=None).order_by('id'):
        if room.roomID in seen:
            room.roomID = None
            room.save(update_fields=['roomID'])
        else:
            seen.add(room.roomID)

    for model, fingerprint in ((Monster, monster_fingerprint), (Item, item_fingerprint)):
        seen = set()
        for row in model.objects.order_by('id'):
            key = fingerprint(row)
            row.fingerprint = None if key in seen else key
            seen.add(key)
            row.save(update_fields=['fingerprint'])


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='monster',
            name='fingerprint',
            field=models.CharField(blank=True, editable=False, max_length=64, null=True),
        ),
        migrations.AddField(
            model_name='item',
            name='fingerprint',
            field=models.CharField(blank=True, editable=False, max_length=64, null=True),
        ),
        migrations.RunPython(fill_fingerprints, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='monster',
            name='fingerprint',
            field=models.CharField(blank=True, editable=False, max_length=64, null=True, unique=True),
        ),
        migrations.AlterField(
            model_name='item',
            name='fingerprint',
            field=models.CharField(blank=True, editable=False, max_length=64, null=True, unique=True),
        ),
        migrations.AlterField(
            model_name='room',
            name='roomID',
            field=models.IntegerField(blank=True, null=True, unique=True),
        ),
    ]
