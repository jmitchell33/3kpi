"""Characters: score, guild score, stats, equipment and inventory, posted by 3kdb."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0005_components_open_list'),
    ]

    operations = [
        migrations.CreateModel(
            name='Character',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('name', models.CharField(max_length=64, unique=True)),
                ('level', models.IntegerField(blank=True, null=True)),
                ('level_title', models.CharField(blank=True, max_length=100)),
                ('guild', models.CharField(blank=True, max_length=100)),
                ('guild_level', models.CharField(blank=True, max_length=100)),
                ('status', models.CharField(blank=True, max_length=100)),
                ('age', models.CharField(blank=True, max_length=100)),
                ('explore', models.CharField(blank=True, max_length=50)),
                ('kills', models.IntegerField(blank=True, null=True)),
                ('deaths', models.IntegerField(blank=True, null=True)),
                ('circle', models.CharField(blank=True, max_length=50)),
                ('title', models.CharField(blank=True, max_length=255)),
                ('score_details', models.JSONField(blank=True, default=list)),
                ('score_updated', models.DateTimeField(blank=True, null=True)),
                ('guild_score', models.JSONField(blank=True, default=dict)),
                ('guild_score_updated', models.DateTimeField(blank=True, null=True)),
                ('strength', models.IntegerField(blank=True, null=True)),
                ('strength_real', models.IntegerField(blank=True, null=True)),
                ('dexterity', models.IntegerField(blank=True, null=True)),
                ('dexterity_real', models.IntegerField(blank=True, null=True)),
                ('wisdom', models.IntegerField(blank=True, null=True)),
                ('wisdom_real', models.IntegerField(blank=True, null=True)),
                ('intelligence', models.IntegerField(blank=True, null=True)),
                ('intelligence_real', models.IntegerField(blank=True, null=True)),
                ('constitution', models.IntegerField(blank=True, null=True)),
                ('constitution_real', models.IntegerField(blank=True, null=True)),
                ('charisma', models.IntegerField(blank=True, null=True)),
                ('charisma_real', models.IntegerField(blank=True, null=True)),
                ('max_hp', models.IntegerField(blank=True, null=True)),
                ('max_hp_real', models.IntegerField(blank=True, null=True)),
                ('max_sp', models.IntegerField(blank=True, null=True)),
                ('max_sp_real', models.IntegerField(blank=True, null=True)),
                ('stats_updated', models.DateTimeField(blank=True, null=True)),
                ('resistances', models.CharField(blank=True, max_length=255)),
                ('equipment_updated', models.DateTimeField(blank=True, null=True)),
                ('coins', models.BigIntegerField(blank=True, null=True)),
                ('encumbrance', models.CharField(blank=True, max_length=100)),
                ('inventory_updated', models.DateTimeField(blank=True, null=True)),
            ],
        ),
        migrations.CreateModel(
            name='CharacterEquipment',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('position', models.PositiveIntegerField()),
                ('slot', models.CharField(max_length=50)),
                ('item', models.CharField(max_length=255)),
                ('character', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='equipment', to='data.character')),
            ],
            options={
                'ordering': ['position'],
            },
        ),
        migrations.CreateModel(
            name='CharacterInventory',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('position', models.PositiveIntegerField()),
                ('quantity', models.PositiveIntegerField(default=1)),
                ('name', models.CharField(max_length=255)),
                ('kept', models.BooleanField(default=False)),
                ('state', models.CharField(blank=True, max_length=100)),
                ('character', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='inventory', to='data.character')),
            ],
            options={
                'verbose_name_plural': 'character inventory',
                'ordering': ['position'],
            },
        ),
    ]
