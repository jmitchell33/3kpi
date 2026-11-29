"""Load the crafting bench's recipes: python manage.py load_recipes

The recipes are in data/recipes/:
  gems.json        from 3kdb's modules/crafting/data.tin (each gem: its levels, two
                   jewels, a fragment and its effect)
  blacksmith.json  from the 3K wiki's Blacksmith Recipes - ALL page (each item: its
                   levels and [quantity, name] ingredients)

Running it again updates recipes by name and replaces their ingredients, so it's safe
to re-run after a file changes.
"""
import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from data.models import Recipe, RecipeIngredient

HERE = Path(__file__).resolve().parents[2] / 'recipes'


def gems():
    for gem in json.loads((HERE / 'gems.json').read_text(encoding='utf-8')):
        parts = gem['jewels'] + ([gem['fragment']] if gem.get('fragment') else [])
        yield gem['gem'], gem['min'], gem['max'], gem.get('effect', ''), [(1, p) for p in parts]


def blacksmith():
    for item in json.loads((HERE / 'blacksmith.json').read_text(encoding='utf-8')):
        yield item['name'], item['min'], item['max'], '', item['ingredients']


KINDS = {'gem': gems, 'blacksmith': blacksmith}


class Command(BaseCommand):
    help = 'Load the crafting bench recipes from data/recipes/'

    def handle(self, *args, **options):
        with transaction.atomic():
            for kind, read in KINDS.items():
                made = updated = 0
                for name, low, high, effect, parts in read():
                    recipe, created = Recipe.objects.update_or_create(
                        kind=kind, name=name,
                        defaults={'min_level': low, 'max_level': high, 'effect': effect},
                    )
                    recipe.ingredients.all().delete()
                    for n, (qty, part) in enumerate(parts, 1):
                        RecipeIngredient.objects.create(recipe=recipe, position=n, name=part, quantity=qty)
                    made += created
                    updated += not created
                self.stdout.write(f'{kind}: {made} added, {updated} updated')
