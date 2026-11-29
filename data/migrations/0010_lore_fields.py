"""Lore's quality notes and enhancements become fields of their own (hit bonus, AC total,
value, durability, the tiers, enchanted and the rest), so items can be filtered by them.

Stored items already have their lore, so the new fields are filled in from it here.

Stat bonuses now come from lore, so like the rest of lore they stop being part of what
makes an item that item. Stored items get their fingerprint worked out again.
"""

from django.db import migrations, models

from data.item_parse import lore_fields
from data.models import item_fingerprint


def fill_from_lore(apps, schema_editor):
    Item = apps.get_model('data', 'Item')
    for item in Item.objects.exclude(lore={}):
        fields = lore_fields(item.lore)
        for name, value in fields.items():
            setattr(item, name, value)
        if fields:
            item.save(update_fields=list(fields))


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
        ('data', '0009_smd_percent'),
    ]

    operations = [
        migrations.AddField(
            model_name='item',
            name='ac_slot_max',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='item',
            name='ac_total',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='item',
            name='cannot_duplicate',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='compared_tier',
            field=models.CharField(blank=True, max_length=50),
        ),
        migrations.AddField(
            model_name='item',
            name='composition',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='item',
            name='crafted',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='durability_pct',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='item',
            name='durability_tier',
            field=models.CharField(blank=True, max_length=50),
        ),
        migrations.AddField(
            model_name='item',
            name='enchanted',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='gemchant',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='item',
            name='hit_bonus',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='item',
            name='mod',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='item',
            name='on_wear',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='on_wield',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='protection_tier',
            field=models.CharField(blank=True, max_length=50),
        ),
        migrations.AddField(
            model_name='item',
            name='reactive',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='skill_adj',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='item',
            name='smd_tier',
            field=models.CharField(blank=True, max_length=50),
        ),
        migrations.AddField(
            model_name='item',
            name='special_attacks',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='stat_adj',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='item',
            name='sustained',
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name='item',
            name='value_coins',
            field=models.BigIntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='item',
            name='value_tier',
            field=models.CharField(blank=True, max_length=50),
        ),
        migrations.AddField(
            model_name='item',
            name='wc_total',
            field=models.IntegerField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='item',
            name='weapon_tier',
            field=models.CharField(blank=True, max_length=50),
        ),
        migrations.RunPython(fill_from_lore, migrations.RunPython.noop),
        migrations.RunPython(refingerprint, migrations.RunPython.noop),
    ]
