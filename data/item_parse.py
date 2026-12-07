"""Turn the raw lines of examine and (for bards) lore into an item's fields.

3kdb's apiPostItem sends examine's lines as exa_1, exa_2 ... and lore's as
lore_1, lore_2 ..., with the spaces at the start of each line taken off. The
parsing is here, where it can be tested, rather than in TinTin.
"""
import re

RESISTS = ('edged', 'blunt', 'fire', 'ice', 'acid', 'electricity', 'mind', 'energy', 'poison', 'radiation')
WEIGHTS = (
    "It looks very light.", "It looks light.", "It doesn't look too heavy.", "It looks heavy.", "It looks very heavy.",
    "It would take considerable effort to lift this.", "You'll most likely herniate a disc lifting this.",
)
# The slots an item can have on 3kpi, and the lore Type (or examine word) that means each
SLOT_WORDS = {
    'helmet': 'Helmet', 'helm': 'Helmet', 'hat': 'Helmet', 'headband': 'Headband',
    'amulet': 'Amulet', 'necklace': 'Amulet', 'pendant': 'Amulet', 'ring': 'Ring',
    'cloak': 'Cloak', 'gloves': 'Gloves', 'gauntlets': 'Gloves', 'boots': 'Boots',
    'shield': 'Shield', 'armour': 'Armour', 'armor': 'Armour', 'wand': 'Wand',
}

# Lines about this copy of the item and its owner (or your skill), not the item itself
PERSONAL = re.compile(r'(is fated to you\.$|^You are fully attuned|^You sense this item is not original|'
                      r'^This item is bound to you\.$|^This looks like it will wear out|^This looks the same as when you put it on|^This armor has: The mark of|'
                      r'^You need your Appraisal skill raised|for a player of your level\.$|'
                      r'^Your Eternal instincts sense)')
# Lines that say something about the item, never part of its description. They go in specials
SPECIAL = re.compile(r'^(It has |It appears to be |Equip Sets:|This weapon has |This armor has )')
# 3kdb writes a line's indent as ~I18~ in front (18 spaces), since TinTin's lists trim leading spaces
INDENT = re.compile(r'^~I(\d{1,3})~')


def _indent(line):
    return INDENT.sub(lambda m: ' ' * int(m.group(1)), line)


STATE = re.compile(r'\s*\(((?:worn|wielded|held|lit|unlit|equipped)[^()]*)\)$', re.I)
CONDITION = re.compile(r'^(?:The|This) (.+?) (?:is|are) in (\w[\w-]*) condition\.$')
RESIST_PART = re.compile(r'(-?\d+)\s+(edged|blunt|fire|ice|acid|electric(?:ity)?|mind|energy|poison|radiation)\b', re.I)
WC_PART = re.compile(r'(-?\d+)\s*\((\w+)\)')
LABEL = re.compile(r'^([A-Z][A-Za-z /\']*?):\s+(.+)$')
INDENTED = re.compile(r'^([A-Za-z][A-Za-z /\']*?)\s*:\s*(.+)$')
# Lore lines its values up: Type: and Value: at 12 characters, the enhancements at 14
# ("Hit Bonus:    +50", "On Wield:     May ..."). A line laid out any other way (a prompt, a
# report another script printed at that moment) isn't part of the lore
LORE_LABEL = re.compile(r'^([A-Z][A-Za-z /\']*?:)(\s+)(\S.*)$')
LORE_COLUMN = {'top': 12, 'enhancements': 14}


def _lore_label(line, section):
    m = LORE_LABEL.match(line)
    if not m or len(m.group(1)) + len(m.group(2)) != LORE_COLUMN[section]:
        return None
    return m.group(1)[:-1].strip(), ' '.join(m.group(3).split())


def item_name(line):
    """The item's name from examine's first line: no *, no (wielded) or (worn on hands)."""
    name = line.strip().lstrip('*').strip()
    if name.endswith('.'):
        name = name[:-1].rstrip()
    m = STATE.search(name)
    return name[:m.start()].rstrip() if m else name


def _resist_name(word):
    word = word.lower()
    return 'electricity' if word.startswith('electric') else word


def parse_examine(lines):
    """A dict of Item fields from examine's lines.

    The first line is the name. The lines after it are the description, until
    the first line that says something about the item (its condition, level,
    resistances and so on). Lines about the item that aren't read into a field
    go in specials. Lines about this copy (fated to you, a duplicate) are left out.
    """
    # Each line as it came, so the description keeps its layout (leading spaces, ASCII art)
    raw_lines = [_indent(l).rstrip() for l in lines if l.strip()]
    if not raw_lines:
        return {}
    # A long name wraps onto the next line: join lines while a bracket is still open
    name, rest = raw_lines[0].strip(), raw_lines[1:]
    while rest and (name.count('(') > name.count(')') or name.count('[') > name.count(']')):
        name += ' ' + rest.pop(0).strip()
    out = {'short': item_name(name)}
    desc, specials, in_desc = [], [], True
    weapon = armour = False

    for raw in rest:
        line = raw.strip()
        if line in WEIGHTS:
            out['weight'] = line
            break
        if PERSONAL.search(line):
            in_desc = False
            continue
        if SPECIAL.match(line) and not RESIST_PART.search(line) and line != 'This armor has the following resistances:'                 and not line.startswith('This armor has a non-standard'):
            in_desc = False
            specials.append(line)
            continue
        known = True
        m = CONDITION.match(line)
        if m:
            out['condition'] = m.group(2)
            word = m.group(1).lower()
            if word == 'weapon':
                weapon = True
            elif word in SLOT_WORDS:
                out.setdefault('slot', SLOT_WORDS[word])
                armour = True
        elif line.startswith("This weapon's classifications:"):
            weapon = True
            for value, kind in WC_PART.findall(line):
                if kind.lower() in RESISTS or kind.lower().startswith('electric'):
                    out[_resist_name(kind)] = int(value)
        elif RESIST_PART.search(line) and not RESIST_PART.sub('', line).strip():
            armour = True
            for value, kind in RESIST_PART.findall(line):
                out[_resist_name(kind)] = int(value)
        elif m := re.match(r'^This weapon gains benefits from your (.+?) weapon skill\.$', line):
            weapon = True
            out['weapon_skill'] = m.group(1)
        elif line == 'This weapon is exceptionally balanced.':
            out['exceptionally_balanced'] = True
        elif m := re.match(r'^You must be level (\d+) to (?:wield|wear|use)', line):
            out['level_required'] = int(m.group(1))
        elif line == 'It looks unbreakable.':
            out['unbreakable'] = True
        elif line == 'This item is legendary and you cannot possess more than one.':
            out['legendary'] = True
            out['classification'] = 'Legendary'
        elif re.match(r'^This appears to be an artifact for the .+ guild\.$', line):
            out['classification'] = 'Guild Artifact'
        elif line == 'This item will bind to you when equipped.':
            out['bind_on_equip'] = True
        elif line == 'This armor provides special defense against melee attacks.':
            # No number here, lore's SMD: line has the %. Kept as a special so a non-bard sees it
            armour = True
            known = False
        elif m := re.match(r'^Block chance\s*:\s*~?(\d+)%', line):
            out['block'] = int(m.group(1))
        elif line == 'This armor has a non-standard resistance range.':
            out['standard_resist_range'] = False
            armour = True
        elif line == 'This armor has the following resistances:':
            armour = True
        else:
            known = False

        if known:
            in_desc = False
        elif in_desc:
            desc.append(raw)
        else:
            specials.append(line)

    # One line per line of the game's text. Trailing spaces go, leading ones (indents) stay
    out['description'] = '\n'.join(desc)
    if specials:
        out['specials'] = '\n'.join(specials)
    if weapon:
        out['type'] = 'w'
        out.setdefault('slot', 'Weapon')
    elif armour:
        out['type'] = 'a'
    return out


def parse_lore(lines):
    """(lore, fields) from lore's lines.

    lore is what the item page shows: {"type", "value", "quality": [notes],
    "breakdown": [[label, value]], "enhancements": [[label, value]], "legend"}.
    fields are Item fields lore settles: kind (its Type), value, and a weapon's
    class per damage type when examine didn't give them.
    """
    lore = {'type': '', 'value': '', 'quality': [], 'breakdown': [], 'enhancements': [], 'legend': ''}
    legend, section = [], 'top'
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith('You carefully study'):
            continue
        m = re.match(r'^---\s*(.+?)\s*---$', line)
        if m:
            title = m.group(1).lower()
            section = title if title in ('quality', 'enhancements', 'legend') else section
            continue
        if section == 'legend':
            legend.append(line)
            continue
        found = _lore_label(line, section) if section in LORE_COLUMN else None
        if section == 'top' and found and found[0] in ('Type', 'Value'):
            lore[found[0].lower()] = found[1]
        elif section == 'quality':
            m2 = INDENTED.match(line)
            if m2 and len(m2.group(1).split()) <= 2 and not line.endswith(':'):
                lore['breakdown'].append([m2.group(1).strip(), ' '.join(m2.group(2).split())])
            else:
                lore['quality'].append(line)
        elif section == 'enhancements' and found:
            lore['enhancements'].append(list(found))
        elif section == 'enhancements':
            # The enhancements are one unbroken run. The first line that isn't one (a prompt, say)
            # ends them, and anything after is left out unless a new --- section --- starts
            section = 'after'
    lore['legend'] = ' '.join(legend)

    fields = {}
    if lore['type']:
        fields['kind'] = lore['type'][:100]
    if lore['value']:
        fields['value'] = lore['value'][:100]
    for label, value in lore['enhancements']:
        m = re.match(r'^\+?(-?\d+(?:\.\d+)?)%', value) if label == 'SMD' else None
        if m:
            fields['smd'] = m.group(1)
    for label, value in lore['breakdown']:
        kind = _resist_name(label)
        if kind in RESISTS and re.fullmatch(r'-?\d+', value):
            fields.setdefault(kind, int(value))
    fields.update(lore_fields(lore))
    return lore, fields


# ---- Lore's enhancements and quality notes as fields of their own, so items can be filtered by them.
# The tiers follow "info lore categories", worst first.

# Fields only a bard's lore gives. They aren't part of what makes an item that item, and a later
# lore post fills them in on a stored item
LORE_FIELDS = (
    'lore', 'kind', 'value', 'smd',
    'hit_bonus', 'wc_total', 'ac_total', 'ac_slot_max', 'value_coins', 'value_tier', 'durability_pct',
    'durability_tier', 'weapon_tier', 'protection_tier', 'compared_tier', 'smd_tier',
    'enchanted', 'special_attacks', 'reactive', 'sustained', 'on_wear', 'on_wield', 'cannot_duplicate',
    'crafted', 'composition', 'gemchant', 'mod', 'skill_adj', 'stat_adj',
    'stats_str', 'stats_con', 'stats_int', 'stats_wis', 'stats_dex', 'stats_cha',
)

PROTECTION = {
    "This armor's protection is negligible.": 'negligible', 'This is hardly an armor.': 'hardly an armor',
    'This armor offers trivial protection.': 'trivial', 'This armor offers minor protection.': 'minor',
    'This armor offers modest protection.': 'modest', 'This armor offers respectable protection.': 'respectable',
    'This armor offers strong protection.': 'strong', 'This armor is exceptional tier!': 'exceptional',
    'This armor is of masterwork quality!': 'masterwork',
}
SMD_TIERS = (
    ('very cumbersome', 'very cumbersome'), ('slightly cumbersome', 'slightly cumbersome'), ('cumbersome', 'cumbersome'),
    ('a slight chance', 'slight'), ('a moderate chance', 'moderate'), ('a notable chance', 'notable'),
    ('an excellent chance', 'excellent'), ('the maximum chance', 'maximum'), ('an off-the-charts chance', 'off-the-charts'),
)
STAT_WORDS = {'str': 'stats_str', 'con': 'stats_con', 'int': 'stats_int', 'wis': 'stats_wis', 'dex': 'stats_dex', 'cha': 'stats_cha'}


def lore_fields(lore):
    """Item fields from parsed lore: numbers, tiers, yes/no flags and texts."""
    out = {}
    for note in lore.get('quality', []):
        if m := re.match(r'^Armour Class breakdown \(total: (-?\d+) / (\d+) slot max', note):
            out['ac_total'], out['ac_slot_max'] = int(m.group(1)), int(m.group(2))
        elif m := re.match(r'^Weapon Class breakdown \(total: (-?\d+)\)', note):
            out['wc_total'] = int(m.group(1))
        elif note in PROTECTION:
            out['protection_tier'] = PROTECTION[note]
        elif m := re.match(r'^Compared to other .+?, this one is (.+?)[.!]$', note):
            out['compared_tier'] = m.group(1)
        elif note == "It's hardly a weapon.":
            out['weapon_tier'] = 'hardly a weapon'
        elif m := re.match(r'^An? (\w+) weapon\b', note):
            out['weapon_tier'] = m.group(1).lower()
        elif 'chance to dodge melee attacks' in note or 'cumbersome when equipped' in note:
            out['smd_tier'] = next((t for words, t in SMD_TIERS if words in note), '')

    for label, text in lore.get('breakdown', []):
        if label == 'SMD' and (m := re.match(r'^\+?(-?\d+(?:\.\d+)?)%', text)):
            out['smd'] = m.group(1)

    value = lore.get('value', '')
    if m := re.match(r'^([\d,]+) coins\s*\((.+)\)$', value):
        out['value_coins'], out['value_tier'] = int(m.group(1).replace(',', '')), m.group(2)
    elif value:
        out['value_tier'] = value

    flags = {'Enchantment': 'enchanted', 'Attacks': 'special_attacks', 'Reactive': 'reactive',
             'Sustained': 'sustained', 'On Wear': 'on_wear', 'On Wield': 'on_wield', 'Crafted': 'crafted'}
    texts = {'Composition': 'composition', 'Gemchant': 'gemchant', 'Mod': 'mod', 'Skill Adj': 'skill_adj', 'Stat Adj': 'stat_adj'}
    for label, text in lore.get('enhancements', []):
        if label in flags:
            out[flags[label]] = True
        if label in texts:
            out[texts[label]] = text[:255]
        if label == 'SMD' and (m := re.match(r'^\+?(-?\d+(?:\.\d+)?)%', text)):
            out['smd'] = m.group(1)
        elif label == 'Hit Bonus' and (m := re.match(r'^([+-]?\d+)', text)):
            out['hit_bonus'] = int(m.group(1))
        elif label == 'Uniqueness' and 'cannot be duplicated' in text:
            out['cannot_duplicate'] = True
        elif label == 'Cursed':
            out['cursed'] = True
        elif label == 'Binding':
            if 'equipped' in text:
                out['bind_on_equip'] = True
            if 'picked up' in text:
                out['bind_on_pickup'] = True
        elif label == 'Durability':
            if text.startswith('Unbreakable'):
                out['unbreakable'] = True
                out['durability_tier'] = 'unbreakable'
            else:
                m = re.match(r'^(.+?)\s*(?:\(([+-]?\d+)%\))?$', text)
                out['durability_tier'] = m.group(1)
                if m.group(2):
                    out['durability_pct'] = int(m.group(2))
        elif label == 'Stat Adj':
            totals = {}
            for amount, stat in re.findall(r'([+-]\d+)\s+(str|con|int|wis|dex|cha)\b', text.lower()):
                field = STAT_WORDS[stat]
                totals[field] = totals.get(field, 0) + int(amount)
            out.update(totals)
    return out


MOB_LORE_LINE = re.compile(r'^([A-Za-z][A-Za-z ]*?):\s*(.*)$')


def parse_monster_lore(lines):
    """A bard's lore of a monster:

        --- An undead turkey shuffling around ---
        Race:       None
        Threat:     trivial
        Condition:  unharmed (~100% health)
        --- Enhancements ---
        Damage:       blunt

    The fields above the Enhancements line by name, the ones under it in order. Condition is
    how hurt it was at that moment, so it's left out."""
    out, enhancements = {'lines': []}, False
    for raw in lines:
        line = raw.strip()
        if line.startswith('---'):
            if 'enhancement' in line.lower():
                enhancements = True
                out['enhancements'] = []
            out['lines'].append(line)
            continue
        m = MOB_LORE_LINE.match(line)
        if not m:
            continue
        label, value = m.group(1).strip(), m.group(2).strip()
        # How hurt it is and who it's fighting are that moment's, not the monster's
        if label.lower() in ('condition', 'fighting'):
            continue
        out['lines'].append(line)
        if enhancements:
            out['enhancements'].append([label, value])
        else:
            out[label.lower().replace(' ', '_')] = value
    return out


def merge_monster_lore(old, new):
    """The new lore, with "seen": every value each field has had across all the lores of this monster
    (one turkey hits with fire, the next edged), and "lored": how many lores that is."""
    seen = {k: list(v) for k, v in (old or {}).get('seen', {}).items()}
    # Lores from before seen was kept count too
    if old and not old.get('seen'):
        for key, value in _lore_pairs(old):
            seen.setdefault(key, [])
            if value not in seen[key]:
                seen[key].append(value)
    for key, value in _lore_pairs(new):
        seen.setdefault(key, [])
        if value not in seen[key]:
            seen[key].append(value)
    merged = dict(new)
    merged['seen'] = seen
    merged['lored'] = (old or {}).get('lored', 1 if old and old.get('lines') else 0) + 1
    return merged


def _lore_pairs(lore):
    for key, value in lore.items():
        if key not in ('lines', 'enhancements', 'seen', 'lored') and isinstance(value, str):
            yield key, value
    for label, value in lore.get('enhancements', []):
        yield 'enh:' + label, value


DAMAGE_TYPES = ('Edged', 'Blunt', 'Fire', 'Ice', 'Acid', 'Electric', 'Mind', 'Energy', 'Poison', 'Radiation')
TW_THIS = re.compile(r'^This (?:\S+ )?(?:has|attacks|is|will|can)\b')


def parse_thought_wave(lines, ac):
    """A bard's thought wave of a monster. lines are its evaluation lines (This None has God-Like
    knowledge and power. ... This None is most susceptible to Mind.), ac the armour out of 10 for
    each damage type, as 3kdb's bard eval worked them out from the defensive lines."""
    out = {'offense': [], 'ac': {}}
    for raw in lines:
        line = ' '.join(str(raw).split())
        m = re.match(r'^This \S+ (.*?)\.?$', line)
        if not m:
            continue
        said = m.group(1)
        best = re.match(r'is best defended against (\w+)', said)
        weak = re.match(r'is most susceptible to (\w+)', said)
        if best:
            out['best'] = best.group(1)
        elif weak:
            out['weakest'] = weak.group(1)
        elif said.startswith('can withstand'):
            out['withstand'] = said
        elif said.startswith('is best defended against') or said.startswith('is most susceptible to'):
            # Cut off before its damage type (an older 3kdb): nothing to keep
            continue
        else:
            out['offense'].append(said)
    for kind in DAMAGE_TYPES:
        try:
            value = int(str(ac.get(kind, '')).strip())
        except ValueError:
            continue
        if 0 < value <= 10:
            out['ac'][kind] = value
    return out


def merge_thought_wave(old, new):
    """The new thought wave, keeping every armour value and offensive line seen across waves."""
    old = old or {}
    seen = {k: list(v) for k, v in old.get('ac_seen', {}).items()}
    for kind, value in new.get('ac', {}).items():
        seen.setdefault(kind, [])
        if value not in seen[kind]:
            seen[kind].append(value)
    merged = dict(new)
    merged['ac_seen'] = {k: sorted(v) for k, v in seen.items()}
    merged['offense_seen'] = list(dict.fromkeys(old.get('offense_seen', []) + new.get('offense', [])))
    merged['waves'] = old.get('waves', 0) + 1
    return merged


# A Psicorps psychic impression, its lines without the -- borders:
#   Average Offensive Assault Risk ==============-----------
#   Optimum Melee Assault Risk Per Swing:
#    Jagged    ===========--------------
#   Defensive Capabilities:
#    Jagged    |----     Smooth    |----     Burning   <----
#   Basic attributes: Neutral
#   Overall Assessment Rating: 1926.28
PI_BAR = re.compile(r'^([=-]+)(\**)$')
PI_DEFENSE = re.compile(r'([A-Za-z]+)\s+([<>|=*-]{5})(?=\s|$)')


def _pi_bar(text):
    """{'filled': 14, 'of': 25} from a bar of = and -, or None. A bar ending in * runs off the end of the
    scale: over is True, and stars how many there were (=====***** for Lost Soul)."""
    m = PI_BAR.match(text.strip())
    if not m:
        return None
    bar = m.group(1)
    out = {'filled': bar.count('='), 'of': len(bar)}
    if m.group(2):
        out['over'] = True
        out['stars'] = len(m.group(2))
    return out


def parse_psychic_impression(lines):
    """A Psicorps psychic impression of a monster: its offensive risk as a bar, its melee risk per swing
    for each damage kind, its defence marks for each kind as the game draws them (<----, --|--), and its
    labelled attributes and the bar of each special attack (1 Putrid ===---), with the lines as sent."""
    out = {'melee': {}, 'defense': {}, 'attributes': {}, 'specials': [], 'lines': []}
    section = None
    for raw in lines:
        line = ' '.join(str(raw).split())
        if not line or set(line) <= {'=', '-'} or line.startswith('Psychic Impressions for'):
            continue
        out['lines'].append(line)
        m = re.match(r'^Average Offensive Assault Risk\s*(\S*)$', line)
        if m:
            out['offense'] = _pi_bar(m.group(1)) if m.group(1) else None
            section = None
            continue
        if line.startswith('Optimum Melee Assault Risk'):
            section = 'melee'
            continue
        if line.startswith('Defensive Capabilities'):
            section = 'defense'
            continue
        if section == 'melee':
            m = re.match(r'^([A-Za-z]+)\s+([=-]+\**)$', line)
            if m:
                out['melee'][m.group(1)] = _pi_bar(m.group(2))
                continue
        if section == 'defense':
            pairs = PI_DEFENSE.findall(line)
            if pairs:
                out['defense'].update(dict(pairs))
                continue
        m = re.match(r'^(\d+) ([A-Za-z]+)\s+([=-]+\**)$', line)
        if m:
            out['specials'].append({'n': int(m.group(1)), 'kind': m.group(2), 'risk': _pi_bar(m.group(3))})
            continue
        m = re.match(r'^([A-Za-z][A-Za-z ]*?):\s*(.+)$', line)
        if m:
            out['attributes'][m.group(1)] = m.group(2)
            section = None
    rating = out['attributes'].get('Overall Assessment Rating')
    if rating is not None:
        out['rating'] = rating
    return out


def merge_psychic_impression(old, new):
    """The new impression, keeping every rating seen and how many there have been."""
    old = old or {}
    merged = dict(new)
    ratings = list(old.get('ratings_seen', []))
    if new.get('rating') and new['rating'] not in ratings:
        ratings.append(new['rating'])
    merged['ratings_seen'] = ratings
    merged['impressions'] = old.get('impressions', 0) + 1
    return merged



# A Gentech bio scan, its lines as the game shows them:
#   [Bio Scanner: A Gardener               ]
#   [Overall:   470][ATK:   490][DEF:   442]
#   [Accuracy:  90%][     Toxin][Disruptive]
#   [Comp Bonus:     UltraMax     ]
#   [Of Enemies Scanned:   Top 10%]
#   [Anomalies]
#   [Fear: Y ] [Peace: Y ] [Slow: Y ]
#   [Stun: Y ] [Alignment: Neut ]
SCAN_BOX = re.compile(r'\[([^\[\]]*)\]')


def parse_bio_scan(lines):
    """A Gentech bio scan of a monster: each [Label: value] as a field (numbers as numbers, Y and N as
    true and false), the two damage kinds after its accuracy, and the lines as sent."""
    out = {'fields': {}, 'damage': [], 'lines': []}
    for raw in lines:
        line = ' '.join(str(raw).split())
        if not line:
            continue
        out['lines'].append(line)
        boxes = [b.strip() for b in SCAN_BOX.findall(line)]
        after_accuracy = False
        for box in boxes:
            label, sep, value = box.partition(':')
            if not sep:
                # A damage kind after Accuracy, or the Anomalies header
                if after_accuracy and box:
                    out['damage'].append(box)
                continue
            label, value = label.strip(), ' '.join(value.split())
            if label == 'Bio Scanner':
                out['name'] = value
                continue
            if label == 'Accuracy':
                after_accuracy = True
            if value in ('Y', 'N'):
                value = value == 'Y'
            elif re.fullmatch(r'\d+', value):
                value = int(value)
            out['fields'][label] = value
    return out


def merge_bio_scan(old, new):
    """The new scan, keeping every Overall seen and how many scans there have been."""
    old = old or {}
    merged = dict(new)
    seen = list(old.get('overall_seen', []))
    overall = new.get('fields', {}).get('Overall')
    if overall is not None and overall not in seen:
        seen.append(overall)
    merged['overall_seen'] = sorted(seen)
    merged['scans'] = old.get('scans', 0) + 1
    return merged
