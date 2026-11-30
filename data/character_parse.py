"""Turn the raw lines 3kdb captures from stats, eq and i into fields and rows.

3kdb sends each block's lines as numbered fields (stats_1, stats_2 ..., eq_1 ...,
inv_1 ...), with the spaces at the start of each line taken off. The parsing
lives here rather than in TinTin, where it's hard to test.
"""
import re

STAT_NAMES = {
    'strength': 'strength', 'dexterity': 'dexterity', 'wisdom': 'wisdom',
    'intelligence': 'intelligence', 'constitution': 'constitution', 'charisma': 'charisma',
    'max hp': 'max_hp', 'max sp': 'max_sp',
}

# Strength     :   303  (275) +28
STAT_LINE = re.compile(r'^(strength|dexterity|wisdom|intelligence|constitution|charisma|max hp|max sp)\s*:\s*(-?\d+)\s*\(\s*(-?\d+)\s*\)', re.I)

# Hands:        Gauntlets of Blood   (a slot name, a colon, then at least two spaces)
EQ_SLOT_LINE = re.compile(r'^([A-Za-z][A-Za-z ]{0,24}?):\s{2,}(.*)$')

# 1 *Gauntlets of Blood (worn on hands).
INV_LINE = re.compile(r'^(\d+)\s+(\*?)(.*)$')
COINS_LINE = re.compile(r'^([\d,]+) coins\b')

# The last bracket says how it's used when it starts like one of these
STATE = re.compile(r'\s*\(((?:worn|wielded|held|lit|unlit|equipped)[^()]*)\)$', re.I)


def numbered(data, prefix):
    """The values of prefix_1, prefix_2 ... in number order."""
    keys = []
    for key in data:
        m = re.fullmatch(rf'{prefix}_(\d+)', key)
        if m:
            keys.append((int(m.group(1)), key))
    return [str(data[key]) for _, key in sorted(keys)]


def parse_stats(lines):
    """{'strength': 303, 'strength_real': 275, ...} from the stats lines."""
    out = {}
    for line in lines:
        m = STAT_LINE.match(line.strip())
        if m:
            field = STAT_NAMES[m.group(1).lower()]
            out[field] = int(m.group(2))
            out[f'{field}_real'] = int(m.group(3))
    return out


def parse_equipment(lines):
    """([(slot, item), ...], resistances) from the eq lines.

    A line without a slot name carries on the slot above it (four rings under
    On fingers).
    """
    items, resistances, slot = [], '', None
    for line in lines:
        line = line.strip()
        if not line:
            continue
        m = EQ_SLOT_LINE.match(line)
        if m and m.group(1).lower() == 'resistances':
            resistances = ' '.join(m.group(2).split())
            continue
        if m:
            slot, item = m.group(1).strip(), m.group(2).strip()
        elif slot:
            item = line
        else:
            continue
        if item:
            items.append((slot, item))
    return items, resistances


def _finish(entry):
    name = entry['name'].strip()
    if name.endswith('.'):
        name = name[:-1].rstrip()
    m = STATE.search(name)
    if m:
        entry['state'] = m.group(1).strip()
        name = name[:m.start()].rstrip()
    entry['name'] = name
    return entry


def parse_inventory(lines):
    """([{quantity, name, kept, state}, ...], coins, encumbrance) from the i lines.

    A line that doesn't start with a count carries on the item above it (long
    names wrap). The coins line and the load line (You are ...) end the list.
    """
    items, coins, encumbrance = [], None, ''
    current = None
    for line in lines:
        line = line.strip()
        if not line or line.startswith('#') or set(line) <= set('- '):
            continue
        m = COINS_LINE.match(line)
        if m:
            coins = int(m.group(1).replace(',', ''))
            continue
        if line.startswith('You are '):
            encumbrance = line[len('You are '):].rstrip('.')
            continue
        m = INV_LINE.match(line)
        if m:
            if current:
                items.append(_finish(current))
            current = {'quantity': int(m.group(1)), 'kept': m.group(2) == '*', 'name': m.group(3), 'state': ''}
        elif current:
            current['name'] += ' ' + line
    if current:
        items.append(_finish(current))
    return items, coins, encumbrance


# Label : value pairs on one line, split where the next label starts (two or more spaces, a
# label, a colon). Used for score and guild score, whose layouts differ by guild
PAIR = re.compile(r'([A-Za-z][A-Za-z /\']*?)\s*:\s+(.*?)(?=\s{2,}[A-Za-z][A-Za-z /\']*?\s*:|$)')


def pairs(line):
    return [[label.strip(), ' '.join(value.split())] for label, value in PAIR.findall(line) if value.strip()]


def parse_score(lines):
    """(title, [[label, value], ...]) from the score lines.

    The first line is the title (BBB Byron Brings Bloodbaths ...). Every label :
    value after it is kept in order, so the repeated You are: lines all show.
    """
    lines = [l.strip() for l in lines if l.strip()]
    if not lines:
        return '', []
    title, rest = lines[0], lines[1:]
    if PAIR.match(title) and title.split(':', 1)[0].strip() in ('Str', 'Dex'):
        title, rest = '', lines
    out = []
    for line in rest:
        out.extend(pairs(line))
    return title, out


def parse_guild_score(lines):
    """{'title': ..., 'fields': [[label, value], ...]} from the guild score lines.

    The -= and =- edges and the --=--= borders are taken off. The first line of
    text is the title, the rest are label : value pairs.
    """
    title, fields = '', []
    for line in lines:
        line = line.strip()
        # Borders: the bard's --=--=, the mage's ====----****, and so on
        if not line or line.startswith('--=') or set(line) <= set('-=*~_+ '):
            continue
        if line.startswith('-='):
            line = line[2:]
        if line.endswith('=-'):
            line = line[:-2]
        line = line.strip()
        if not line:
            continue
        found = pairs(line)
        if not title and not found:
            title = line
        else:
            fields.extend(found)
    return {'title': title, 'fields': fields}


MSKILL = re.compile(r'^( *)(\S.*?)\s*:\s*(?:(\d+)/(\d+))?\s*$')
MSKILL_POINTS = re.compile(r'You have (\d+) of (\d+) points left to spend')


def parse_mskills(lines):
    """The mskills tree from its lines (indents kept). Each level is indented two more
    spaces: a line with no numbers is a group, one with have/max is a skill under the
    groups above it."""
    lines = strip_hpbar(lines)
    out = {'lines': [l.rstrip() for l in lines], 'skills': []}
    groups = []  # (indent, name)
    for line in lines:
        points = MSKILL_POINTS.search(line)
        if points:
            out['points_left'], out['points_total'] = int(points.group(1)), int(points.group(2))
            continue
        m = MSKILL.match(line.rstrip())
        if not m or '*' in line:
            continue
        indent, name = len(m.group(1)), m.group(2).strip()
        while groups and groups[-1][0] >= indent:
            groups.pop()
        if m.group(3) is None:
            groups.append((indent, name))
        else:
            out['skills'].append({'path': '/'.join([g[1] for g in groups] + [name]),
                                  'have': int(m.group(3)), 'max': int(m.group(4))})
    return out


SCREEN = re.compile(r'^~S(\w+)~$')
NO_SUCH = re.compile(r"^There is no reason to '.*' here\.$")


# The hp bar the game prints after each command: HP:1182/1182 ... and, for some guilds, more lines
# of Key: bits under it, the colon right after the word (GL:11.29 Brood:0, Bst: 4 SH: Off). Screens show none of it
HPBAR = re.compile(r'^\s*HP:\s*\d+/\d+')
PACKED = re.compile(r'(?<![A-Za-z])[A-Za-z]{2,}:')


# Lines the game prints on its own every so often, which can land between screens
NOISE = re.compile(r"^(You are already full of life\.|You are full of spiritual energy\.|The computer chirps '.*')\s*$")


# The game's pager prompt, in front of the line that comes after it: More: 0-19(82) : [q,b,<cr>]     Spirituality
PAGER = re.compile(r'^More: [^\]]*\] ?')


def strip_hpbar(lines):
    out, in_bar = [], False
    for line in lines:
        line = PAGER.sub('', line)
        if NOISE.match(line.strip()):
            continue
        if HPBAR.match(line):
            in_bar = True
            continue
        if in_bar and len(PACKED.findall(line)) >= 2:
            continue
        in_bar = False
        out.append(line)
    return out


def guild_screens(lines):
    """The guild score lines split into screens at 3kdb's ~Sgs2~ lines:
    [{'name': 'gs', 'lines': [...]}, {'name': 'gs2', ...}]. Lines from before those
    markers (an older 3kdb) are one screen named gs."""
    screens = []
    for line in lines:
        m = SCREEN.match(line.strip())
        if m:
            screens.append({'name': m.group(1), 'lines': []})
            continue
        if not screens:
            screens.append({'name': 'gs', 'lines': []})
        screens[-1]['lines'].append(line.rstrip())
    for screen in screens:
        # Eternal's (hp screen is an hp bar, the one screen where that's the point
        if screen['name'] != 'ehp':
            screen['lines'] = strip_hpbar(screen['lines'])
        else:
            screen['lines'] = [l for l in screen['lines'] if not NOISE.match(l.strip())]
        # A screen the character doesn't have: the game says There is no reason to '(gs' here.
        if all(NO_SUCH.match(l.strip()) or not l.strip() for l in screen['lines']):
            screen['lines'] = []
    # Blank lines at either end of a screen aren't part of it
    for screen in screens:
        while screen['lines'] and not screen['lines'][0].strip():
            screen['lines'].pop(0)
        while screen['lines'] and not screen['lines'][-1].strip():
            screen['lines'].pop()
    return [s for s in screens if s['lines']]

