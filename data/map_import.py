"""Read 3kdb's TinTin map file (common/map/3k_shared.map) into rooms and exits.

A room line, then its exits:
  R {vnum}{flags}{color}{name}{symbol}{desc}{area}{note}{terrain}{data}{weight}{id}
  E {to vnum}{name}{command}{direction}{flags}{data}{weight}{color}{delay}

TinTin writes a brace inside a field as \\x7B or \\x7D, and colors as <278>.
"""
import re

from django.db import transaction

from . import models

COLOR = re.compile(r'<[0-9a-fA-F]{3}>|<[gG]\d\d>|<[fF][0-9a-fA-F]{3,6}>')


def fields(line):
    """The {...} fields of a map line, braces nested inside one kept as they are."""
    out, depth, start = [], 0, None
    for i, ch in enumerate(line):
        if ch == '{':
            if depth == 0:
                start = i + 1
            depth += 1
        elif ch == '}' and depth:
            depth -= 1
            if depth == 0:
                out.append(line[start:i])
    return out


def text(value):
    return value.replace('\\x7B', '{').replace('\\x7D', '}').strip()


def _int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def read_map(lines):
    """Rooms as dicts, each with its exits, skipping the blank ones TinTin keeps for unused vnums."""
    rooms, room = [], None
    for line in lines:
        if line.startswith('R '):
            f = fields(line)
            room = None
            if len(f) < 10 or not (f[3].strip() or f[5].strip()):
                continue
            room = {
                'vnum': _int(f[0]), 'flags': _int(f[1]),
                'name': text(f[3]), 'symbol': COLOR.sub('', text(f[4])).strip()[:50],
                # The symbol's own color if it has one, else the room's
                'color': (COLOR.findall(f[4]) or COLOR.findall(f[2]) or [''])[0][:10],
                'desc': text(f[5]), 'area': text(f[6]), 'note': text(f[7])[:255],
                'data': text(f[9]), 'exits': [],
            }
            rooms.append(room)
        elif line.startswith('E ') and room is not None:
            f = fields(line)
            if len(f) >= 4:
                room['exits'].append({'to': _int(f[0]), 'name': text(f[1])[:100],
                                      'command': text(f[2])[:255], 'direction': _int(f[3])})
    return rooms


def load(lines, log=print):
    """Add or update every room in the map, and replace all exits with the map's. Rooms posted
    from the game keep anything the map leaves blank."""
    rooms = read_map(lines)
    with transaction.atomic():
        areas = {}
        for a in models.Area.objects.order_by('id'):
            areas.setdefault(a.name, a)
        for name in sorted({r['area'] for r in rooms if r['area']} - set(areas)):
            areas[name] = models.Area.objects.create(name=name)

        stored = {r.roomID: r for r in models.Room.objects.filter(roomID__isnull=False)}
        new, changed = [], []
        for r in rooms:
            room = stored.get(r['vnum'])
            if room is None:
                room = models.Room(roomID=r['vnum'])
                new.append(room)
            else:
                changed.append(room)
            if r['area']:
                room.parent_area = areas[r['area']]
            room.room_short = r['name'][:255] or room.room_short
            room.room_long = r['desc'] or room.room_long
            room.room_exits = ','.join(e['name'] for e in r['exits'])[:255]
            room.room_note, room.room_data = r['note'], r['data']
            room.room_symbol, room.room_flags, room.room_color = r['symbol'], r['flags'], r['color']
        models.Room.objects.bulk_create(new, batch_size=2000)
        models.Room.objects.bulk_update(changed, ['parent_area', 'room_short', 'room_long', 'room_exits', 'room_note',
                                                  'room_data', 'room_symbol', 'room_flags', 'room_color'], batch_size=2000)

        ids = dict(models.Room.objects.filter(roomID__isnull=False).values_list('roomID', 'id'))
        models.RoomExit.objects.all().delete()
        exits = [models.RoomExit(room_id=ids[r['vnum']], name=e['name'], command=e['command'], to_vnum=e['to'],
                                 to_room_id=ids.get(e['to']), direction=e['direction'])
                 for r in rooms for e in r['exits']]
        models.RoomExit.objects.bulk_create(exits, batch_size=5000)

        counts = {}
        for r in rooms:
            if r['area']:
                counts[r['area']] = counts.get(r['area'], 0) + 1
        for name, area in areas.items():
            if name in counts and area.room_count != counts[name]:
                area.room_count = counts[name]
                area.save(update_fields=['room_count'])
    log(f'{len(rooms)} rooms ({len(new)} new, {len(changed)} updated), {len(exits)} exits, {len(counts)} areas')
