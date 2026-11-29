"""Special melee defense becomes a % (lore's SMD: line, +5.0% is 5.0), not a yes/no.

Postgres can't turn a true/false column into a number, so the old column goes and a new,
empty one takes its place. A yes doesn't say how much, so stored items get their % when
they're posted again with lore (apiPostEq does it).

SMD also stops being part of what makes an item that item (only a bard's lore shows it),
so stored items get their fingerprint worked out again, as in migration 0007.
"""
from django.db import migrations, models

from data.models import item_fingerprint


def refingerprint(apps, schema_editor):
    Item = apps.get_model('data', 'Item')
    seen = set()
    for item in Item.objects.order_by('id'):
        key = item_fingerprint(item)
        item.fingerprint = None if key in seen else key
        seen.add(key)
        item.save(update_fields=['fingerprint'])


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0008_very_heavy'),
    ]

    operations = [
        migrations.RemoveField(model_name='item', name='smd'),
        migrations.AddField(
            model_name='item',
            name='smd',
            field=models.DecimalField(blank=True, decimal_places=1, max_digits=5, null=True),
        ),
        migrations.RunPython(refingerprint, migrations.RunPython.noop),
    ]
