import json

from django.db import transaction
from rest_framework import status, viewsets
from rest_framework.exceptions import ValidationError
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
                room = models.Room.objects.filter(roomID=int(vnum)).first()
            except (TypeError, ValueError):
                room = None
                warnings.append(f"roomID '{vnum}' is not a number")
            else:
                if room:
                    data[room_field] = room.pk
                else:
                    warnings.append(f"No room with roomID {vnum}")

    if monster:
        short = data.get('monster_short')
        data['parent_monster'] = None
        if short not in (None, ''):
            mob = models.Monster.objects.filter(short=short).first()
            if mob:
                data['parent_monster'] = mob.pk
            else:
                warnings.append(f"No monster with short '{short}'")

    return warnings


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

    def create(self, request, *args, **kwargs):
        data = _payload(request)
        warnings = _resolve_parents(data, monster=True)
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        return _result(serializer.save(), created=True, warnings=warnings)


class MonsterDetail(viewsets.ModelViewSet):
    queryset = models.Monster.objects.all()
    serializer_class = serializers.MonsterSerializer

    def create(self, request, *args, **kwargs):
        data = _payload(request)
        warnings = _resolve_parents(data)
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        return _result(serializer.save(), created=True, warnings=warnings)


class AreaDetail(viewsets.ModelViewSet):
    queryset = models.Area.objects.all()
    serializer_class = serializers.AreaSerializer


class RoomDetail(viewsets.ModelViewSet):
    queryset = models.Room.objects.all()
    serializer_class = serializers.RoomSerializer

    def create(self, request, *args, **kwargs):
        data = _payload(request)
        # roomID is the room's own field here, so only the area is looked up
        warnings = _resolve_parents(data, room_field=None)
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        return _result(serializer.save(), created=True, warnings=warnings)


class MonsterAttackDetail(viewsets.ModelViewSet):
    queryset = models.Monster_AttackType.objects.all()
    serializer_class = serializers.MonsterAttackSerializer


class CraftingComponentDetail(viewsets.ReadOnlyModelViewSet):
    queryset = models.Crafting_Component.objects.all()
    serializer_class = serializers.CraftingComponentSerializer


class CraftingSatchelDetail(viewsets.ModelViewSet):
    queryset = models.Crafting_Satchel.objects.all()
    serializer_class = serializers.SatchelSerializer

    # A post is the whole satchel as a list, one entry per component and quality.
    # Each entry updates the matching row or makes a new one. If any entry is bad
    # nothing is saved, and the reply says which entry and why
    def create(self, request, *args, **kwargs):
        entries = request.data
        if not isinstance(entries, list):
            raise ValidationError({'detail': 'Expected a list of satchel entries.'})

        created = updated = 0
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
                    raise ValidationError({'entry': n, 'detail': f"Unknown component '{name}'"})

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

        return Response({'status': 'ok', 'created': created, 'updated': updated}, status=status.HTTP_200_OK)
