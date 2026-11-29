"""Items get what examine and a bard's lore show: weapon skill, level to use, balance,
condition, lore's type and value, and the rest of the lore.

Weapon skill, level and balance are now part of what makes an item that item (see
ITEM_IDENTITY_FIELDS), so stored items get their fingerprint worked out again. If two
come out the same, the oldest keeps it, as in migration 0002.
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
        ('data', '0006_characters'),
    ]

    operations = [
        migrations.AddField(
            model_name='item',
            name='condition',
            field=models.CharField(blank=True, max_length=50),
        ),
        migrations.AddField(
            model_name='item',
            name='exceptionally_balanced',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='kind',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name='item',
            name='level_required',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='item',
            name='lore',
            field=models.JSONField(blank=True, default=dict),
        ),
        migrations.AddField(
            model_name='item',
            name='value',
            field=models.CharField(blank=True, max_length=100),
        ),
        migrations.AddField(
            model_name='item',
            name='weapon_skill',
            field=models.CharField(blank=True, max_length=50),
        ),
        migrations.RunPython(refingerprint, migrations.RunPython.noop),
    ]
