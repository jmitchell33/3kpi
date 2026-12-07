import hashlib
import json

from django.db import models
from django.utils import timezone


def _normalize(value):
    """Text compares without regard to case or spacing, so 'A  Zombie' and 'a zombie' match."""
    if isinstance(value, str):
        return ' '.join(value.split()).lower()
    return value


def make_fingerprint(values):
    """A short, fixed-length key for 'the same thing', from the values that define it."""
    raw = json.dumps([_normalize(v) for v in values], default=str)
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


# What makes two monsters "the same monster": the same name and description in the same area.
# Many monsters share a name (zombies, orcs), so the name alone isn't enough. The room isn't
# part of it, because monsters wander
def monster_fingerprint(mob):
    return make_fingerprint([mob.parent_area_id, mob.short, mob.description])


# What makes two items "the same item": its name, description, type, slot, weight, the level to
# use it and its weapon skill. Everyone who examines it sees these the same way. Its numbers
# (resistances, stat bonuses, SMD) aren't part of it: whether examine shows them depends on the
# poster's Appraisal, and only a bard's lore shows the rest, so a post with numbers and one
# without are still the same item. Numbers are details a later post fills in or updates.
# Two copies that differ only in rolled numbers share a record, the last numbers posted win.
# When a field is added to Item, decide whether it belongs here; if it does, stored items'
# fingerprints need working out again in that migration
ITEM_IDENTITY_FIELDS = (
    'short', 'description', 'type', 'slot', 'weight', 'level_required', 'weapon_skill',
)


def item_fingerprint(item):
    values = [getattr(item, name) for name in ITEM_IDENTITY_FIELDS]
    # An area's own version of an item (see Item.variant_area) is another item. Shared items have
    # none, and their fingerprint is worked out as it always was
    if getattr(item, 'variant_area_id', None):
        values.append(('variant_area', item.variant_area_id))
    return make_fingerprint(values)

DAMAGE_CHOICES = (
    ('edged', 'edged'),
    ('blunt', 'blunt'),
    ('fire', 'fire'),
    ('ice', 'ice'),
    ('acid', 'acid'),
    ('electricity', 'electricity'),
    ('mind', 'mind'),
    ('energy', 'energy'),
    ('poison', 'poison'),
    ('radiation', 'radiation')
)

COMPONENT_QUALITY_CHOICES = (
    ('legendary', 'legendary'),
    ('superior', 'superior'),
    ('good', 'good'),
    ('average', 'average'),
    ('poor', 'poor'),
)

ATTACK_TYPE_CHOICES = (
    ('Normal', 'Normal'),
    ('Special', 'Special')
)

WEIGHT_CHOICES = (
    ("It looks very light.", "It looks very light."),
    ("It looks light.", "It looks light."),
    ("It doesn't look too heavy.", "It doesn't look too heavy."),
    ("It looks heavy.", "It looks heavy."),
    ("It looks very heavy.", "It looks very heavy."),
    ("It would take considerable effort to lift this.", "It would take considerable effort to lift this."),
    ("You'll most likely herniate a disc lifting this.", "You'll most likely herniate a disc lifting this.")
)

ITEM_CLASSIFICATION = (
    ('Normal', 'Normal'),
    ('Legendary', 'Legendary'),
    ('World Drop', 'World Drop'),
    ('Guild Artifact', 'Guild Artifact')
)

ITEM_SLOT = (
    ('Object', 'Object'),
    ('Weapon', 'Weapon'),
    ('Wand', 'Wand'),
    ('Head', 'Head'),
    ('Around neck', 'Around neck'),
    ('Heavy Body', 'Heavy Body'),
    ('Upper body', 'Upper body'),
    ('On legs', 'On legs'),
    ('Light body', 'Light body'),
    ('Hands', 'Hands'),
    ('Feet', 'Feet'),
    ('On fingers', 'On fingers'),
    ('Shield', 'Shield'),
    ('Other', 'Other'),
    ('Magical', 'Magical'),
    ('Unknown', 'Unknown'),
    ('Cloak', 'Cloak'),
    ('Ring', 'Ring'),
    ('Armour', 'Armour'),
    ('Other', 'Other'),
    ('Amulet', 'Amulet'),
    ('Helmet', 'Helmet'),
    ('Gloves', 'Gloves'),
    ('Boots', 'Boots'),
    ('Headband', 'Headband'),
)

ITEM_MUD_TYPE = (
    ('i','i'),
    ('a','a'),
    ('w', 'w'),
    ('o', 'o'),
)

REALM_CHOICES = (
    ('Chaos', 'Chaos'),
    ('Fantasy', 'Fantasy'),
    ('Science,', 'Science'),
    ('Pinnacle', 'Pinnacle')
)

class Area(models.Model):
    name = models.CharField(max_length=255, blank=False)
    wizard = models.CharField(max_length=255, blank=True)
    realm = models.CharField(choices=REALM_CHOICES, max_length=100, blank=True)
    dungeon = models.BooleanField(default=False)
    room_count = models.IntegerField(blank=True, null=True)

    def __str__(self):
        return self.name

class Room(models.Model):
    # The room's vnum in 3kdb's shared map. One record per room: posting it again updates it
    roomID = models.IntegerField(blank=True, null=True, unique=True)
    parent_area = models.ForeignKey(Area, related_name='area_rooms', on_delete=models.CASCADE, blank=True, null=True)
    room_short = models.CharField(max_length=255, blank=True)
    room_exits = models.CharField(max_length=255, blank=True)
    room_long = models.TextField(blank=True)
    # From 3kdb's map (manage.py load_map): its note (cot, shop), data, symbol and TinTin's room flags
    room_note = models.CharField(max_length=255, blank=True)
    room_data = models.TextField(blank=True)
    room_symbol = models.CharField(max_length=50, blank=True)
    # TinTin's color for the room on the map, like <138> (bold yellow)
    room_color = models.CharField(max_length=10, blank=True)
    room_flags = models.IntegerField(default=0)
    # What examining and searching the room's nouns turned up: {"nouns": {"statue": {"look": "...", "search": "..."}},
    # "revealed": ["A small key"]} for items that turned up on the floor after
    room_details = models.JSONField(default=dict, blank=True)
    # When 3kdb last posted this room from the game. Empty for rooms only the map knows: not seen yet
    last_seen = models.DateTimeField(null=True, blank=True, db_index=True)

    def __str__(self):
        return self.room_short


class RoomExit(models.Model):
    """A way out of a room, from 3kdb's map. direction is TinTin's: n 1, e 2, s 4, w 8, u 16, d 32,
    and the diagonals add up (ne 3). Exits like enter or pause game have none (0)."""
    room = models.ForeignKey(Room, related_name='exits', on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    command = models.CharField(max_length=255, blank=True)
    to_vnum = models.IntegerField()
    to_room = models.ForeignKey(Room, related_name='entrances', on_delete=models.SET_NULL, null=True, blank=True)
    direction = models.IntegerField(default=0)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.room_id} {self.name} -> {self.to_vnum}'

class Monster(models.Model):
    parent_area = models.ForeignKey(Area, related_name='area_monsters', on_delete=models.CASCADE, blank=True, null=True)
    parent_room = models.ForeignKey(Room, related_name='room_monsters', on_delete=models.CASCADE, blank=True, null=True)
    short = models.CharField(max_length=255, blank=False)
    description = models.TextField(blank=True)
    size = models.IntegerField(blank=True, null=True)
    notes = models.TextField(blank=True)
    scaler = models.IntegerField(blank=True, null=True)
    # The name the game calls it in a fight (You hit Vesperia 4 times ...), seen when its short didn't
    # give a word to attack it by. Not part of what makes it this monster
    short_name = models.CharField(max_length=100, blank=True)
    # A bard's lore of it: {"race", "threat", "alignment", "inventory", "enhancements": [[label, value]],
    # "lines": [as the game shows them]}. Not part of what makes it this monster
    lore = models.JSONField(default=dict, blank=True)
    lore_updated = models.DateTimeField(null=True, blank=True)
    # A bard's thought wave of it: {"offense": [lines], "withstand", "best", "weakest", "ac": {"Edged": 7, ...},
    # "ac_seen": {"Edged": [7, 8]}, "waves": how many}
    evaluation = models.JSONField(default=dict, blank=True)
    evaluation_updated = models.DateTimeField(null=True, blank=True)
    # A Psicorps psychic impression of it: {"offense": {"filled", "of"}, "melee": {"Jagged": {...}},
    # "defense": {"Jagged": "|----"}, "attributes": {label: value}, "rating", "ratings_seen", "lines",
    # "impressions": how many}
    impression = models.JSONField(default=dict, blank=True)
    impression_updated = models.DateTimeField(null=True, blank=True)
    # A Gentech bio scan of it: {"name", "fields": {"Overall": 470, "ATK": 490, "Accuracy": "90%", "Fear": true,
    # "Alignment": "Neut", ...}, "damage": ["Toxin", "Disruptive"], "overall_seen", "lines", "scans": how many}
    scan = models.JSONField(default=dict, blank=True)
    scan_updated = models.DateTimeField(null=True, blank=True)
    # Set on save from monster_fingerprint(). Seeing the same monster again updates this row
    fingerprint = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)

    def compute_fingerprint(self):
        return monster_fingerprint(self)

    def save(self, *args, **kwargs):
        self.fingerprint = self.compute_fingerprint()
        super().save(*args, **kwargs)

    def __str__(self):
        return '%a (Sclr: %a)' % (self.short, self.scaler)

class MonsterSighting(models.Model):
    """A room a monster has been seen in.

    One row per monster and room. Seeing it in that room again counts up
    times_seen, so a monster's sightings show whether it lives in one room
    (unique), turns up in a few (rare) or all over (common).
    """
    monster = models.ForeignKey(Monster, related_name='sightings', on_delete=models.CASCADE)
    room = models.ForeignKey(Room, related_name='monster_sightings', on_delete=models.CASCADE)
    times_seen = models.PositiveIntegerField(default=1)
    # The most copies of it seen in the room at one time (five zombies is 5)
    most_at_once = models.PositiveIntegerField(default=1)
    first_seen = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['monster', 'room'], name='one_sighting_per_monster_and_room'),
        ]
        ordering = ['-times_seen', 'room__roomID']

    def __str__(self):
        return f'{self.monster.short} in room {self.room.roomID} ({self.times_seen}x)'


class Monster_AttackType(models.Model):
    parent_monster = models.ForeignKey(Monster, related_name='monster_damage_types', on_delete=models.CASCADE, blank=True, null=True)
    damage_type = models.CharField(choices=DAMAGE_CHOICES, max_length=50, blank=True)
    attack_type = models.CharField(choices=ATTACK_TYPE_CHOICES, max_length=50, blank=True)

class Item(models.Model):
    parent_monster = models.ForeignKey(Monster, related_name='monster_items', on_delete=models.CASCADE, blank=True, null=True)
    parent_area = models.ForeignKey(Area, related_name='area_items', on_delete=models.CASCADE, blank=True, null=True)
    parent_room = models.ForeignKey(Room, related_name='room_items', on_delete=models.CASCADE, blank=True, null=True)
    # Set when this area's copy of an item has other numbers than the copy found elsewhere (The Land
    # v2.0's bigger versions of The Land's items): this area's version, an item of its own. Empty for
    # an item that's the same wherever it's found
    variant_area = models.ForeignKey(Area, related_name='variant_items', on_delete=models.CASCADE, blank=True, null=True)
    short = models.CharField(max_length=255, blank=False)
    description = models.TextField(blank=True)
    type = models.CharField(choices=ITEM_MUD_TYPE, max_length=10, blank=True)
    classification = models.CharField(choices=ITEM_CLASSIFICATION, max_length=20, blank=True)
    slot = models.CharField(choices=ITEM_SLOT, max_length=100, blank=True)
    weight = models.CharField(choices=WEIGHT_CHOICES, max_length=255, blank=True)
    unbreakable = models.BooleanField(default=False, blank=False)
    cursed = models.BooleanField(default=False, blank=False)
    standard_resist_range = models.BooleanField(default=True, blank=True)
    block = models.IntegerField(null=True)
    hp_regen = models.IntegerField(null=True)
    sp_regen = models.IntegerField(null=True)
    hp_drain = models.IntegerField(null=True)
    sp_drain = models.IntegerField(null=True)
    ftouchable = models.BooleanField(default=False, blank=False)
    transmutable = models.BooleanField(default=False, blank=False)
    duplicable = models.BooleanField(default=False, blank=False)
    bind_on_pickup = models.BooleanField(default=False, blank=False)
    bind_on_equip = models.BooleanField(default=False, blank=False)
    legendary = models.BooleanField(default=False, blank=False)
    stats_str = models.IntegerField(null=True)
    stats_con = models.IntegerField(null=True)
    stats_int = models.IntegerField(null=True)
    stats_wis = models.IntegerField(null=True)
    stats_dex = models.IntegerField(null=True)
    stats_cha = models.IntegerField(null=True)
    # Special melee defense: the % chance to dodge melee attacks while it's worn (lore's SMD: line,
    # +5.0% shows as 5.0). Empty when it isn't known
    smd = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    specials = models.TextField(blank=True)
    edged = models.IntegerField(null=True)
    blunt = models.IntegerField(null=True)
    fire = models.IntegerField(null=True)
    ice = models.IntegerField(null=True)
    acid = models.IntegerField(null=True)
    electricity = models.IntegerField(null=True)
    mind = models.IntegerField(null=True)
    energy = models.IntegerField(null=True)
    poison = models.IntegerField(null=True)
    radiation = models.IntegerField(null=True)
    # From examine: the weapon skill it uses (mace), the level to wield or wear it, and whether
    # it's exceptionally balanced. condition is how worn this copy was (pristine, heightened)
    weapon_skill = models.CharField(max_length=50, blank=True)
    level_required = models.IntegerField(null=True, blank=True)
    exceptionally_balanced = models.BooleanField(default=False)
    condition = models.CharField(max_length=50, blank=True)
    # From a bard's lore: its Type (mace, gloves), its Value, and the rest of what lore says:
    # {"quality": [...], "breakdown": [[label, value]], "enhancements": [[label, value]], "legend": "..."}
    kind = models.CharField(max_length=100, blank=True)
    value = models.CharField(max_length=100, blank=True)
    lore = models.JSONField(default=dict, blank=True)

    # Lore's quality notes and enhancements, each a field of its own so items can be filtered by
    # them. The tiers follow "info lore categories" (worst to best). data/item_parse.py fills them
    hit_bonus = models.IntegerField(null=True, blank=True)
    wc_total = models.IntegerField(null=True, blank=True)
    ac_total = models.IntegerField(null=True, blank=True)
    ac_slot_max = models.IntegerField(null=True, blank=True)
    value_coins = models.BigIntegerField(null=True, blank=True)
    value_tier = models.CharField(max_length=50, blank=True)
    durability_pct = models.IntegerField(null=True, blank=True)
    durability_tier = models.CharField(max_length=50, blank=True)
    weapon_tier = models.CharField(max_length=50, blank=True)
    protection_tier = models.CharField(max_length=50, blank=True)
    compared_tier = models.CharField(max_length=50, blank=True)
    smd_tier = models.CharField(max_length=50, blank=True)
    enchanted = models.BooleanField(default=False)
    special_attacks = models.BooleanField(default=False)
    reactive = models.BooleanField(default=False)
    sustained = models.BooleanField(default=False)
    on_wear = models.BooleanField(default=False)
    on_wield = models.BooleanField(default=False)
    cannot_duplicate = models.BooleanField(default=False)
    crafted = models.BooleanField(default=False)
    composition = models.CharField(max_length=255, blank=True)
    gemchant = models.CharField(max_length=255, blank=True)
    mod = models.CharField(max_length=255, blank=True)
    skill_adj = models.CharField(max_length=255, blank=True)
    stat_adj = models.CharField(max_length=255, blank=True)
    # Set on save from item_fingerprint(). Seeing the same item again updates this row
    fingerprint = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)

    def compute_fingerprint(self):
        return item_fingerprint(self)

    def save(self, *args, **kwargs):
        self.fingerprint = self.compute_fingerprint()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.short

class Crafting_Component(models.Model):
    # Lower case, without apostrophes, the way 3kdb sends names (tigers eye). Not a fixed list:
    # 3kdb adds a new one with apiPostComponent, from its Minimum and Trivial Skill
    component_name = models.CharField(max_length=100, blank=False, unique=True)
    min_level = models.IntegerField(null=False)
    max_level = models.IntegerField(null=False)

    def __str__(self) -> str:
        return '%a' % (self.component_name)
    
class Crafting_Satchel(models.Model):
    character = models.CharField(max_length=255, blank=False)
    component = models.ForeignKey(Crafting_Component, related_name = 'satchel_components', on_delete=models.CASCADE, blank=True, null=True)
    quantity = models.IntegerField(null=True)
    component_quality = models.CharField(choices=COMPONENT_QUALITY_CHOICES, max_length=50, blank=False)

    def __str__(self) -> str:
        return '%a (Qty: %a)' % (self.component.component_name, self.quantity)

class Eternal_Powers(models.Model):
    character = models.CharField(max_length=255, blank=False)
    # Each power's tier, energy and full cooldown: {"fry": {"tier": "6", "energy": "25", "cooldown": "1.2h"}}
    details = models.JSONField(default=dict, blank=True)
    hmheal = models.BooleanField(default=False)
    destroy = models.BooleanField(default=False)
    divine_insight = models.BooleanField(default=False)
    duplicate_creature = models.BooleanField(default=False)
    duplicate_item = models.BooleanField(default=False)
    embiggen = models.BooleanField(default=False)
    energy_well = models.BooleanField(default=False)
    enlarge = models.BooleanField(default=False)
    farsight = models.BooleanField(default=False)
    fry = models.BooleanField(default=False)
    hasten = models.BooleanField(default=False)
    heal = models.BooleanField(default=False)
    heightened_awareness = models.BooleanField(default=False)
    immortality = models.BooleanField(default=False)
    pick_pocket = models.BooleanField(default=False)
    protection = models.BooleanField(default=False)
    quicken = models.BooleanField(default=False)
    redact = models.BooleanField(default=False)
    refresh_area = models.BooleanField(default=False)
    refresh_item = models.BooleanField(default=False)
    reset_dungeon = models.BooleanField(default=False)
    resurrect = models.BooleanField(default=False)
    shred = models.BooleanField(default=False)
    summon = models.BooleanField(default=False)
    teleport = models.BooleanField(default=False)
    unload_room = models.BooleanField(default=False)
    reload_item = models.BooleanField(default=False)
    cooldown_hmheal = models.DateTimeField(blank=True, null=True)
    cooldown_destroy = models.DateTimeField(blank=True, null=True)
    cooldown_divine_insight = models.DateTimeField(blank=True, null=True)
    cooldown_duplicate_creature = models.DateTimeField(blank=True, null=True)
    cooldown_duplicate_item = models.DateTimeField(blank=True, null=True)
    cooldown_embiggen = models.DateTimeField(blank=True, null=True)
    cooldown_energy_well = models.DateTimeField(blank=True, null=True)
    cooldown_enlarge = models.DateTimeField(blank=True, null=True)
    cooldown_farsight = models.DateTimeField(blank=True, null=True)
    cooldown_fry = models.DateTimeField(blank=True, null=True)
    cooldown_hasten = models.DateTimeField(blank=True, null=True)
    cooldown_heal = models.DateTimeField(blank=True, null=True)
    cooldown_heightened_awareness = models.DateTimeField(blank=True, null=True)
    cooldown_immortality = models.DateTimeField(blank=True, null=True)
    cooldown_pick_pocket = models.DateTimeField(blank=True, null=True)
    cooldown_protection = models.DateTimeField(blank=True, null=True)
    cooldown_quicken = models.DateTimeField(blank=True, null=True)
    cooldown_redact = models.DateTimeField(blank=True, null=True)
    cooldown_refresh_area = models.DateTimeField(blank=True, null=True)
    cooldown_refresh_item = models.DateTimeField(blank=True, null=True)
    cooldown_reset_dungeon = models.DateTimeField(blank=True, null=True)
    cooldown_resurrect = models.DateTimeField(blank=True, null=True)
    cooldown_shred = models.DateTimeField(blank=True, null=True)
    cooldown_summon = models.DateTimeField(blank=True, null=True)
    cooldown_teleport = models.DateTimeField(blank=True, null=True)
    cooldown_unload_room = models.DateTimeField(blank=True, null=True)
    cooldown_reload_item = models.DateTimeField(blank=True, null=True)    

    def __str__(self):
        return self.character


STATS = ('strength', 'dexterity', 'wisdom', 'intelligence', 'constitution', 'charisma', 'max_hp', 'max_sp')


class Character(models.Model):
    """A character's score, guild score, stats, equipment and inventory, from 3kdb's apiPostCharacter.

    Each part has its own updated time, since a post can carry only some parts.
    The text fields are kept as the game shows them (explore 1,234, age 12 days).
    """
    name = models.CharField(max_length=64, unique=True)

    # From score
    level = models.IntegerField(null=True, blank=True)
    level_title = models.CharField(max_length=100, blank=True)
    guild = models.CharField(max_length=100, blank=True)
    guild_level = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=100, blank=True)
    age = models.CharField(max_length=100, blank=True)
    explore = models.CharField(max_length=50, blank=True)
    kills = models.IntegerField(null=True, blank=True)
    deaths = models.IntegerField(null=True, blank=True)
    circle = models.CharField(max_length=50, blank=True)
    # The rest of score as the game shows it: the title line, and every label and value
    # in order ([["Exp", "11,444,046,127,104"], ["Bank", "149,683,108"], ...])
    title = models.CharField(max_length=255, blank=True)
    score_details = models.JSONField(default=list, blank=True)
    score_updated = models.DateTimeField(null=True, blank=True)

    # From guild score (gs): {"title": ..., "fields": [["Guild Level", "101"], ...]}.
    # Each guild lays it out its own way, so it's kept as label and value pairs
    guild_score = models.JSONField(default=dict, blank=True)
    guild_score_updated = models.DateTimeField(null=True, blank=True)

    # From mskills: {"lines": [as the game shows them], "points_left", "points_total",
    # "skills": [{"path": "Adventuring/Packing/Carrying", "have": 5, "max": 5}, ...]}
    mskills = models.JSONField(default=dict, blank=True)
    mskills_updated = models.DateTimeField(null=True, blank=True)

    # From stats: the value with everything on, and the real (base) value
    strength = models.IntegerField(null=True, blank=True)
    strength_real = models.IntegerField(null=True, blank=True)
    dexterity = models.IntegerField(null=True, blank=True)
    dexterity_real = models.IntegerField(null=True, blank=True)
    wisdom = models.IntegerField(null=True, blank=True)
    wisdom_real = models.IntegerField(null=True, blank=True)
    intelligence = models.IntegerField(null=True, blank=True)
    intelligence_real = models.IntegerField(null=True, blank=True)
    constitution = models.IntegerField(null=True, blank=True)
    constitution_real = models.IntegerField(null=True, blank=True)
    charisma = models.IntegerField(null=True, blank=True)
    charisma_real = models.IntegerField(null=True, blank=True)
    max_hp = models.IntegerField(null=True, blank=True)
    max_hp_real = models.IntegerField(null=True, blank=True)
    max_sp = models.IntegerField(null=True, blank=True)
    max_sp_real = models.IntegerField(null=True, blank=True)
    stats_updated = models.DateTimeField(null=True, blank=True)

    # From eq: the Resistances line (High High ...)
    resistances = models.CharField(max_length=255, blank=True)
    equipment_updated = models.DateTimeField(null=True, blank=True)

    # From the end of the inventory: 81050 coins, and the load line (You are collapsing under your load)
    coins = models.BigIntegerField(null=True, blank=True)
    encumbrance = models.CharField(max_length=100, blank=True)
    inventory_updated = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name


class CharacterEquipment(models.Model):
    """One thing worn or wielded, from eq. Replaced as a set on each post."""
    character = models.ForeignKey(Character, related_name='equipment', on_delete=models.CASCADE)
    position = models.PositiveIntegerField()
    slot = models.CharField(max_length=50)
    item = models.CharField(max_length=255)

    class Meta:
        ordering = ['position']

    def __str__(self):
        return f'{self.slot}: {self.item}'


class CharacterInventory(models.Model):
    """One line of the inventory (i). Replaced as a set on each post.

    kept is the * the game puts in front of kept items. state is the part in
    brackets at the end that says how it's used (worn, wielded, worn on hands).
    """
    character = models.ForeignKey(Character, related_name='inventory', on_delete=models.CASCADE)
    position = models.PositiveIntegerField()
    quantity = models.PositiveIntegerField(default=1)
    name = models.CharField(max_length=255)
    kept = models.BooleanField(default=False)
    state = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ['position']
        verbose_name_plural = 'character inventory'

    def __str__(self):
        return f'{self.quantity} {self.name}'


def component_key(name):
    """A component's name the way satchels store it: lower case, no apostrophes (tigers eye)."""
    return ' '.join(str(name).replace("'", '').lower().split())


class Recipe(models.Model):
    """Something to craft and what goes into it, for the crafting bench.

    kind is what it is (gem for now, armour and farm items to come). Gem recipes come
    from 3kdb's modules/crafting/data.tin, loaded with manage.py load_recipes.
    """
    kind = models.CharField(max_length=30)
    name = models.CharField(max_length=150)
    min_level = models.IntegerField(null=True, blank=True)
    max_level = models.IntegerField(null=True, blank=True)
    effect = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ['kind', 'min_level', 'name']
        constraints = [models.UniqueConstraint(fields=['kind', 'name'], name='one_recipe_per_kind_and_name')]

    def __str__(self):
        return f'{self.name} ({self.kind})'


class RecipeIngredient(models.Model):
    """One thing a recipe needs. The component is by name (component_key), so a recipe can name
    one that isn't in the components list yet, and still finds it in satchels once it's posted."""
    recipe = models.ForeignKey(Recipe, related_name='ingredients', on_delete=models.CASCADE)
    position = models.PositiveIntegerField(default=0)
    name = models.CharField(max_length=100)
    component = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField(default=1)

    class Meta:
        ordering = ['position']

    def save(self, *args, **kwargs):
        self.component = component_key(self.name)
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.quantity} {self.name}'


class ItemSighting(models.Model):
    """An item seen in a room: on the floor, or carried by a monster there (monster set).

    By name, since a room or a monster's look only gives the name. item is the stored item of
    that name (one that was examined), when there is one, and is filled in once one is posted.
    Seeing it there again counts up times_seen.
    """
    room = models.ForeignKey(Room, related_name='item_sightings', on_delete=models.CASCADE)
    monster = models.ForeignKey(Monster, related_name='item_sightings', on_delete=models.CASCADE, null=True, blank=True)
    name = models.CharField(max_length=255)
    # The name as item_match.normalize has it, for finding the item it is
    name_key = models.CharField(max_length=255, db_index=True)
    item_type = models.CharField(max_length=5, blank=True)
    item = models.ForeignKey(Item, related_name='sightings', on_delete=models.SET_NULL, null=True, blank=True)
    times_seen = models.PositiveIntegerField(default=1)
    first_seen = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['name_key']
        constraints = [models.UniqueConstraint(fields=['room', 'monster', 'name_key'], nulls_distinct=False,
                                               name='one_item_sighting_per_room_monster_name')]

    def __str__(self):
        return f'{self.name} in {self.room_id}'


class RoomVisit(models.Model):
    """A character has been in a room: each room post from 3kdb names the character it came from."""
    room = models.ForeignKey(Room, related_name='visits', on_delete=models.CASCADE)
    character = models.CharField(max_length=100, db_index=True)
    times = models.PositiveIntegerField(default=1)
    first_seen = models.DateTimeField(default=timezone.now)
    last_seen = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=['room', 'character'], name='one_visit_per_room_character')]


class MonsterFight(models.Model):
    """One kill of a monster, from 3kdb's death report: how long it took, the damage each way, what it paid out."""
    monster = models.ForeignKey(Monster, related_name='fights', on_delete=models.CASCADE)
    character = models.CharField(max_length=100, blank=True)
    killer = models.CharField(max_length=100, blank=True)
    rounds = models.IntegerField(null=True, blank=True)
    damage_dealt = models.BigIntegerField(null=True, blank=True)
    damage_received = models.BigIntegerField(null=True, blank=True)
    xp = models.BigIntegerField(null=True, blank=True)
    gxp = models.BigIntegerField(null=True, blank=True)
    coins = models.BigIntegerField(null=True, blank=True)
    monster_class = models.BigIntegerField(null=True, blank=True)
    attacks_melee = models.IntegerField(null=True, blank=True)
    attacks_special = models.IntegerField(null=True, blank=True)
    dodges = models.IntegerField(null=True, blank=True)
    room = models.ForeignKey(Room, related_name='fights', on_delete=models.SET_NULL, null=True, blank=True)
    fought_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ['-fought_at']

