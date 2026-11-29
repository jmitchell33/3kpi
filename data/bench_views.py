"""The crafting bench: pick a recipe and a quality, and see which characters' satchels hold
what it needs, so you don't have to check each character in the game.

/api/recipes/                 recipes, ?kind=gem, ?search=words (name or effect), ?level=40
/api/bench/<recipe id>/       ?quality=legendary (default), ?or_better=1 to count better ones too
"""
from rest_framework import serializers, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.generics import get_object_or_404

from . import models

# Best first. "Or better" for good counts legendary, superior and good
QUALITIES = ['legendary', 'superior', 'good', 'average', 'poor']

# Blacksmith recipes can call for "1 minor gem": any gem you've crafted of that tier. Those
# aren't satchel components, so the bench names them but doesn't count them
ANY_GEM = {'minor gem', 'standard gem', 'major gem'}


class IngredientSerializer(serializers.ModelSerializer):
    class Meta:
        model = models.RecipeIngredient
        fields = ('name', 'component', 'quantity')


class RecipeSerializer(serializers.ModelSerializer):
    ingredients = IngredientSerializer(many=True, read_only=True)

    class Meta:
        model = models.Recipe
        fields = ('id', 'kind', 'name', 'min_level', 'max_level', 'effect', 'notes', 'ingredients')


class RecipeViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = RecipeSerializer

    def get_queryset(self):
        recipes = models.Recipe.objects.prefetch_related('ingredients')
        params = self.request.query_params
        if params.get('kind'):
            recipes = recipes.filter(kind=params['kind'])
        for word in params.get('search', '').split():
            recipes = recipes.filter(name__icontains=word) | recipes.filter(effect__icontains=word)
        level = params.get('level', '')
        if level.isdigit():
            recipes = recipes.filter(min_level__lte=int(level), max_level__gte=int(level))
        return recipes.distinct()


class Bench(APIView):
    """For one recipe: each ingredient, how many each character holds of each quality, how many
    of those count at the quality asked for, and who has everything to make it alone."""

    def get(self, request, pk):
        recipe = get_object_or_404(models.Recipe.objects.prefetch_related('ingredients'), pk=pk)
        quality = request.query_params.get('quality', 'legendary').lower()
        if quality not in QUALITIES:
            raise ValidationError({'quality': [f'One of: {", ".join(QUALITIES)}.']})
        or_better = request.query_params.get('or_better') in ('1', 'true', 'yes')
        counts_as = QUALITIES[:QUALITIES.index(quality) + 1] if or_better else [quality]

        ingredients = list(recipe.ingredients.all())
        wanted = {i.component for i in ingredients} - ANY_GEM
        rows = models.Crafting_Satchel.objects.filter(component__component_name__in=wanted).select_related('component')
        held = {}  # component -> character -> quality -> count
        for row in rows:
            per = held.setdefault(row.component.component_name, {}).setdefault(row.character, {q: 0 for q in QUALITIES})
            if row.component_quality in per:
                per[row.component_quality] += row.quantity or 0
        characters = sorted(models.Crafting_Satchel.objects.values_list('character', flat=True).distinct(), key=str.lower)

        out, short = [], {c: [] for c in characters}
        for ing in ingredients:
            if ing.component in ANY_GEM:
                out.append({'name': ing.name, 'component': ing.component, 'quantity': ing.quantity, 'any_gem': True})
                continue
            by_character = {}
            for char in characters:
                per = held.get(ing.component, {}).get(char, {q: 0 for q in QUALITIES})
                usable = sum(per[q] for q in counts_as)
                by_character[char] = {**per, 'usable': usable}
                if usable < ing.quantity:
                    short[char].append(ing.name)
            out.append({
                'name': ing.name, 'component': ing.component, 'quantity': ing.quantity,
                'any_gem': False, 'by_character': by_character,
                'total_usable': sum(v['usable'] for v in by_character.values()),
            })

        return Response({
            'recipe': RecipeSerializer(recipe).data,
            'quality': quality,
            'or_better': or_better,
            'counts_as': counts_as,
            'characters': characters,
            'ingredients': out,
            # Who could make it from their own satchel, and what each of the others is short of
            'makers': [c for c in characters if not short[c]],
            'short': short,
            # Enough between all of them, if items were moved to one character
            'enough_together': all(i['total_usable'] >= i['quantity'] for i in out if not i['any_gem']),
        })
