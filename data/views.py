import json

from django.db import IntegrityError, transaction
from django.db.models import Count, F, Sum, Value
from django.db.models.functions import Coalesce, Greatest
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from . import models, serializers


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


def _save_or_merge(serializer, model):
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
        if value is not None and getattr(existing, field + '_id', None) != value.pk:
            setattr(existing, field, value)
            changed.append(field)
    if changed:
        existing.save(update_fields=changed)
    return existing, False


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


class ItemDetail(viewsets.ModelViewSet):
    queryset = models.Item.objects.all()
    serializer_class = serializers.ItemSerializer

    # The same item posted again (same name and stats) updates where it was seen, see _save_or_merge
    def create(self, request, *args, **kwargs):
        data = _payload(request)
        warnings = _resolve_parents(data, monster=True)
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        item, created = _save_or_merge(serializer, models.Item)
        return _result(item, created=created, warnings=warnings)


class MonsterDetail(viewsets.ModelViewSet):
    serializer_class = serializers.MonsterSerializer

    # Every monster comes with how many rooms it's been seen in and how many times in all.
    # One monster (/api/monster/<id>/) also lists those rooms
    def get_queryset(self):
        mobs = models.Monster.objects.annotate(
            rooms_seen=Count('sightings', distinct=True),
            times_seen=Coalesce(Sum('sightings__times_seen'), 0),
        ).order_by('id')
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
        warnings = _resolve_parents(data)
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        mob, created = _save_or_merge(serializer, models.Monster)
        _record_sighting(mob, data.get('parent_room'), data.get('copies'))
        return _result(mob, created=created, warnings=warnings)


class AreaDetail(viewsets.ModelViewSet):
    queryset = models.Area.objects.all()
    serializer_class = serializers.AreaSerializer


class RoomDetail(viewsets.ModelViewSet):
    queryset = models.Room.objects.all()
    serializer_class = serializers.RoomSerializer

    # One record per roomID: posting a room that's already stored updates it
    def create(self, request, *args, **kwargs):
        data = _payload(request)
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

                name = str(entry.get('component', '')).lower()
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


class CharacterDetail(viewsets.ViewSet):
    """The characters 3kpi has data for, taken from their eternal powers and satchels.

    /api/characters/ lists them. /api/characters/<name>/ is one character's page:
    their eternal powers, and their satchel with one row per component (a count
    for each quality, and the component's levels). Names match without regard
    to case.
    """
    lookup_value_regex = r'[^/]+'

    def list(self, request):
        eternal = set(models.Eternal_Powers.objects.values_list('character', flat=True))
        satchel = dict(
            models.Crafting_Satchel.objects.values('character').annotate(n=Count('id')).values_list('character', 'n')
        )
        names = sorted(eternal | set(satchel), key=str.lower)
        return Response([
            {'name': name, 'has_eternal_powers': name in eternal, 'satchel_entries': satchel.get(name, 0)}
            for name in names
        ])

    def retrieve(self, request, pk=None):
        eternal = models.Eternal_Powers.objects.filter(character__iexact=pk).first()
        rows = list(
            models.Crafting_Satchel.objects.filter(character__iexact=pk)
            .select_related('component').order_by('component__component_name')
        )
        if eternal is None and not rows:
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

        return Response({
            'name': eternal.character if eternal else rows[0].character,
            'eternal_powers': serializers.EternalPowersSerializer(eternal).data if eternal else None,
            'satchel': list(satchel.values()),
        })
