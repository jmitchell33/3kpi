"""Recipes for the crafting bench: what to craft and what goes into it."""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('data', '0010_lore_fields'),
    ]

    operations = [
        migrations.CreateModel(
            name='Recipe',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('kind', models.CharField(max_length=30)),
                ('name', models.CharField(max_length=150)),
                ('min_level', models.IntegerField(blank=True, null=True)),
                ('max_level', models.IntegerField(blank=True, null=True)),
                ('effect', models.CharField(blank=True, max_length=100)),
                ('notes', models.TextField(blank=True)),
            ],
            options={
                'ordering': ['kind', 'min_level', 'name'],
                'constraints': [models.UniqueConstraint(fields=('kind', 'name'), name='one_recipe_per_kind_and_name')],
            },
        ),
        migrations.CreateModel(
            name='RecipeIngredient',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('position', models.PositiveIntegerField(default=0)),
                ('name', models.CharField(max_length=100)),
                ('component', models.CharField(max_length=100)),
                ('quantity', models.PositiveIntegerField(default=1)),
                ('recipe', models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name='ingredients', to='data.recipe')),
            ],
            options={
                'ordering': ['position'],
            },
        ),
    ]
