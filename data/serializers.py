from rest_framework import serializers
from .models import *

class EternalPowersSerializer(serializers.ModelSerializer):
    class Meta:
        model = Eternal_Powers
        fields = ('id', 'character', 'details', 'hmheal', 'destroy', 'divine_insight', 'duplicate_creature', 'duplicate_item', 'embiggen', 'energy_well', 'enlarge', 'farsight', 'fry', 'hasten', 'heal', 'heightened_awareness', 'immortality', 'pick_pocket', 'protection', 'quicken', 'redact', 'refresh_area', 'refresh_item', 'reset_dungeon', 'resurrect', 'shred', 'summon', 'teleport', 'unload_room', 'reload_item', 'cooldown_hmheal', 'cooldown_destroy', 'cooldown_divine_insight', 'cooldown_duplicate_creature', 'cooldown_duplicate_item', 'cooldown_embiggen', 'cooldown_energy_well', 'cooldown_enlarge', 'cooldown_farsight', 'cooldown_fry', 'cooldown_hasten', 'cooldown_heal', 'cooldown_heightened_awareness', 'cooldown_immortality', 'cooldown_pick_pocket', 'cooldown_protection', 'cooldown_quicken', 'cooldown_redact', 'cooldown_refresh_area', 'cooldown_refresh_item', 'cooldown_reset_dungeon', 'cooldown_resurrect', 'cooldown_shred', 'cooldown_summon', 'cooldown_teleport', 'cooldown_unload_room', 'cooldown_reload_item')

class ItemSerializer(serializers.ModelSerializer):

    class Meta:
        model = Item
        fields = ('id', 'parent_monster', 'parent_area', 'parent_room', 'short', 'type', 'classification', 'description', 'slot', 'weight', 'unbreakable', 'cursed', 'standard_resist_range', 'block', 'hp_regen', 'sp_regen', 'hp_drain', 'sp_drain', 'ftouchable', 'transmutable', 'duplicable', 'bind_on_pickup', 'bind_on_equip', 'legendary', 'stats_str', 'stats_con', 'stats_int', 'stats_wis', 'stats_dex', 'stats_cha', 'smd', 'specials', 'edged', 'blunt', 'fire', 'ice', 'acid', 'electricity', 'mind', 'energy', 'poison', 'radiation',
                  'weapon_skill', 'level_required', 'exceptionally_balanced', 'condition', 'kind', 'value', 'lore',
                  'hit_bonus', 'wc_total', 'ac_total', 'ac_slot_max', 'value_coins', 'value_tier', 'durability_pct',
                  'durability_tier', 'weapon_tier', 'protection_tier', 'compared_tier', 'smd_tier', 'enchanted',
                  'special_attacks', 'reactive', 'sustained', 'on_wear', 'on_wield', 'cannot_duplicate', 'crafted',
                  'composition', 'gemchant', 'mod', 'skill_adj', 'stat_adj')


class ItemListSerializer(serializers.ModelSerializer):
    """An item as the items table shows it: the numbers to sort by, where it's from and how often
    it's been seen. Without its description and lore, which only its own page shows. Needs the
    sightings prefetched with their room's area and monster, as ItemDetail's list does."""
    area_name = serializers.SerializerMethodField()
    from_name = serializers.SerializerMethodField()
    rooms_seen = serializers.SerializerMethodField()
    times_seen = serializers.SerializerMethodField()

    class Meta:
        model = Item
        fields = ('id', 'short', 'type', 'classification', 'slot', 'weight', 'kind', 'weapon_skill', 'level_required',
                  'wc_total', 'ac_total', 'hit_bonus', 'smd', 'value_coins', 'value_tier', 'durability_pct',
                  'stats_str', 'stats_con', 'stats_int', 'stats_wis', 'stats_dex', 'stats_cha',
                  'edged', 'blunt', 'fire', 'ice', 'acid', 'electricity', 'mind', 'energy', 'poison', 'radiation',
                  'legendary', 'enchanted', 'cursed', 'unbreakable', 'crafted', 'bind_on_pickup', 'bind_on_equip',
                  'area_name', 'from_name', 'rooms_seen', 'times_seen')

    @staticmethod
    def _sightings(item):
        return list(item.sightings.all())

    def get_area_name(self, item):
        """Its own area, else the area it's been seen in most."""
        if item.parent_area_id:
            return item.parent_area.name
        counts = {}
        for s in self._sightings(item):
            if s.room.parent_area:
                counts[s.room.parent_area.name] = counts.get(s.room.parent_area.name, 0) + s.times_seen
        return max(counts, key=counts.get) if counts else None

    def get_from_name(self, item):
        """The monster it's from, else one seen carrying it, else 'floor' when it's only been on the floor."""
        if item.parent_monster_id:
            return item.parent_monster.short
        seen = self._sightings(item)
        carriers = sorted({s.monster.short for s in seen if s.monster})
        if carriers:
            return carriers[0] if len(carriers) == 1 else f'{carriers[0]} +{len(carriers) - 1}'
        return 'floor' if seen else None

    def get_rooms_seen(self, item):
        return len({s.room_id for s in self._sightings(item)})

    def get_times_seen(self, item):
        return sum(s.times_seen for s in self._sightings(item))


class ItemDetailSerializer(ItemSerializer):
    """One item, with the names of where it was found and its other versions (same name, other stats)."""
    monster = serializers.CharField(source='parent_monster.short', default=None, read_only=True)
    room = serializers.CharField(source='parent_room.room_short', default=None, read_only=True)
    roomID = serializers.IntegerField(source='parent_room.roomID', default=None, read_only=True)
    area = serializers.CharField(source='parent_area.name', default=None, read_only=True)
    versions = serializers.SerializerMethodField()
    seen = serializers.SerializerMethodField()

    class Meta(ItemSerializer.Meta):
        fields = ItemSerializer.Meta.fields + ('monster', 'room', 'roomID', 'area', 'versions', 'seen')

    def get_seen(self, item):
        """The rooms it's been seen in, on the floor or carried by a monster, most recent first."""
        return [{'roomID': s.room.roomID, 'room': s.room.room_short, 'area': s.room.parent_area.name if s.room.parent_area else None,
                 'monster': s.monster.short if s.monster else None, 'times_seen': s.times_seen, 'last_seen': s.last_seen}
                for s in item.sightings.select_related('room__parent_area', 'monster').order_by('-last_seen')]

    def get_versions(self, item):
        others = Item.objects.filter(short__iexact=item.short).exclude(pk=item.pk).order_by('id')
        return [{'id': o.id, 'short': o.short, 'slot': o.slot, 'classification': o.classification} for o in others]


class AreaSerializer(serializers.ModelSerializer):
    # With ?counts=1: monsters posted from it and rooms with something seen in them
    monsters = serializers.IntegerField(read_only=True, required=False)
    rooms_seen = serializers.IntegerField(read_only=True, required=False)

    class Meta:
        model = Area
        fields = ('id', 'name', 'realm', 'dungeon', 'wizard', 'room_count', 'monsters', 'rooms_seen')

class RoomSerializer(serializers.ModelSerializer):
    class Meta:
        model = Room
        fields = ('id', 'roomID', 'parent_area', 'room_short', 'room_exits', 'room_long')

class MonsterSightingSerializer(serializers.ModelSerializer):
    """A room a monster was seen in, with enough about the room to show it."""
    roomID = serializers.IntegerField(source='room.roomID', read_only=True)
    room_short = serializers.CharField(source='room.room_short', read_only=True)
    area = serializers.CharField(source='room.parent_area.name', default=None, read_only=True)

    class Meta:
        model = MonsterSighting
        fields = ('room', 'roomID', 'room_short', 'area', 'times_seen', 'most_at_once', 'first_seen', 'last_seen')


class MonsterSerializer(serializers.ModelSerializer):
    # How widely it's been seen: the number of rooms, and the sightings across all of them
    rooms_seen = serializers.IntegerField(read_only=True)
    times_seen = serializers.IntegerField(read_only=True)
    area_name = serializers.CharField(source='parent_area.name', default=None, read_only=True)
    threat = serializers.SerializerMethodField()
    race = serializers.SerializerMethodField()
    alignment = serializers.SerializerMethodField()
    # From its fights (see MonsterViewSet.get_queryset): kills, coins, class, xp, rounds and damage. Averages are rounded
    kills = serializers.IntegerField(read_only=True, default=0)
    coins_avg = serializers.SerializerMethodField()
    coins_max = serializers.IntegerField(read_only=True, default=None)
    class_max = serializers.IntegerField(read_only=True, default=None)
    xp_avg = serializers.SerializerMethodField()
    xp_max = serializers.IntegerField(read_only=True, default=None)
    rounds_avg = serializers.SerializerMethodField()
    damage_dealt_avg = serializers.SerializerMethodField()
    damage_received_avg = serializers.SerializerMethodField()
    # How many different things it's been seen carrying
    items_carried = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Monster
        fields = ('id', 'parent_area', 'parent_room', 'short', 'short_name', 'description', 'size', 'notes', 'scaler',
                  'rooms_seen', 'times_seen', 'area_name', 'threat', 'race', 'alignment', 'kills', 'coins_avg',
                  'coins_max', 'class_max', 'xp_avg', 'xp_max', 'rounds_avg', 'damage_dealt_avg', 'damage_received_avg',
                  'items_carried')

    def get_threat(self, mob):
        return (mob.lore or {}).get('threat')

    def get_race(self, mob):
        return (mob.lore or {}).get('race')

    def get_alignment(self, mob):
        return (mob.lore or {}).get('alignment')

    @staticmethod
    def _rounded(mob, key, places=0):
        v = getattr(mob, key, None)
        return None if v is None else round(v, places) if places else round(v)

    def get_coins_avg(self, mob):
        return self._rounded(mob, 'coins_avg')

    def get_xp_avg(self, mob):
        return self._rounded(mob, 'xp_avg')

    def get_rounds_avg(self, mob):
        return self._rounded(mob, 'rounds_avg', 1)

    def get_damage_dealt_avg(self, mob):
        return self._rounded(mob, 'damage_dealt_avg')

    def get_damage_received_avg(self, mob):
        return self._rounded(mob, 'damage_received_avg')


class MonsterDetailSerializer(MonsterSerializer):
    """One monster, with its area, lore, every room it's been seen in (most-seen first) and what
    it's been seen carrying."""
    sightings = MonsterSightingSerializer(many=True, read_only=True)
    area = serializers.CharField(source='parent_area.name', default=None, read_only=True)
    carries = serializers.SerializerMethodField()

    class Meta(MonsterSerializer.Meta):
        fields = MonsterSerializer.Meta.fields + ('area', 'lore', 'lore_updated', 'evaluation', 'evaluation_updated',
                                                  'impression', 'impression_updated', 'scan', 'scan_updated',
                                                  'sightings', 'carries', 'fights')

    fights = serializers.SerializerMethodField()

    def get_fights(self, mob):
        """How fights with it have gone: averages and bests over every kill, and the last few."""
        rows = list(mob.fights.all())
        if not rows:
            return {'count': 0, 'recent': []}

        def avg(key):
            vals = [getattr(r, key) for r in rows if getattr(r, key) is not None]
            return round(sum(vals) / len(vals)) if vals else None

        def best(key, fn):
            vals = [getattr(r, key) for r in rows if getattr(r, key) is not None]
            return fn(vals) if vals else None
        classes = [r.monster_class for r in rows if r.monster_class]
        return {
            'count': len(rows),
            'rounds_avg': avg('rounds'), 'rounds_best': best('rounds', min),
            'damage_dealt_avg': avg('damage_dealt'), 'damage_received_avg': avg('damage_received'),
            'xp_avg': avg('xp'), 'xp_best': best('xp', max), 'gxp_avg': avg('gxp'), 'coins_avg': avg('coins'),
            'attacks_avg': avg('attacks_melee'), 'specials_avg': avg('attacks_special'), 'dodges_avg': avg('dodges'),
            'class': classes[0] if classes else None,
            'recent': [{'character': r.character, 'killer': r.killer, 'rounds': r.rounds, 'damage_dealt': r.damage_dealt,
                        'damage_received': r.damage_received, 'xp': r.xp, 'coins': r.coins, 'fought_at': r.fought_at}
                       for r in rows[:5]],
        }

    def get_carries(self, mob):
        seen = {}
        for s in mob.item_sightings.all():
            one = seen.setdefault(s.name_key, {'name': s.name, 'item': s.item_id, 'times_seen': 0})
            one['times_seen'] += s.times_seen
            one['item'] = one['item'] or s.item_id
        return sorted(seen.values(), key=lambda x: x['name'].lower())

class MonsterAttackSerializer(serializers.ModelSerializer):
    class Meta:
        model = Monster_AttackType
        fields = ('id', 'parent_monster', 'damage_type', 'attack_type')

class CraftingComponentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Crafting_Component
        fields = ('id', 'component_name', 'min_level', 'max_level')

class SatchelSerializer(serializers.ModelSerializer):
    class Meta:
        model = Crafting_Satchel
        fields = ('id', 'character', 'component', 'quantity', 'component_quality')


class CharacterEquipmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = CharacterEquipment
        fields = ('slot', 'item')


class CharacterInventorySerializer(serializers.ModelSerializer):
    class Meta:
        model = CharacterInventory
        fields = ('quantity', 'name', 'kept', 'state')


class CharacterSerializer(serializers.ModelSerializer):
    """A character's score and stats, with their equipment and inventory."""
    equipment = CharacterEquipmentSerializer(many=True, read_only=True)
    inventory = CharacterInventorySerializer(many=True, read_only=True)

    class Meta:
        model = Character
        exclude = ('id',)


class RoomExitSerializer(serializers.ModelSerializer):
    to_short = serializers.CharField(source='to_room.room_short', default=None, read_only=True)
    to_area = serializers.CharField(source='to_room.parent_area.name', default=None, read_only=True)
    to_area_id = serializers.IntegerField(source='to_room.parent_area_id', default=None, read_only=True)

    class Meta:
        model = RoomExit
        fields = ('name', 'command', 'direction', 'to_vnum', 'to_short', 'to_area', 'to_area_id')


class RoomPageSerializer(serializers.ModelSerializer):
    """A room with its area, its exits and where they go, and the monsters seen in it."""
    area = serializers.CharField(source='parent_area.name', default=None, read_only=True)
    exits = RoomExitSerializer(many=True, read_only=True)
    monsters = serializers.SerializerMethodField()
    items = serializers.SerializerMethodField()
    visits = serializers.SerializerMethodField()

    class Meta:
        model = Room
        fields = ('id', 'roomID', 'parent_area', 'area', 'room_short', 'room_long', 'room_note', 'room_data',
                  'room_symbol', 'room_color', 'room_flags', 'room_details', 'exits', 'monsters', 'items', 'visits')

    @staticmethod
    def _seen(sighting):
        return {'name': sighting.name, 'type': sighting.item_type, 'item': sighting.item_id,
                'times_seen': sighting.times_seen, 'last_seen': sighting.last_seen}

    def get_visits(self, room):
        return [{'character': v.character, 'times': v.times, 'last_seen': v.last_seen}
                for v in room.visits.order_by('-last_seen')]

    def get_monsters(self, room):
        """The monsters seen here, most often seen first, each with what it was seen carrying here."""
        carried = {}
        for s in room.item_sightings.all():
            if s.monster_id:
                carried.setdefault(s.monster_id, []).append(self._seen(s))
        return [{'id': s.monster_id, 'short': s.monster.short, 'times_seen': s.times_seen, 'most_at_once': s.most_at_once,
                 'last_seen': s.last_seen, 'carries': carried.get(s.monster_id, [])}
                for s in room.monster_sightings.select_related('monster').order_by('-times_seen', 'monster__short')]

    def get_items(self, room):
        """Items seen on the floor here."""
        return [self._seen(s) for s in room.item_sightings.all() if not s.monster_id]
