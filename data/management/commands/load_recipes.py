"""Load the crafting bench's recipes: python manage.py load_recipes

Gem recipes are in data/recipes/gems.json, taken from 3kdb's
modules/crafting/data.tin (each gem: its levels, two jewels, a fragment and its
effect). Running it again updates recipes by name and replaces their
ingredients, so it's safe to re-run after the file changes.
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from data.models import Recipe, RecipeIngredient

HERE = Path(__file__).resolve().parents[2] / 'recipes'


class Command(BaseCommand):
    help = 'Load the crafting bench recipes from data/recipes/'

    def handle(self, *args, **options):
        gems = json.loads((HERE / 'gems.json').read_text(encoding='utf-8'))
        made = updated = 0
        with transaction.atomic():
            for gem in gems:
                recipe, created = Recipe.objects.update_or_create(
                    kind='gem', name=gem['gem'],
                    defaults={'min_level': gem['min'], 'max_level': gem['max'], 'effect': gem.get('effect', '')},
                )
                recipe.ingredients.all().delete()
                for n, name in enumerate(gem['jewels'] + ([gem['fragment']] if gem.get('fragment') else []), 1):
                    RecipeIngredient.objects.create(recipe=recipe, position=n, name=name, quantity=1)
                made += created
                updated += not created
        self.stdout.write(f'Gems: {made} added, {updated} updated')
