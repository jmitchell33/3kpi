import json
import re

from django.db import IntegrityError, transaction
from django.db.models import BigIntegerField, FloatField, IntegerField
from django.db.models import Avg, Count, F, Max, Min, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotAuthenticated, NotFound, ValidationError
from rest_framework.response import Response

from . import character_parse, item_match, item_parse, models, serializers


def _payload(request):
    """A plain, editable dict copy of a JSON object request body."""
    if not isinstance(request.data, dict):
        raise ValidationError({'detail': 'Expected a JSON object.'})
    return dict(request.data.items())


def _resolve_parents(data, room_field='parent_room', monster=False):
    """Turn the names 3kdb sends into foreign keys.

    3kdb doesn't know database ids, so it sends the area name in parent_area,
    the map vnum in roomID and (for items) the monster short in monster_short.
    A name that matches nothing leaves that parent empty and adds a warning to
    the response, so the record is still saved.

    A room number that isn't stored yet is added with just its number and area,
    so a monster posted on its own still records where it was seen. A later
    post of the room fills in the rest.
    """
    warnings = []

    name = data.get('parent_area')
    data['parent_area'] = None
    if name not in (None, ''):
        area = models.Area.objects.filter(name=name).first()
        if area:
            data['parent_area'] = area.pk
        else:
            warnings.append(f"No area named '{name}'")

    if room_field:
        vnum = data.get('roomID')
        data[room_field] = None
        if vnum not in (None, ''):
            try:
                number = int(vnum)
            except (TypeError, ValueError):
                warnings.append(f"roomID '{vnum}' is not a number")
            else:
                room = models.Room.objects.filter(roomID=number).first()
                if room is None:
                    try:
                        with transaction.atomic():
                            room = models.Room.objects.create(roomID=number, parent_area_id=data['parent_area'])
                        warnings.append(f"Room {number} wasn't stored yet, added it with just its number")
                    except IntegrityError:
                        # Another post added it a moment ago
                        room = models.Room.objects.get(roomID=number)
                data[room_field] = room.pk

    if monster:
        short = data.get('monster_short')
        data['parent_monster'] = None
        if short not in (None, ''):
            # Many monsters share a name, so prefer the one in this item's area, newest first
            # (the one just posted with this item). Any area if there's none here
            same_name = models.Monster.objects.filter(short=short).order_by('-id')
            mob = None
            if data.get('parent_area'):
                mob = same_name.filter(parent_area=data['parent_area']).first()
            mob = mob or same_name.first()
            if mob:
                data['parent_monster'] = mob.pk
            else:
                warnings.append(f"No monster with short '{short}'")

    return warnings


PARENT_FIELDS = ('parent_area', 'parent_room', 'parent_monster')


def _save_or_merge(serializer, model, keep_area=False):
    """Save a new monster or item, or update the one already stored.

    "Already stored" means the same fingerprint (see data/models.py). Then only
    where it was seen is updated, and only with parents that were found, so a
    post with an unknown room doesn't wipe a room that was known.
    Returns (row, created).
    """
    key = model(**serializer.validated_data).compute_fingerprint()
    existing = model.objects.filter(fingerprint=key).first()
    if existing is None:
        try:
            with transaction.atomic():
                return serializer.save(), True
        except IntegrityError:
            # Another post saved the same one a moment ago
            existing = model.objects.get(fingerprint=key)

    changed = []
    for field in PARENT_FIELDS:
        value = serializer.validated_data.get(field)
        # keep_area: an item's area is where it was first found, so a copy found in another area
        # can be told apart from it (see _item_variant)
        if keep_area and field == 'parent_area' and getattr(existing, 'parent_area_id', None):
            continue
        if value is not None and getattr(existing, field + '_id', None) != value.pk:
            setattr(existing, field, value)
            changed.append(field)
    if changed:
        existing.save(update_fields=changed)
    return existing, False


# What 3kdb sends for an item it only saw the name of, see jsonFormatRoomItem and jsonFormatMobItem
TALKS_TO_YOU = re.compile(r'(?<![a-z])(you|your|yours)(?![a-z])', re.IGNORECASE)
# The game answering a command, not a thing: Hmm... There does not appear to be a corpse here., There is no coins here.
GAME_REPLY = re.compile(r'^(hmm\.\.\.|there (is|are) no |there does not appear|whom do you wish|what\?$)', re.IGNORECASE)
# Money on the floor, A small pile of gold coins, A single gold coin: not an item
GOLD = re.compile(r'\bgold coins?$', re.IGNORECASE)
# What's left where an item used to be, The ghostly remnant of a powerful artifact: gone, not an item
GHOST = re.compile(r'^the ghostly remn?ant of ', re.IGNORECASE)
ITEM_COUNT = re.compile(r'\s*[{\[]\d+[}\]]$')
SIGHTING_FIELDS = {'short', 'type', 'roomID', 'parent_area', 'monster_short'}


def item_parse_key(name):
    return item_match.normalize(name)


def _item_named(key):
    """The stored item with this name (item_match.normalize'd), the first one posted, or None."""
    for pk, short in models.Item.objects.order_by('id').values_list('id', 'short'):
        if item_match.normalize(short) == key:
            return models.Item.objects.get(pk=pk)
    return None


def _item_sighting(data):
    """A post of just an item's name from a room (the floor, or what a monster there carries):
    noted as seen there, not stored as an item, since there's nothing to tell it apart by."""
    warnings = _resolve_parents(data, monster=True)
    name = ' '.join(str(data.get('short') or '').split())
    # A count the room shows after the name (A Nasty Turkey Waddle {2}) isn't part of it
    name = ITEM_COUNT.sub('', name)
    # A line talking to you (The HolyScythe cools slightly in your grip.) that landed among what a monster carries
    if TALKS_TO_YOU.search(name):
        return Response({'status': 'ignored', 'detail': 'Not an item: it talks to you.'}, status=status.HTTP_200_OK)
    if GAME_REPLY.search(name):
        return Response({'status': 'ignored', 'detail': 'Not an item: the game answering a command.'}, status=status.HTTP_200_OK)
    if GOLD.search(name):
        return Response({'status': 'ignored', 'detail': 'Not an item: money.'}, status=status.HTTP_200_OK)
    if GHOST.search(name):
        return Response({'status': 'ignored', 'detail': 'Not an item: a ghostly remnant of one that is gone.'}, status=status.HTTP_200_OK)
    if not name or not data.get('parent_room'):
        raise ValidationError({'short': ['An item seen in a room needs its name and the room.']})
    key = item_match.normalize(name)
    item = _item_named(key)
    lookup = {'room_id': data['parent_room'], 'monster_id': data.get('parent_monster'), 'name_key': key}
    try:
        with transaction.atomic():
            seen, created = models.ItemSighting.objects.get_or_create(
                **lookup, defaults={'name': name, 'item_type': str(data.get('type') or '')[:5], 'item': item})
    except IntegrityError:
        seen, created = models.ItemSighting.objects.get(**lookup), False
    if not created:
        changes = {'times_seen': F('times_seen') + 1, 'last_seen': timezone.now()}
        if seen.item_id is None and item:
            changes['item'] = item
        models.ItemSighting.objects.filter(pk=seen.pk).update(**changes)
    body = {'status': 'seen', 'sighting': seen.pk, 'item': seen.item_id or (item.pk if item else None)}
    if warnings:
        body['warnings'] = warnings
    return Response(body, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


def _record_sighting(mob, room_id, copies):
    """Note that mob was seen in the room: a new sighting, or one more on the existing one."""
    if not room_id:
        return
    try:
        copies = max(1, int(copies or 1))
    except (TypeError, ValueError):
        copies = 1
    try:
        with transaction.atomic():
            sighting, created = models.MonsterSighting.objects.get_or_create(
                monster=mob, room_id=room_id, defaults={'most_at_once': copies})
    except IntegrityError:
        # Another post made it a moment ago
        sighting, created = models.MonsterSighting.objects.get(monster=mob, room_id=room_id), False
    if not created:
        models.MonsterSighting.objects.filter(pk=sighting.pk).update(
            times_seen=F('times_seen') + 1,
            most_at_once=Greatest('most_at_once', Value(copies)),
            last_seen=timezone.now(),
        )


class SameAsAnotherOnEdit:
    """Editing an item or monster works out its fingerprint again. If that makes it the same as
    another one, the save is refused with a 400 that says which, rather than a server error."""

    def perform_update(self, serializer):
        try:
            with transaction.atomic():
                serializer.save()
        except IntegrityError:
            instance = serializer.instance
            other = type(instance).objects.filter(fingerprint=instance.compute_fingerprint()).exclude(pk=instance.pk).first()
            detail = f'That makes it the same as #{other.pk} ({other}). Delete one of them instead.' if other else 'That clashes with another record.'
            raise ValidationError({'detail': detail})


def _result(instance, created, warnings=()):
    """The short reply 3kdb shows or logs after a post."""
    body = {'status': 'created' if created else 'updated', 'id': instance.pk}
    if warnings:
        body['warnings'] = list(warnings)
    return Response(body, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class EternalPowerDetail(viewsets.ModelViewSet):
    queryset = models.Eternal_Powers.objects.all()
    serializer_class = serializers.EternalPowersSerializer

    # One row per character: a post updates that character's row, or makes it the first time
    def create(self, request, *args, **kwargs):
        data = _payload(request)
        character = data.get('character')
        if not character:
            raise ValidationError({'character': ['This field is required.']})
        instance = models.Eternal_Powers.objects.filter(character=character).first()
        serializer = self.get_serializer(instance, data=data, partial=instance is not None)
        serializer.is_valid(raise_exception=True)
        saved = serializer.save()
        return _result(saved, created=instance is None)


def _found_by_name(data):
    """An edit on the site gives where an item was found by name: area_name, room_vnum and
    monster_name (or #12 for monster 12, since many share a name). Turn them into the links.
    A blank one clears the link. One that matches nothing is refused, not dropped."""
    errors = {}
    if 'area_name' in data:
        name = str(data.pop('area_name') or '').strip()
        area = models.Area.objects.filter(name__iexact=name).first() if name else None
        if name and area is None:
            errors['area_name'] = [f"No area named '{name}'."]
        data['parent_area'] = area.pk if area else None
    if 'room_vnum' in data:
        vnum = str(data.pop('room_vnum') or '').strip()
        room = None
        if vnum:
            room = models.Room.objects.filter(roomID=int(vnum)).first() if vnum.isdigit() else None
            if room is None:
                errors['room_vnum'] = [f"No room with number '{vnum}'."]
        data['parent_room'] = room.pk if room else None
    if 'monster_name' in data:
        name = str(data.pop('monster_name') or '').strip()
        mob = None
        if name.startswith('#') and name[1:].isdigit():
            mob = models.Monster.objects.filter(pk=int(name[1:])).first()
            if mob is None:
                errors['monster_name'] = [f'No monster {name}.']
        elif name:
            mobs = list(models.Monster.objects.filter(short__iexact=name)[:6])
            if not mobs:
                errors['monster_name'] = [f"No monster named '{name}'."]
            elif len(mobs) > 1:
                ids = ', '.join(f'#{m.pk}' for m in mobs)
                errors['monster_name'] = [f"Several monsters are called '{name}' ({ids}). Type one, like #{mobs[0].pk}."]
            else:
                mob = mobs[0]
        data['parent_monster'] = mob.pk if mob else None
    if errors:
        raise ValidationError(errors)
    return data


# The numbers an item can have that examine or lore read. An area's copy whose numbers differ from
# the copy found elsewhere is its own version, see _item_variant
ITEM_NUMBER_FIELDS = (
    'wc_total', 'ac_total', 'ac_slot_max', 'hit_bonus', 'value_coins', 'smd', 'block', 'durability_pct',
    'hp_regen', 'sp_regen', 'hp_drain', 'sp_drain',
    'stats_str', 'stats_con', 'stats_int', 'stats_wis', 'stats_dex', 'stats_cha',
    'edged', 'blunt', 'fire', 'ice', 'acid', 'electricity', 'mind', 'energy', 'poison', 'radiation',
)


def _numbers_differ(item, values):
    """True when a number both have isn't the same. One only one of them knows doesn't count."""
    for f in ITEM_NUMBER_FIELDS:
        new, old = values.get(f), getattr(item, f, None)
        if new in (None, '') or old is None:
            continue
        try:
            if float(str(new).replace(',', '')) != float(old):
                return True
        except ValueError:
            continue
    return False


def _item_variant(values):
    """The area an item post is that area's own version for, or None for the shared item.

    The Land v2.0 has The Land's items, by name and examine, with bigger numbers. So an item from an
    area that already has its own version is that version. Otherwise, when the shared item was found in
    another area and its numbers differ from these, this area gets its own version. Copies within one
    area stay one item, the last numbers posted winning, as rolled numbers vary."""
    area = values.get('parent_area')
    if area is None:
        return None
    base = {k: values[k] for k in models.ITEM_IDENTITY_FIELDS if k in values}
    if models.Item.objects.filter(fingerprint=models.Item(**base, variant_area=area).compute_fingerprint()).exists():
        return area
    shared = models.Item.objects.filter(fingerprint=models.Item(**base).compute_fingerprint()).first()
    if shared and shared.parent_area_id and shared.parent_area_id != area.pk and _numbers_differ(shared, values):
        return area
    return None


class ItemDetail(SameAsAnotherOnEdit, viewsets.ModelViewSet):
    serializer_class = serializers.ItemSerializer

    # The site's editor sends where it was found by name, see _found_by_name
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        data = _found_by_name(_payload(request))
        serializer = self.get_serializer(instance, data=data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(serializers.ItemDetailSerializer(self.get_queryset().get(pk=instance.pk)).data)

    # ?search=word finds items with the words in their name, ?name= finds one name exactly
    # (ignoring case), as a character's gear links do when several items share it
    def get_queryset(self):
        items = models.Item.objects.select_related('parent_monster', 'parent_room', 'parent_area').order_by('short', 'id')
        name = self.request.query_params.get('name')
        if name:
            exact = [i.pk for i in items if item_match.normalize(i.short) == item_match.normalize(name)]
            loose = exact or [i.pk for i in items if item_match.base(i.short) == item_match.base(name)]
            items = items.filter(pk__in=loose)
        for word in self.request.query_params.get('search', '').split():
            items = items.filter(short__icontains=word)
        if self.action == 'list':
            items = items.prefetch_related('sightings__room__parent_area', 'sightings__monster')
        return items

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return serializers.ItemDetailSerializer
        if self.action == 'list':
            return serializers.ItemListSerializer
        return serializers.ItemSerializer

    # The same item posted again (same name and stats) updates where it was seen, see _save_or_merge.
    # apiPostItem sends examine's lines (exa_1 ...) and a bard's lore lines (lore_1 ...), read by
    # data/item_parse.py. What examine and lore say wins over loose fields sent with them
    def create(self, request, *args, **kwargs):
        data = _payload(request)
        if GHOST.search(' '.join(str(data.get('short') or '').split())):
            return Response({'status': 'ignored', 'detail': 'Not an item: a ghostly remnant of one that is gone.'}, status=status.HTTP_200_OK)
        exa = character_parse.numbered(data, 'exa')
        lore_lines = character_parse.numbered(data, 'lore')
        # Just a name from a room (the floor, or a monster's look): seen there, see _item_sighting
        filled = {k for k, v in data.items() if v not in (None, '')}
        if data.get('roomID') not in (None, '') and filled <= SIGHTING_FIELDS:
            return _item_sighting(data)
        if exa:
            data.update(item_parse.parse_examine(exa))
        if lore_lines:
            lore, fields = item_parse.parse_lore(lore_lines)
            for key, value in fields.items():
                if key in item_parse.LORE_FIELDS or data.get(key) in (None, ''):
                    data[key] = value
            data['lore'] = lore
            # Lore without an examine (a bard's lore of what a monster carries): an item of that name
            # already stored gets the lore, rather than a second copy of it with no description
            if not exa and not data.get('description'):
                key = item_parse_key(data.get('short', ''))
                area = models.Area.objects.filter(name=data.get('parent_area')).first() if data.get('parent_area') else None
                named = [i for i in models.Item.objects.order_by('id') if item_match.normalize(i.short) == key]
                stored = next((i for i in named if area and i.variant_area_id == area.pk), None) or                     next((i for i in named if i.variant_area_id is None), None)
                # The shared one is another area's, with other numbers: this area's version, lore only for now
                if stored is not None and stored.variant_area_id is None and area and stored.parent_area_id                         and stored.parent_area_id != area.pk and _numbers_differ(stored, data):
                    fields = {k: data[k] for k in list(item_parse.LORE_FIELDS) + ['lore']
                              if k in data and data[k] not in (None, '') and hasattr(models.Item, k)}
                    version = models.Item.objects.create(short=stored.short, parent_area=area, variant_area=area, **fields)
                    return _result(version, created=True)
                if stored is not None:
                    changed = []
                    for key in list(item_parse.LORE_FIELDS) + ['lore']:
                        if key in data and data[key] not in (None, '') and getattr(stored, key, None) != data[key]:
                            setattr(stored, key, data[key])
                            changed.append(key)
                    if changed:
                        stored.save(update_fields=changed)
                    return _result(stored, created=False)
        warnings = _resolve_parents(data, monster=True)
        # An examine of an item stored with no description yet (a bard's lore of what a monster carried,
        # then the item looted and examined after the kill): it fills that one in rather than making a copy
        if exa and data.get('description'):
            key = item_parse_key(data.get('short', ''))
            blanks = [i for i in models.Item.objects.filter(description='').order_by('id')
                      if item_match.normalize(i.short) == key]
            area_id = data.get('parent_area')
            blank = next((i for i in blanks if area_id and i.variant_area_id == area_id), None) or                 next((i for i in blanks if i.variant_area_id is None), None)
            if blank is not None:
                serializer = self.get_serializer(blank, data=data, partial=True)
                serializer.is_valid(raise_exception=True)
                try:
                    with transaction.atomic():
                        item = serializer.save()
                except IntegrityError:
                    # The filled-in one is the same as an item already stored: that one is kept
                    pass
                else:
                    models.ItemSighting.objects.filter(item__isnull=True, name_key=key).update(item=item)
                    return _result(item, created=False, warnings=warnings)
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        variant = _item_variant(serializer.validated_data)
        if variant is not None:
            serializer.validated_data['variant_area'] = variant
        item, created = _save_or_merge(serializer, models.Item, keep_area=True)
        if not created:
            # Already stored: everything this post says that isn't what makes it this item (its
            # numbers, flags, lore, condition) fills in or updates the stored one. Parents are
            # handled by _save_or_merge
            identity = set(models.ITEM_IDENTITY_FIELDS) | set(PARENT_FIELDS) | {'variant_area'}
            changed = [f for f, v in serializer.validated_data.items()
                       if f not in identity and v not in (None, '', False) and getattr(item, f) != v]
            # The description is part of what makes it this item, but only its words: spacing is
            # ignored when items are compared. A post with the same words laid out differently
            # (descriptions from before layouts were kept) puts the game's layout back
            new_desc = serializer.validated_data.get('description')
            if new_desc and new_desc != item.description and ' '.join(new_desc.split()) == ' '.join(item.description.split()):
                item.description = new_desc
                changed.append('description')
            for f in changed:
                setattr(item, f, serializer.validated_data[f])
            if changed:
                item.save(update_fields=changed)
        # Sightings of this name that had no item to point at now have one
        models.ItemSighting.objects.filter(item__isnull=True, name_key=item_match.normalize(item.short)).update(item=item)
        return _result(item, created=created, warnings=warnings)


def with_fight_numbers(mobs):
    """Monsters with how many rooms they've been seen in and how many times, and what their fights paid out:
    kills, coins, class, xp, rounds and damage. Each fight figure is worked out on its own, as joined with the
    sightings the sums would be counted over again"""
    def fights(fn, field, out=BigIntegerField()):
        return Subquery(models.MonsterFight.objects.filter(monster=OuterRef('pk')).order_by().values('monster')
                        .annotate(v=fn(field)).values('v')[:1], output_field=out)
    carried = Subquery(models.ItemSighting.objects.filter(monster=OuterRef('pk')).order_by().values('monster')
                       .annotate(v=Count('name_key', distinct=True)).values('v')[:1], output_field=IntegerField())
    return mobs.annotate(
        rooms_seen=Count('sightings', distinct=True),
        times_seen=Coalesce(Sum('sightings__times_seen'), 0),
        kills=Coalesce(fights(Count, 'id', IntegerField()), 0),
        coins_avg=fights(Avg, 'coins', FloatField()), coins_max=fights(Max, 'coins'),
        class_max=fights(Max, 'monster_class'),
        xp_avg=fights(Avg, 'xp', FloatField()), xp_max=fights(Max, 'xp'),
        rounds_avg=fights(Avg, 'rounds', FloatField()),
        damage_dealt_avg=fights(Avg, 'damage_dealt', FloatField()),
        damage_dealt_max=fights(Max, 'damage_dealt'),
        damage_received_avg=fights(Avg, 'damage_received', FloatField()),
        items_carried=Coalesce(carried, 0),
    )


class MonsterDetail(SameAsAnotherOnEdit, viewsets.ModelViewSet):
    serializer_class = serializers.MonsterSerializer

    # The site's editor sends the area by name, see _found_by_name
    def update(self, request, *args, **kwargs):
        partial = kwargs.pop('partial', False)
        instance = self.get_object()
        data = _found_by_name(_payload(request))
        serializer = self.get_serializer(instance, data=data, partial=partial)
        serializer.is_valid(raise_exception=True)
        self.perform_update(serializer)
        return Response(serializers.MonsterSerializer(instance).data)

    # Every monster comes with how many rooms it's been seen in and how many times in all.
    # One monster (/api/monster/<id>/) also lists those rooms
    def get_queryset(self):
        mobs = with_fight_numbers(models.Monster.objects.select_related('parent_area')).order_by('id')
        # ?search=words in the name, ?area=<id>
        for word in self.request.query_params.get('search', '').split():
            mobs = mobs.filter(short__icontains=word)
        if self.request.query_params.get('area', '').isdigit():
            mobs = mobs.filter(parent_area_id=int(self.request.query_params['area']))
        if self.action == 'retrieve':
            mobs = mobs.prefetch_related('sightings__room__parent_area')
        return mobs

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return serializers.MonsterDetailSerializer
        return serializers.MonsterSerializer

    # The same monster posted again (same area, name and description) updates where it was seen.
    # Each post from a room is a sighting there. copies is how many of it the room had
    def create(self, request, *args, **kwargs):
        data = _payload(request)
        # A bard's thought wave (tw_1 ... and tw_ac_Edged ...): it goes on the monster already stored
        # under that name in that area, and isn't a sighting
        tw_lines = character_parse.numbered(data, 'tw')
        if tw_lines:
            return self._thought_wave(data, tw_lines)
        # A Psicorps psychic impression (pi_1 ...): the same, kept on the monster already stored
        pi_lines = character_parse.numbered(data, 'pi')
        if pi_lines:
            return self._psychic_impression(data, pi_lines)
        # A Gentech bio scan (gs_1 ...): the same
        gs_lines = character_parse.numbered(data, 'gs')
        if gs_lines:
            return self._bio_scan(data, gs_lines)
        # A fight report (fight_rounds, fight_xp ...): kept on the monster, not a sighting
        if any(key.startswith('fight_') for key in data):
            return self._fight(data)
        warnings = _resolve_parents(data)
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        mob, created = self._name_only(serializer) or _save_or_merge(serializer, models.Monster)
        # A bard's lore of it, sent as lore_1, lore_2 ...
        lore_lines = character_parse.numbered(data, 'lore')
        if lore_lines:
            mob.lore = item_parse.merge_monster_lore(mob.lore, item_parse.parse_monster_lore(lore_lines))
            mob.lore_updated = timezone.now()
            mob.save(update_fields=['lore', 'lore_updated'])
        _record_sighting(mob, data.get('parent_room'), data.get('copies'))
        return _result(mob, created=created, warnings=warnings)

    @staticmethod
    def _name_only(serializer):
        """A monster 3kdb only saw the name of (it died before it could be examined) and the same
        monster examined are one monster. Posted without a description, it's the one of that name in
        that area that has one. Posted with one, it fills in the one stored without. Returns
        (monster, created) or None when neither applies."""
        v = serializer.validated_data
        same = models.Monster.objects.filter(short=v.get('short'), parent_area=v.get('parent_area')).order_by('id')
        if not (v.get('description') or '').strip():
            found = same.exclude(description='').first()
            return (found, False) if found else None
        blank = same.filter(description='').first()
        if blank is None or models.Monster.objects.filter(fingerprint=models.Monster(**v).compute_fingerprint()).exists():
            return None
        for field, value in v.items():
            if value is not None and value != '':
                setattr(blank, field, value)
        blank.save()
        return blank, False

    @staticmethod
    def _named(data):
        """The stored monster a report from the game is about: its name exactly, in that area if it has one.
        The death line can name it a little differently (The fat turkey for A fat turkey waddling around), so
        failing that, one in the area whose name contains it."""
        short = ' '.join(str(data.get('short', '')).split())
        area = data.get('parent_area')
        mobs = models.Monster.objects.order_by('-id')
        in_area = mobs.filter(parent_area__name=area) if area else mobs
        # Another area's only when this one isn't known: The Land v2.0 has The Land's monsters by name, bigger
        known_area = bool(area) and models.Area.objects.filter(name=area).exists()
        anywhere = mobs.none() if known_area else mobs.filter(short=short)
        for found in (in_area.filter(short=short), in_area.filter(short__iexact=short), anywhere):
            if found.exists():
                return found.first()
        # The name the game uses in a fight, Vesperia for A very dark shadow, floating in the night air
        if short:
            found = in_area.filter(short_name__iexact=short)
            if found.exists():
                return found.first()
        # Its name has to start the monster's, after any a, an or the, or end it: Kresh is A kresh warrior and
        # Boggoblin An evil-looking boggoblin, but Kresh isn't A Small Kresh Pack, the pack the kresh ran with
        key = re.sub(r'^(a|an|the)\s+', '', short.lower())
        if len(key) >= 3:
            k = re.escape(key)
            ends = re.compile(r'^(?:(?:a|an|the)\s+)?' + k + r'\b|\b' + k + r'$')
            loose = [m for m in in_area[:500] if ends.search(m.short.lower())]
            if loose:
                return loose[0]
        return None

    def _fight(self, data):
        mob = self._named(data)
        if mob is None and str(data.get('fight_short_name', '')).strip() and str(data.get('short', '')).strip():
            # 3kdb knows which monster it was, by its name in the room, but it died before it could
            # be examined: stored by name until one is
            short = ' '.join(str(data['short']).split())[:255]
            _resolve_parents(data)
            mob = models.Monster.objects.filter(short=short, parent_area_id=data['parent_area']).first() or \
                models.Monster.objects.create(short=short, parent_area_id=data['parent_area'], parent_room_id=data.get('parent_room'))
        if mob is None:
            raise NotFound(f"No monster named '{data.get('short')}' to put the fight on. Post the monster first.")

        def number(key):
            raw = str(data.get(f'fight_{key}', '')).replace(',', '').strip()
            try:
                return int(float(raw))
            except ValueError:
                return None
        room = None
        if str(data.get('roomID', '')).isdigit():
            room = models.Room.objects.filter(roomID=int(data['roomID'])).first()
        fight = models.MonsterFight.objects.create(
            monster=mob, room=room, character=str(data.get('character', '')).lower()[:100],
            killer=str(data.get('fight_killer', ''))[:100],
            rounds=number('rounds'), damage_dealt=number('damage_dealt'), damage_received=number('damage_received'),
            xp=number('xp'), gxp=number('gxp'), coins=number('coins'), monster_class=number('class'),
            attacks_melee=number('attacks_melee'), attacks_special=number('attacks_special'), dodges=number('dodges'),
        )
        # The name the game called it by in the fight, when 3kdb could tell which monster that was
        short_name = ' '.join(str(data.get('fight_short_name', '')).split())[:100]
        if short_name and short_name != mob.short_name:
            mob.short_name = short_name
            mob.save(update_fields=['short_name'])
        return _result(fight, created=True)

    def _named_monster(self, data, what):
        mobs = models.Monster.objects.filter(short=str(data.get('short', '')).strip()).order_by('-id')
        in_area = mobs.filter(parent_area__name=data.get('parent_area')) if data.get('parent_area') else mobs.none()
        mob = in_area.first() or mobs.first()
        if mob is None:
            raise NotFound(f"No monster named '{data.get('short')}' to put the {what} on. Post the monster first.")
        return mob

    def _psychic_impression(self, data, pi_lines):
        mob = self._named_monster(data, 'psychic impression')
        mob.impression = item_parse.merge_psychic_impression(mob.impression, item_parse.parse_psychic_impression(pi_lines))
        mob.impression_updated = timezone.now()
        mob.save(update_fields=['impression', 'impression_updated'])
        return _result(mob, created=False)

    def _bio_scan(self, data, gs_lines):
        mob = self._named_monster(data, 'bio scan')
        mob.scan = item_parse.merge_bio_scan(mob.scan, item_parse.parse_bio_scan(gs_lines))
        mob.scan_updated = timezone.now()
        mob.save(update_fields=['scan', 'scan_updated'])
        return _result(mob, created=False)

    def _thought_wave(self, data, tw_lines):
        mob = self._named_monster(data, 'thought wave')
        ac = {kind: data.get(f'tw_ac_{kind}') for kind in item_parse.DAMAGE_TYPES}
        mob.evaluation = item_parse.merge_thought_wave(mob.evaluation, item_parse.parse_thought_wave(tw_lines, ac))
        mob.evaluation_updated = timezone.now()
        mob.save(update_fields=['evaluation', 'evaluation_updated'])
        return _result(mob, created=False)


def _visited_by(area):
    """{character: [vnums]} of the area's rooms each character has been in."""
    out = {}
    for name, vnum in (models.RoomVisit.objects.filter(room__parent_area=area, room__roomID__isnull=False)
                       .values_list('character', 'room__roomID')):
        out.setdefault(name, []).append(vnum)
    return out


class AreaDetail(viewsets.ModelViewSet):
    """Areas by name. ?search=words, ?mapped=1 for only those with rooms from the map."""
    serializer_class = serializers.AreaSerializer

    def get_queryset(self):
        areas = models.Area.objects.order_by('name')
        for word in self.request.query_params.get('search', '').split():
            areas = areas.filter(name__icontains=word)
        if self.request.query_params.get('mapped'):
            areas = areas.filter(room_count__gt=0)
        # How much has been seen in each: its monsters, and rooms with something posted from them
        if self.request.query_params.get('counts'):
            areas = areas.annotate(
                monsters=Count('area_monsters', distinct=True),
                rooms_seen=Count('area_rooms', distinct=True, filter=Q(area_rooms__last_seen__isnull=False)),
            )
        return areas

    @action(detail=True, methods=['get'])
    def summary(self, request, pk=None):
        """Everything seen in the area: its monsters, the items seen in its rooms (on the floor or carried),
        its rooms with what's been found in them, and items that turned up after examining and searching."""
        area = self.get_object()
        mobs = with_fight_numbers(models.Monster.objects.filter(parent_area=area)).order_by('short')
        # What each was seen carrying, by name, linked to the item when there is one
        carrying = {}
        for mob_id, name, item_id in (models.ItemSighting.objects.filter(monster__parent_area=area)
                                      .order_by('name').values_list('monster_id', 'name', 'item_id')):
            have = carrying.setdefault(mob_id, {})
            if name not in have or item_id:
                have[name] = item_id
        rnd = lambda v: None if v is None else round(v)
        monsters = []
        for m in mobs:
            lore = m.lore or {}
            seen = lore.get('seen', {})
            monsters.append({
                'id': m.id, 'short': m.short, 'short_name': m.short_name, 'rooms_seen': m.rooms_seen, 'times_seen': m.times_seen,
                'threat': ', '.join(seen.get('threat', [])) or lore.get('threat'),
                'aggressive': ', '.join(seen.get('aggressive', [])) or lore.get('aggressive') or ('no' if lore.get('lines') else None),
                'race': lore.get('race'), 'alignment': lore.get('alignment'),
                'weakest': (m.evaluation or {}).get('weakest'),
                'kills': m.kills, 'class_max': m.class_max, 'coins_avg': rnd(m.coins_avg), 'coins_max': m.coins_max,
                'xp_avg': rnd(m.xp_avg), 'rounds_avg': None if m.rounds_avg is None else round(m.rounds_avg, 1),
                # No hit points come from the game: the damage it took to kill is the nearest there is
                'hp_avg': rnd(m.damage_dealt_avg), 'hp_max': m.damage_dealt_max,
                'damage_received_avg': rnd(m.damage_received_avg),
                'carries': [{'name': n, 'item': i} for n, i in sorted(carrying.get(m.id, {}).items())],
            })
        items = {}
        for s in (models.ItemSighting.objects.filter(room__parent_area=area)
                  .select_related('room', 'monster').order_by('name_key')):
            one = items.setdefault(s.name_key, {'name': s.name, 'item': s.item_id, 'times_seen': 0, 'rooms': set(),
                                                'carried_by': set(), 'on_floor': False})
            one['times_seen'] += s.times_seen
            one['rooms'].add(s.room.roomID)
            one['item'] = one['item'] or s.item_id
            if s.monster_id:
                one['carried_by'].add(s.monster.short)
            else:
                one['on_floor'] = True
        item_rows = [{**v, 'rooms': len(v['rooms']), 'carried_by': sorted(v['carried_by'])} for v in items.values()]
        rooms, revealed = [], []
        for r in (models.Room.objects.filter(parent_area=area, roomID__isnull=False)
                  .annotate(mobs=Count('monster_sightings', distinct=True), things=Count('item_sightings', distinct=True))
                  .order_by('roomID')):
            details = r.room_details or {}
            nouns = len(details.get('nouns', {}))
            if r.last_seen or r.mobs or r.things or nouns:
                rooms.append({'vnum': r.roomID, 'short': r.room_short, 'monsters': r.mobs, 'items': r.things, 'nouns': nouns,
                              'last_seen': r.last_seen})
            for name in details.get('revealed', []):
                revealed.append({'name': name, 'vnum': r.roomID, 'room': r.room_short})
        return Response({
            'area': serializers.AreaSerializer(area).data,
            'monsters': monsters, 'items': item_rows, 'rooms': rooms, 'revealed': revealed,
        })

    @action(detail=True, methods=['get'])
    def map(self, request, pk=None):
        """Every room in the area and the exits from them, for drawing its map. Exits that leave
        the area are marked out, so the map can show them."""
        area = self.get_object()
        rooms = list(area.area_rooms.filter(roomID__isnull=False).order_by('roomID')
                     .values_list('roomID', 'room_short', 'room_flags', 'room_symbol', 'room_note', 'room_color'))
        inside = {r[0] for r in rooms}
        # What's been seen in each room: how many monsters and items, so the map can mark them
        seen = {}
        for vnum, n in (models.MonsterSighting.objects.filter(room__parent_area=area).values_list('room__roomID')
                        .annotate(n=Count('id'))):
            seen.setdefault(vnum, {'monsters': 0, 'items': 0})['monsters'] = n
        for vnum, n in (models.ItemSighting.objects.filter(room__parent_area=area).values_list('room__roomID')
                        .annotate(n=Count('id'))):
            seen.setdefault(vnum, {'monsters': 0, 'items': 0})['items'] = n
        exits = (models.RoomExit.objects.filter(room__parent_area=area, room__roomID__isnull=False)
                 .order_by('id').values_list('room__roomID', 'to_vnum', 'direction', 'name'))
        return Response({
            'area': serializers.AreaSerializer(area).data,
            'rooms': [{'vnum': v, 'name': n, 'flags': f, 'symbol': s, 'note': note, 'color': c} for v, n, f, s, note, c in rooms],
            'exits': [{'from': a, 'to': b, 'dir': d, 'name': name, 'out': b not in inside} for a, b, d, name in exits],
            'seen': {str(v): s for v, s in seen.items() if v is not None},
            'visited': list(area.area_rooms.filter(last_seen__isnull=False, roomID__isnull=False).values_list('roomID', flat=True)),
            'visited_by': _visited_by(area),
        })

    @action(detail=False, methods=['get'])
    def unseen(self, request):
        """Areas with rooms on the map that 3kdb hasn't been in yet, most unseen first: for apiWalk."""
        areas = (models.Area.objects.filter(room_count__gt=0)
                 .annotate(seen=Count('area_rooms', distinct=True, filter=Q(area_rooms__last_seen__isnull=False)),
                           first_unseen=Min('area_rooms__roomID', filter=Q(area_rooms__last_seen__isnull=True))))
        out = [{'id': a.id, 'name': a.name, 'rooms': a.room_count, 'seen': a.seen, 'unseen': a.room_count - a.seen,
                'first_unseen': a.first_unseen}
               for a in areas if a.first_unseen is not None and a.room_count > a.seen]
        out.sort(key=lambda a: (-a['unseen'], a['name']))
        return Response(out)


def _record_visit(room, character):
    """The character the post came from has been in this room: a new visit, or one more."""
    name = str(character or '').strip().lower()
    if not name:
        return
    visit, created = models.RoomVisit.objects.get_or_create(room=room, character=name)
    if not created:
        models.RoomVisit.objects.filter(pk=visit.pk).update(times=F('times') + 1, last_seen=timezone.now())


NOUN_KEY = re.compile(r'^noun_(\d+)$')
NOUN_LINE = re.compile(r'^noun_(\d+)_(look|search)_(\d+)$')
REVEALED_KEY = re.compile(r'^revealed_(\d+)$')


def _room_details(data):
    """What 3kdb sends after examining and searching a room's nouns, taken out of data:
    noun_1 = statue, noun_1_look_1 ... noun_1_search_1 ... and revealed_1 = an item that turned up after."""
    nouns, lines, revealed = {}, {}, []
    for key in list(data):
        m, ml, mr = NOUN_KEY.match(key), NOUN_LINE.match(key), REVEALED_KEY.match(key)
        if m:
            nouns[int(m.group(1))] = str(data.pop(key)).strip()
        elif ml:
            lines.setdefault((int(ml.group(1)), ml.group(2)), []).append((int(ml.group(3)), str(data.pop(key)).rstrip()))
        elif mr:
            revealed.append((int(mr.group(1)), ITEM_COUNT.sub('', ' '.join(str(data.pop(key)).split()))))
    out = {}
    for n, name in nouns.items():
        if not name:
            continue
        entry = {}
        for part in ('look', 'search'):
            text = '\n'.join(t for _, t in sorted(lines.get((n, part), [])) if t.strip())
            if text:
                entry[part] = text
        out.setdefault('nouns', {})[name.lower()] = entry
    # The same search answer for three or more nouns is the room's, not theirs (You see the glowing pedestal,
    # or Really, do you think that's such a good idea around here?): kept once, for the room
    nouns_out = out.get('nouns', {})
    counts = {}
    for entry in nouns_out.values():
        if entry.get('search'):
            counts[entry['search']] = counts.get(entry['search'], 0) + 1
    common = [text for text, n in counts.items() if n >= 3]
    if common:
        out['search'] = common[0]
        for entry in nouns_out.values():
            if entry.get('search') in common:
                del entry['search']
    if revealed:
        out['revealed'] = [name for _, name in sorted(revealed) if name]
    # A room too dark to see in (It is too dark.): 3kdb knows it only from the map
    if str(data.pop('dark', '')).strip().lower() in ('1', 'true', 'yes'):
        out['dark'] = True
    return out


def _merge_room_details(old, new):
    """Nouns looked at again are replaced, others kept. Revealed items add up, each once."""
    merged = {'nouns': dict((old or {}).get('nouns', {})), 'revealed': list((old or {}).get('revealed', []))}
    merged['nouns'].update(new.get('nouns', {}))
    if new.get('search') or (old or {}).get('search'):
        merged['search'] = new.get('search') or old.get('search')
    for name in new.get('revealed', []):
        if name not in merged['revealed']:
            merged['revealed'].append(name)
    if new.get('dark') or (old or {}).get('dark'):
        merged['dark'] = True
    return merged


class RoomDetail(viewsets.ModelViewSet):
    """Rooms. ?area=<id>, ?search=words in the name. /api/room/vnum/<vnum>/ is a room's page."""
    serializer_class = serializers.RoomSerializer

    def get_queryset(self):
        rooms = models.Room.objects.order_by('roomID')
        params = self.request.query_params
        if params.get('area', '').isdigit():
            rooms = rooms.filter(parent_area_id=int(params['area']))
        for word in params.get('search', '').split():
            rooms = rooms.filter(room_short__icontains=word)
        return rooms

    @action(detail=False, methods=['get'], url_path=r'vnum/(?P<vnum>\d+)/unseen')
    def unseen(self, request, vnum=None):
        """The rooms of this room's area that 3kdb hasn't been in yet: for apiWalk."""
        room = models.Room.objects.select_related('parent_area').filter(roomID=int(vnum)).first()
        if room is None or room.parent_area is None:
            raise NotFound('No room with that vnum, or it has no area.')
        vnums = list(models.Room.objects.filter(parent_area=room.parent_area, last_seen__isnull=True, roomID__isnull=False)
                     .order_by('roomID').values_list('roomID', flat=True))
        # Monsters of the area missing their description or their lore: apiWalk examines them in rooms it has
        # already seen too
        undescribed = sorted(set(models.Monster.objects.filter(parent_area=room.parent_area)
                                 .filter(Q(description__isnull=True) | Q(description='') | Q(lore={}))
                                 .values_list('short', flat=True)))
        return Response({'area': room.parent_area.name, 'area_id': room.parent_area_id, 'vnums': vnums,
                         'undescribed': undescribed})

    @action(detail=False, methods=['get'], url_path=r'vnum/(?P<vnum>\d+)')
    def vnum(self, request, vnum=None):
        room = (models.Room.objects.select_related('parent_area')
                .prefetch_related('exits__to_room__parent_area', 'item_sightings').filter(roomID=int(vnum)).first())
        if room is None:
            raise NotFound('No room with that vnum.')
        return Response(serializers.RoomPageSerializer(room).data)

    # One record per roomID: posting a room that's already stored updates it
    def create(self, request, *args, **kwargs):
        data = _payload(request)
        details = _room_details(data)
        # roomID is the room's own field here, so only the area is looked up
        warnings = _resolve_parents(data, room_field=None)
        for attempt in (1, 2):
            existing = self._stored(data.get('roomID'))
            post = dict(data)
            if existing is not None and post.get('parent_area') is None:
                # Don't wipe an area that was known
                post.pop('parent_area')
            serializer = self.get_serializer(existing, data=post, partial=existing is not None)
            serializer.is_valid(raise_exception=True)
            try:
                with transaction.atomic():
                    room = serializer.save()
                    room.last_seen = timezone.now()
                    room.save(update_fields=['last_seen'])
                    _record_visit(room, data.get('character'))
                    if details:
                        room.room_details = _merge_room_details(room.room_details, details)
                        room.save(update_fields=['room_details'])
                return _result(room, created=existing is None, warnings=warnings)
            except IntegrityError:
                # Another post saved this room a moment ago: go round again as an update
                if attempt == 2:
                    raise

    @staticmethod
    def _stored(vnum):
        try:
            return models.Room.objects.filter(roomID=int(vnum)).first()
        except (TypeError, ValueError):
            # No vnum, or not a number: the serializer reports a bad one
            return None


class MonsterAttackDetail(viewsets.ModelViewSet):
    queryset = models.Monster_AttackType.objects.all()
    serializer_class = serializers.MonsterAttackSerializer


class CraftingComponentDetail(viewsets.ModelViewSet):
    queryset = models.Crafting_Component.objects.order_by('component_name')
    serializer_class = serializers.CraftingComponentSerializer

    # 3kdb's apiPostComponent adds a component from its examine (Minimum and Trivial Skill).
    # The name is stored lower case without apostrophes, like satchel posts send it. Posting a
    # name that's already stored updates its levels
    def create(self, request, *args, **kwargs):
        data = _payload(request)
        name = ' '.join(str(data.get('component_name', '')).replace("'", '').lower().split())
        if not name:
            raise ValidationError({'component_name': ['This field is required.']})
        data['component_name'] = name
        instance = models.Crafting_Component.objects.filter(component_name=name).first()
        serializer = self.get_serializer(instance, data=data, partial=instance is not None)
        serializer.is_valid(raise_exception=True)
        return _result(serializer.save(), created=instance is None)


class CraftingSatchelDetail(viewsets.ModelViewSet):
    queryset = models.Crafting_Satchel.objects.all()
    serializer_class = serializers.SatchelSerializer

    # A post is the whole satchel as a list, one entry per component and quality.
    # Each entry updates the matching row or makes a new one. Things in the satchel
    # that aren't crafting components (bars, vegetables and the like) are skipped
    # and listed in the reply. Any other bad entry saves nothing, and the reply
    # says which entry and why
    def create(self, request, *args, **kwargs):
        entries = request.data
        if not isinstance(entries, list):
            raise ValidationError({'detail': 'Expected a list of satchel entries.'})

        created = updated = 0
        skipped = []
        with transaction.atomic():
            for n, entry in enumerate(entries, 1):
                # scripts/3kpiConnector_crafting.py sends each entry as a JSON string
                if isinstance(entry, str):
                    try:
                        entry = json.loads(entry)
                    except json.JSONDecodeError:
                        raise ValidationError({'entry': n, 'detail': 'Not valid JSON.'})
                if not isinstance(entry, dict):
                    raise ValidationError({'entry': n, 'detail': 'Expected an object.'})

                # Stored lower case without apostrophes (Cancer's Tears is cancers tears), see component_key
                name = models.component_key(entry.get('component', ''))
                component = models.Crafting_Component.objects.filter(component_name=name).first()
                if component is None:
                    if name not in skipped:
                        skipped.append(name)
                    continue

                data = {
                    'character': entry.get('character'),
                    'component': component.pk,
                    'component_quality': entry.get('component_quality'),
                    'quantity': entry.get('quantity'),
                }
                instance = models.Crafting_Satchel.objects.filter(
                    character=data['character'],
                    component=component,
                    component_quality=data['component_quality'],
                ).first()
                serializer = self.get_serializer(instance, data=data, partial=instance is not None)
                if not serializer.is_valid():
                    raise ValidationError({'entry': n, 'errors': serializer.errors})
                serializer.save()
                if instance is None:
                    created += 1
                else:
                    updated += 1

        body = {'status': 'ok', 'created': created, 'updated': updated}
        if skipped:
            body['skipped'] = skipped
        return Response(body, status=status.HTTP_200_OK)


QUALITIES = ('legendary', 'superior', 'good', 'average', 'poor')

SCORE_LIVE = (
    ('Exp', 'exp'), ('Money', 'money'), ('Bank', 'bank'), ('Quests', 'quests'),
    ('Arch foe', 'arch_foe'), ('Best kill', 'best_kill'), ('Best solo', 'best_solo'),
    ('Hps', 'hp'), ('Sps', 'sp'), ('Gps', 'gp'), ('Hunted by', 'hunted_by'),
    ('Wimpy', 'wimpy'), ('Defense', 'defense'),
    ('You are', 'you_are_hp'), ('You are', 'you_are_sp'), ('You are', 'you_are_gp'),
    ('Resistances', 'resistances'),
)


def _score_details(character, live):
    """[[label, value], ...] for the page: my[score]'s fields, then score_live's, in score's order."""
    out = []
    if character.level:
        out.append(['Level', f'{character.level_title} ({character.level})'.strip()])
    if character.guild:
        out.append(['Guild', f'{character.guild} ({character.guild_level})' if character.guild_level else character.guild])
    for label, value in (('Age', character.age), ('Status', character.status), ('Expl', character.explore),
                         ('Kills', character.kills), ('Deaths', character.deaths), ('Circle', character.circle)):
        if value not in (None, ''):
            out.append([label, f'{value:,}' if isinstance(value, int) else value])
    for label, key in SCORE_LIVE:
        value = live.get(key, '')
        if key in ('hp', 'sp', 'gp') and value:
            maximum = live.get(f'{key}_max', '')
            value = f'{value} / {maximum}' if maximum else value
        if value:
            out.append([label, ' '.join(value.split())])
    return out


def _with_item_links(profile):
    """Give each equipment and inventory line the item it is: item (an id, when one item has
    that name) and items (how many do). The page links one to the item, several to a list."""
    exact, loose = item_match.index_items()
    for row in profile['equipment']:
        row['item_id'], row['items'] = item_match.match(row['item'], exact, loose)
    for row in profile['inventory']:
        row['item_id'], row['items'] = item_match.match(row['name'], exact, loose)
    return profile


class CharacterDetail(viewsets.ViewSet):
    """The characters 3kpi has data for: from apiPostCharacter, eternal powers and satchels.

    /api/characters/ lists them. /api/characters/<name>/ is one character's page:
    their profile (score, stats, equipment, inventory), eternal powers, and their
    satchel with one row per component (a count for each quality, and the
    component's levels). Names match without regard to case. A POST is
    3kdb's apiPostCharacter.
    """
    lookup_value_regex = r'[^/]+'

    def list(self, request):
        eternal = set(models.Eternal_Powers.objects.values_list('character', flat=True))
        satchel = dict(
            models.Crafting_Satchel.objects.values('character').annotate(n=Count('id')).values_list('character', 'n')
        )
        profiles = {c.name: c for c in models.Character.objects.all()}
        names = sorted(eternal | set(satchel) | set(profiles), key=str.lower)
        return Response([
            {
                'name': name,
                'has_eternal_powers': name in eternal,
                'satchel_entries': satchel.get(name, 0),
                'level': profiles[name].level if name in profiles else None,
                'guild': profiles[name].guild if name in profiles else '',
            }
            for name in names
        ])

    # apiPostCharacter: each part it carries (the score fields, and stats_N, eq_N and inv_N
    # lines) replaces what's stored for that part. Equipment and inventory are replaced as
    # a whole, so they always show what the character has now
    def create(self, request, *args, **kwargs):
        if not (request.user and request.user.is_authenticated):
            raise NotAuthenticated()
        data = _payload(request)
        name = str(data.get('name', '')).strip().lower()
        if not name:
            raise ValidationError({'name': ['This field is required.']})
        now = timezone.now()
        parts = []

        with transaction.atomic():
            character, created = models.Character.objects.get_or_create(name=name)

            if str(data.get('has_score', '')) == '1':
                for field in ('level_title', 'guild', 'guild_level', 'status', 'age', 'explore', 'circle'):
                    setattr(character, field, str(data.get(field, '')).strip()[:100])
                for field in ('level', 'kills', 'deaths'):
                    try:
                        setattr(character, field, int(str(data.get(field, '')).replace(',', '')))
                    except ValueError:
                        setattr(character, field, None)
                # The rest of score, from 3kdb's score_live (score_exp, score_bank ...), in the game's order
                live = {key[len('score_'):]: str(value).strip() for key, value in data.items()
                        if key.startswith('score_') and not key[len('score_'):].isdigit()}
                if live:
                    character.title = live.get('title', '')[:255]
                    character.score_details = _score_details(character, live)
                character.score_updated = now
                parts.append('score')

            score_lines = character_parse.numbered(data, 'score')
            if score_lines:
                title, details = character_parse.parse_score(score_lines)
                character.title = title[:255]
                character.score_details = details
                found = dict(details)
                # Fill in what 3kdb's my[score] didn't send
                level = re.match(r'(.*?)\s*\((\d+)\)$', found.get('Level', ''))
                if level and not character.level:
                    character.level_title, character.level = level.group(1), int(level.group(2))
                guild = re.match(r'(.*?)\s*\(([^()]+)\)$', found.get('Guild', ''))
                if guild and not character.guild:
                    character.guild, character.guild_level = guild.group(1), guild.group(2)
                for label, field in (('Age', 'age'), ('Status', 'status'), ('Expl', 'explore')):
                    if found.get(label) and not getattr(character, field):
                        setattr(character, field, found[label][:100])
                for label, field in (('Kills', 'kills'), ('Deaths', 'deaths')):
                    if found.get(label) and getattr(character, field) is None:
                        try:
                            setattr(character, field, int(found[label].replace(',', '')))
                        except ValueError:
                            pass
                character.score_updated = now
                if 'score' not in parts:
                    parts.append('score')

            gs_lines = character_parse.numbered(data, 'gs')
            if gs_lines:
                gs_lines = [item_parse._indent(str(l)) for l in gs_lines]
                screens = character_parse.guild_screens(gs_lines)
                every = [line for screen in screens for line in screen['lines']]
                character.guild_score = character_parse.parse_guild_score(every)
                # Every guild's screens are laid out their own way, so keep what the game showed, a screen at a time
                character.guild_score['lines'] = every
                character.guild_score['screens'] = screens
                character.guild_score_updated = now
                parts.append('guild score')

            msk_lines = character_parse.numbered(data, 'msk')
            if msk_lines:
                character.mskills = character_parse.parse_mskills([item_parse._indent(str(l)) for l in msk_lines])
                character.mskills_updated = now
                parts.append('mskills')

            stats = character_parse.parse_stats(character_parse.numbered(data, 'stats'))
            if stats:
                for field, value in stats.items():
                    setattr(character, field, value)
                character.stats_updated = now
                parts.append('stats')

            eq_lines = character_parse.numbered(data, 'eq')
            if eq_lines:
                items, resistances = character_parse.parse_equipment(eq_lines)
                character.equipment.all().delete()
                models.CharacterEquipment.objects.bulk_create([
                    models.CharacterEquipment(character=character, position=n, slot=slot[:50], item=item[:255])
                    for n, (slot, item) in enumerate(items, 1)
                ])
                character.resistances = resistances[:255]
                character.equipment_updated = now
                parts.append(f'equipment ({len(items)})')

            inv_lines = character_parse.numbered(data, 'inv')
            if inv_lines:
                items, coins, encumbrance = character_parse.parse_inventory(inv_lines)
                character.inventory.all().delete()
                models.CharacterInventory.objects.bulk_create([
                    models.CharacterInventory(character=character, position=n, quantity=it['quantity'],
                                              name=it['name'][:255], kept=it['kept'], state=it['state'][:100])
                    for n, it in enumerate(items, 1)
                ])
                character.coins = coins
                character.encumbrance = encumbrance[:100]
                character.inventory_updated = now
                parts.append(f'inventory ({len(items)})')

            character.save()

        body = {'status': 'created' if created else 'updated', 'id': character.pk, 'parts': parts}
        return Response(body, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)

    @action(detail=True, methods=['get'])
    def visited(self, request, pk=None):
        """The areas this character has been in, with how many of each area's rooms, most first."""
        rows = (models.RoomVisit.objects.filter(character=str(pk).lower(), room__parent_area__isnull=False)
                .values('room__parent_area', 'room__parent_area__name', 'room__parent_area__room_count')
                .annotate(visited=Count('room', distinct=True), last=Max('last_seen')))
        out = [{'area_id': r['room__parent_area'], 'area': r['room__parent_area__name'], 'visited': r['visited'],
                'rooms': r['room__parent_area__room_count'] or r['visited'], 'last_seen': r['last']} for r in rows]
        out.sort(key=lambda a: (-a['visited'], a['area']))
        return Response(out)

    def retrieve(self, request, pk=None):
        eternal = models.Eternal_Powers.objects.filter(character__iexact=pk).first()
        rows = list(
            models.Crafting_Satchel.objects.filter(character__iexact=pk)
            .select_related('component').order_by('component__component_name')
        )
        profile = models.Character.objects.filter(name__iexact=pk).prefetch_related('equipment', 'inventory').first()
        if eternal is None and not rows and profile is None:
            raise NotFound(f"No character named '{pk}'")

        satchel = {}
        for row in rows:
            entry = satchel.setdefault(row.component_id, {
                'component': row.component.component_name,
                'min_level': row.component.min_level,
                'max_level': row.component.max_level,
                **{q: 0 for q in QUALITIES},
                'total': 0,
            })
            if row.component_quality in QUALITIES:
                entry[row.component_quality] += row.quantity or 0
            entry['total'] += row.quantity or 0

        name = profile.name if profile else eternal.character if eternal else rows[0].character
        return Response({
            'name': name,
            'profile': _with_item_links(serializers.CharacterSerializer(profile).data) if profile else None,
            'eternal_powers': serializers.EternalPowersSerializer(eternal).data if eternal else None,
            'satchel': list(satchel.values()),
        })
