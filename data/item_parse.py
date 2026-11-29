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
    lines = [l.strip() for l in lines if l.strip()]
    if not lines:
        return {}
    # A long name wraps onto the next line: join lines while a bracket is still open
    name, rest = lines[0], lines[1:]
    while rest and (name.count('(') > name.count(')') or name.count('[') > name.count(']')):
        name += ' ' + rest.pop(0)
    lines = [name] + rest
    out = {'short': item_name(lines[0])}
    desc, specials, in_desc = [], [], True
    weapon = armour = False

    for line in lines[1:]:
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
            desc.append(line)
        else:
            specials.append(line)

    out['description'] = ' '.join(desc)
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
    return lore, fields
