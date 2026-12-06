import { useEffect, useMemo, useRef, useState } from 'react'
import { fetchAllPages, fetchJson } from '../api'
import { Link } from '../router'
import PreviewLink from './Preview'

// The map browser: areas down the left, the area's map drawn like TinTin's, and the room
// you've picked underneath. Move with the compass, the arrow keys (PgUp/PgDn for up and
// down), or click a room. Address: /map?area=<id>&room=<vnum>

// TinTin's exit directions: n 1, e 2, s 4, w 8, u 16, d 32, diagonals add up
const STEP = {
  1: [0, -1, 0], 2: [1, 0, 0], 4: [0, 1, 0], 8: [-1, 0, 0],
  3: [1, -1, 0], 9: [-1, -1, 0], 6: [1, 1, 0], 12: [-1, 1, 0],
  16: [0, 0, 1], 32: [0, 0, -1],
}
const KEYS = {
  ArrowUp: 1, ArrowRight: 2, ArrowDown: 4, ArrowLeft: 8, PageUp: 16, PageDown: 32,
  8: 1, 6: 2, 2: 4, 4: 8, 9: 3, 7: 9, 3: 6, 1: 12,
}
const CW = 64   // a cell's width and height, in pixels before zoom
const CH = 40
const ROW_WIDTH = 60  // pieces of an area that don't join up are laid out in rows this many cells wide

// TinTin colors: <abc> is attribute (1 bold, 2 dim), foreground, background. 8 is the default
const NORMAL = ['#6b7280', '#cd3131', '#0dbc79', '#c8c80e', '#2472c8', '#bc3fbc', '#11a8cd', '#d4d4d4']
const BRIGHT = ['#9ca3af', '#f14c4c', '#23d18b', '#f5f543', '#3b8eea', '#d670d6', '#29b8db', '#ffffff']
function tintinColor(code) {
  if (!code) return null
  let m = code.match(/^<(\d)(\d)(\d)>$/)
  if (m) {
    const fg = +m[2]
    if (fg > 7) return null
    return (m[1] === '1' ? BRIGHT : NORMAL)[fg]
  }
  m = code.match(/^<[fF]([0-9a-fA-F]{3}|[0-9a-fA-F]{6})>$/)
  if (m) return `#${m[1]}`
  m = code.match(/^<[gG](\d\d)>$/)
  if (m) {
    const v = Math.round(8 + (+m[1] / 23) * 230).toString(16).padStart(2, '0')
    return `#${v}${v}${v}`
  }
  return null
}

// Places each room on a grid by following its exits, one piece of the area at a time. A room
// that would land on one already placed is left for later, and starts a piece of its own
function layout(rooms, exits) {
  const out = new Map()
  const from = new Map()
  const inside = new Set(rooms.map(r => r.vnum))
  exits.forEach(e => {
    if (!from.has(e.from)) from.set(e.from, [])
    from.get(e.from).push(e)
  })
  const pieces = []
  const done = new Set()
  for (const start of rooms) {
    if (done.has(start.vnum)) continue
    const piece = new Map([[start.vnum, [0, 0, 0]]])
    const taken = new Set(['0,0,0'])
    const queue = [start.vnum]
    done.add(start.vnum)
    while (queue.length) {
      const v = queue.shift()
      const [x, y, z] = piece.get(v)
      for (const e of from.get(v) || []) {
        const step = STEP[e.dir]
        if (!step || !inside.has(e.to) || done.has(e.to)) continue
        const p = [x + step[0], y + step[1], z + step[2]]
        const key = p.join(',')
        if (taken.has(key)) continue
        taken.add(key)
        piece.set(e.to, p)
        done.add(e.to)
        queue.push(e.to)
      }
    }
    pieces.push(piece)
  }
  // Biggest pieces first, in rows
  pieces.sort((a, b) => b.size - a.size)
  let cx = 0, cy = 0, rowHeight = 0
  for (const piece of pieces) {
    const ps = [...piece.values()]
    const minX = Math.min(...ps.map(p => p[0])), maxX = Math.max(...ps.map(p => p[0]))
    const minY = Math.min(...ps.map(p => p[1])), maxY = Math.max(...ps.map(p => p[1]))
    if (cx > 0 && cx + (maxX - minX) > ROW_WIDTH) {
      cx = 0
      cy += rowHeight + 2
      rowHeight = 0
    }
    piece.forEach(([x, y, z], v) => out.set(v, { x: x - minX + cx, y: y - minY + cy, z }))
    cx += maxX - minX + 3
    rowHeight = Math.max(rowHeight, maxY - minY)
  }
  return { pos: out, from }
}

function readAddress(path) {
  const q = new URLSearchParams(path.split('?')[1] || '')
  return { area: q.get('area') || '', room: q.get('room') || '' }
}

// fixedArea: drawn inside an area's page, for that area only, with no area list and the address left alone
export default function MapPage({ path = '', fixedArea }) {
  const wanted = fixedArea ? { area: String(fixedArea), room: readAddress(path).room } : readAddress(path)
  const [areas, setAreas] = useState(null)
  const [search, setSearch] = useState('')
  const [areaId, setAreaId] = useState(wanted.area)
  const [map, setMap] = useState(null)
  const [selected, setSelected] = useState(wanted.room ? +wanted.room : null)
  const [floor, setFloor] = useState(0)
  const [room, setRoom] = useState(null)
  const [zoom, setZoom] = useState(1)
  // Whose visits to show: '' for anyone's. Rooms nobody (or not that character) has been in are dimmed
  const [visitor, setVisitor] = useState('')
  const [error, setError] = useState(null)
  const scroller = useRef(null)
  const areaList = useRef(null)

  // Following the address (back and forward, or a link to a room)
  useEffect(() => {
    if (wanted.area && wanted.area !== areaId) setAreaId(wanted.area)
    if (wanted.room && +wanted.room !== selected) setSelected(+wanted.room)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path])

  useEffect(() => {
    if (fixedArea) return
    fetchAllPages('/api/area/?mapped=1&page_size=500').then(setAreas).catch(e => setError(e.message))
  }, [fixedArea])

  // A room asked for without its area: look the area up
  useEffect(() => {
    if (!areaId && selected) {
      fetchJson(`/api/room/vnum/${selected}/`).then(r => { if (r?.parent_area) setAreaId(String(r.parent_area)) })
    }
  }, [areaId, selected])

  useEffect(() => {
    if (!areaId) return
    setMap(null)
    fetchJson(`/api/area/${areaId}/map/`).then(setMap).catch(e => setError(e.message))
  }, [areaId])

  const drawn = useMemo(() => map && layout(map.rooms, map.exits), [map])
  const byVnum = useMemo(() => new Map((map?.rooms || []).map(r => [r.vnum, r])), [map])

  // Pick a room when the area comes in: the one asked for, else the first
  useEffect(() => {
    if (!map || !drawn) return
    const ok = selected && drawn.pos.has(selected)
    if (!ok && map.rooms.length) setSelected(map.rooms[0].vnum)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, drawn])

  useEffect(() => {
    const p = drawn?.pos.get(selected)
    if (p) setFloor(p.z)
  }, [drawn, selected])

  // Keep the address on the room, without adding a history step per move
  useEffect(() => {
    if (!areaId || fixedArea) return
    const want = `/map?area=${areaId}${selected ? `&room=${selected}` : ''}`
    if (window.location.pathname + window.location.search !== want) window.history.replaceState({}, '', want)
  }, [areaId, selected])

  useEffect(() => {
    if (!selected) return
    setRoom(null)
    const t = setTimeout(() => {
      fetchJson(`/api/room/vnum/${selected}/`).then(setRoom).catch(() => setRoom(null))
    }, 150)
    return () => clearTimeout(t)
  }, [selected])

  // Bring the picked room into view
  useEffect(() => {
    const p = drawn?.pos.get(selected)
    const box = scroller.current
    if (!p || !box) return
    const px = (p.x * CW + CW / 2 + CW) * zoom, py = (p.y * CH + CH / 2 + CH) * zoom
    const pad = 60
    if (px < box.scrollLeft + pad || px > box.scrollLeft + box.clientWidth - pad ||
        py < box.scrollTop + pad || py > box.scrollTop + box.clientHeight - pad) {
      box.scrollTo({ left: px - box.clientWidth / 2, top: py - box.clientHeight / 2, behavior: 'smooth' })
    }
  }, [drawn, selected, floor, zoom])

  // Show the picked area in the list
  useEffect(() => {
    areaList.current?.querySelector('.map-area-picked')?.scrollIntoView({ block: 'nearest' })
  }, [areas, areaId])

  function pickArea(id) {
    setAreaId(String(id))
    setSelected(null)
  }

  function go(dir) {
    const exit = (drawn?.from.get(selected) || []).find(e => e.dir === dir)
    if (!exit) return
    if (exit.out) {
      fetchJson(`/api/room/vnum/${exit.to}/`).then(r => {
        if (!r) return
        setSelected(exit.to)
        if (r.parent_area) setAreaId(String(r.parent_area))
      })
    } else {
      setSelected(exit.to)
    }
  }

  function goTo(vnum, areaOfIt) {
    if (areaOfIt && String(areaOfIt) !== areaId) setAreaId(String(areaOfIt))
    setSelected(vnum)
  }

  useEffect(() => {
    function onKey(e) {
      if (e.target.closest('input, textarea, select')) return
      const dir = KEYS[e.key]
      if (!dir) return
      e.preventDefault()
      go(dir)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  })

  const shownAreas = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    return (areas || []).filter(a => words.every(w => a.name.toLowerCase().includes(w)))
  }, [areas, search])

  const floors = useMemo(() => drawn ? [...new Set([...drawn.pos.values()].map(p => p.z))].sort((a, b) => b - a) : [], [drawn])
  const here = drawn?.pos.get(selected)
  const exitsHere = drawn?.from.get(selected) || []
  const has = dir => exitsHere.some(e => e.dir === dir)

  function changeFloor(z) {
    const first = map.rooms.find(r => drawn.pos.get(r.vnum)?.z === z)
    if (first) setSelected(first.vnum)
  }

  return (
    <div className={`map-page${fixedArea ? ' map-embedded' : ''}`}>
      {!fixedArea && <aside className="map-panel map-areas">
        <div className="map-panel-title">Areas found ({areas ? areas.length : '…'})</div>
        <input className="search" type="search" placeholder="Search areas" value={search}
          onChange={e => setSearch(e.target.value)} aria-label="Search areas" />
        <ul ref={areaList}>
          {shownAreas.map(a => (
            <li key={a.id}>
              <button className={String(a.id) === areaId ? 'map-area-picked' : ''} onClick={() => pickArea(a.id)}>
                <span>{a.name}</span><span className="map-area-count">{a.room_count}</span>
              </button>
            </li>
          ))}
        </ul>
      </aside>}

      <section className="map-panel map-view">
        <div className="map-view-tools">
          <span className="map-panel-title">{map ? map.area.name : areaId ? 'Loading…' : 'Pick an area'}</span>
          {map && <span className="section-note">{map.rooms.length} rooms</span>}
          {map && !fixedArea && <Link to={`/area/${map.area.id}`} className="section-note">everything seen here →</Link>}
          {map && (
            <select className="map-visitor" value={visitor} onChange={e => setVisitor(e.target.value)} aria-label="Visited by">
              <option value="">Visited by anyone</option>
              {Object.keys(map.visited_by || {}).sort().map(c => <option key={c} value={c}>Visited by {c}</option>)}
            </select>
          )}
          <span className="map-zoom">
            <button onClick={() => setZoom(z => Math.max(0.3, +(z - 0.2).toFixed(1)))} aria-label="Zoom out">−</button>
            <span>{Math.round(zoom * 100)}%</span>
            <button onClick={() => setZoom(z => Math.min(2, +(z + 0.2).toFixed(1)))} aria-label="Zoom in">+</button>
          </span>
        </div>
        {error && <p className="status-error">{error}</p>}
        <div className="map-scroll" ref={scroller}>
          {drawn && <Floor map={map} drawn={drawn} byVnum={byVnum} floor={floor} selected={selected} zoom={zoom}
            onPick={setSelected} visited={new Set(visitor ? (map.visited_by?.[visitor] || []) : (map.visited || []))} />}
          {!areaId && <p className="room-empty map-hint">Pick an area on the left, or search for one.</p>}
        </div>
      </section>

      <section className="map-panel map-nav">
        <div className="map-panel-title">Navigate</div>
        <div className="section-note">Floor {here ? here.z : '–'} · XY {here ? `${here.x},${here.y}` : '–'}</div>
        <div className="map-compass">
          {[[9, 'NW'], [1, 'N'], [3, 'NE'], [8, 'W'], [0, 'o'], [2, 'E'], [12, 'SW'], [4, 'S'], [6, 'SE']].map(([d, label]) => (
            d === 0
              ? <span key="o" className="map-compass-here">o</span>
              : <button key={d} disabled={!has(d)} onClick={() => go(d)}>{label}</button>
          ))}
        </div>
        <div className="map-updown">
          <button disabled={!has(16)} onClick={() => go(16)}>Up</button>
          <button disabled={!has(32)} onClick={() => go(32)}>Down</button>
        </div>
        {floors.length > 1 && (
          <div className="map-floors">
            <span className="section-note">Floors</span>
            {floors.map(z => (
              <button key={z} className={z === floor ? 'map-floor-on' : ''} onClick={() => changeFloor(z)}>{z}</button>
            ))}
          </div>
        )}
        <p className="section-note">Arrow keys move, PgUp/PgDn go up and down, the number pad does diagonals.</p>
      </section>

      <section className="map-panel map-info">
        <RoomInfo room={room} vnum={selected} areaName={map?.area.name} onGo={goTo} />
      </section>
    </div>
  )
}

function Floor({ map, drawn, byVnum, floor, selected, zoom, onPick, visited }) {
  const { pos, from } = drawn
  const rooms = map.rooms.filter(r => pos.get(r.vnum)?.z === floor)
  if (!rooms.length) return null
  const maxX = Math.max(...rooms.map(r => pos.get(r.vnum).x))
  const maxY = Math.max(...rooms.map(r => pos.get(r.vnum).y))
  const width = (maxX + 3) * CW, height = (maxY + 3) * CH
  const cx = p => (p.x + 1) * CW + CW / 2
  const cy = p => (p.y + 1) * CH + CH / 2

  const lines = [], stubs = []
  rooms.forEach(r => {
    const p = pos.get(r.vnum)
    for (const e of from.get(r.vnum) || []) {
      const step = STEP[e.dir]
      if (!step || step[2]) continue
      const q = pos.get(e.to)
      if (q && q.z === p.z && q.x === p.x + step[0] && q.y === p.y + step[1]) {
        // Each pair once
        if (e.from < e.to || !(from.get(e.to) || []).some(b => b.to === e.from)) {
          lines.push(<line key={`${e.from}-${e.to}-${e.dir}`} x1={cx(p)} y1={cy(p)} x2={cx(q)} y2={cy(q)} />)
        }
      } else {
        // Goes somewhere not next to it on this floor (or out of the area): a short stub
        const x2 = cx(p) + step[0] * CW * 0.42, y2 = cy(p) + step[1] * CH * 0.42
        stubs.push(<line key={`${e.from}-${e.to}-${e.dir}`} className={e.out ? 'map-out' : 'map-stub'}
          x1={cx(p)} y1={cy(p)} x2={x2} y2={y2}><title>{e.name} to {e.to}{e.out ? ' (another area)' : ''}</title></line>)
      }
    }
  })

  return (
    <svg className="map-svg" width={width * zoom} height={height * zoom} viewBox={`0 0 ${width} ${height}`}>
      <g className="map-lines">{lines}{stubs}</g>
      {rooms.map(r => {
        const p = pos.get(r.vnum)
        const ex = from.get(r.vnum) || []
        const up = ex.some(e => e.dir === 16), down = ex.some(e => e.dir === 32)
        const sym = (byVnum.get(r.vnum).symbol || ' ').slice(0, 3)
        const color = tintinColor(r.color)
        const isHere = r.vnum === selected
        const seen = map.seen?.[r.vnum]
        const w = (sym.length + 2) * 8.4 + 6
        return (
          <g key={r.vnum} className={`map-room${isHere ? ' map-here' : ''}${visited && !visited.has(r.vnum) ? ' map-unvisited' : ''}`}
            transform={`translate(${cx(p)},${cy(p)})`}
            onClick={() => onPick(r.vnum)}>
            <title>{r.name} [{r.vnum}]{r.note ? ` · ${r.note}` : ''}</title>
            <rect x={-w / 2} y={-12} width={w} height={24} rx={3} />
            <text textAnchor="middle" dy="5">
              <tspan className="map-bracket">[</tspan>
              <tspan style={color ? { fill: color } : undefined}>{isHere ? '*' : sym}</tspan>
              <tspan className="map-bracket">]</tspan>
            </text>
            {(up || down) && <text className="map-updown-mark" x={w / 2 + 2} y={-4}>{up && down ? '±' : up ? '+' : '−'}</text>}
            {seen?.monsters > 0 && <circle className="map-seen-mob" cx={-w / 2 + 3} cy={14} r={3}><title>{seen.monsters} monster(s) seen</title></circle>}
            {seen?.items > 0 && <circle className="map-seen-item" cx={seen?.monsters > 0 ? -w / 2 + 11 : -w / 2 + 3} cy={14} r={3}><title>{seen.items} item(s) seen</title></circle>}
          </g>
        )
      })}
    </svg>
  )
}

const DIR_NAMES = { 1: 'n', 2: 'e', 4: 's', 8: 'w', 3: 'ne', 9: 'nw', 6: 'se', 12: 'sw', 16: 'u', 32: 'd' }

function RoomInfo({ room, vnum, areaName, onGo }) {
  if (!vnum) return <p className="room-empty">No room picked.</p>
  if (!room) return <p className="status-loading">Room {vnum}…</p>
  return (
    <>
      <div className="map-panel-title">{room.area || areaName}</div>
      <dl className="map-room-facts">
        <div><dt>Room</dt><dd>{room.room_short} <span className="section-note">[{room.roomID}]</span></dd></div>
        <div><dt>Exits</dt><dd>
          {room.exits.length === 0 && '–'}
          {room.exits.map((e, i) => (
            <span key={i}>
              {i > 0 && ', '}
              <button className="map-exit" onClick={() => onGo(e.to_vnum, e.to_area_id)}
                title={`${e.to_short || 'Unknown room'} [${e.to_vnum}]${e.to_area && e.to_area !== room.area ? ` in ${e.to_area}` : ''}`}>
                {e.name || DIR_NAMES[e.direction]}
              </button>
              {e.to_area && e.to_area !== room.area && <span className="section-note"> → {e.to_area}</span>}
            </span>
          ))}
        </dd></div>
        <div><dt>Notes</dt><dd>{room.room_note || '–'}</dd></div>
        <div><dt>Visited by</dt><dd>
          {room.visits?.length
            ? room.visits.map(v => `${v.character}${v.times > 1 ? ` ×${v.times}` : ''}`).join(', ')
            : <span className="section-note">nobody yet</span>}
        </dd></div>
      </dl>
      {(room.monsters.length > 0 || room.items.length > 0) && (
        <div className="map-seen">
          {room.monsters.length > 0 && (
            <div>
              <div className="map-seen-title">Monsters seen here</div>
              <ul>
                {room.monsters.map(m => (
                  <li key={m.id}>
                    <PreviewLink kind="monster" id={m.id} to={`/monster/${m.id}`} className="map-mob">{m.short}</PreviewLink>
                    <span className="section-note"> · seen {m.times_seen}×{m.most_at_once > 1 ? `, up to ${m.most_at_once} at once` : ''}</span>
                    {m.carries.length > 0 && (
                      <ul className="map-carries">
                        {m.carries.map(c => <li key={c.name}><SeenItem it={c} /></li>)}
                      </ul>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {room.items.length > 0 && (
            <div>
              <div className="map-seen-title">On the floor</div>
              <ul>{room.items.map(i => <li key={i.name}><SeenItem it={i} /></li>)}</ul>
            </div>
          )}
        </div>
      )}
      {room.room_long ? <p className="map-room-desc">{room.room_long}</p> : <p className="room-empty">No description.</p>}
      <RoomNouns details={room.room_details} />
      <p className="section-note"><Link to={`/map?room=${room.roomID}`}>Link to this room</Link></p>
    </>
  )
}
// An item seen in a room: a link to its page when it's been examined, else just its name
function SeenItem({ it }) {
  const name = it.item ? <PreviewLink kind="item" id={it.item} to={`/item/${it.item}`}>{it.name}</PreviewLink> : <span>{it.name}</span>
  return <>{name}{it.times_seen > 1 && <span className="section-note"> ×{it.times_seen}</span>}</>
}
// What examining and searching the room's nouns showed, and items that turned up on the floor after
function RoomNouns({ details }) {
  const nouns = Object.entries(details?.nouns || {})
  const revealed = details?.revealed || []
  if (!nouns.length && !revealed.length && !details?.search && !details?.dark) return null
  return (
    <div className="map-nouns">
      <div className="map-seen-title">Things here</div>
      {details?.dark && <p className="map-noun-search">Too dark to see anything here (It is too dark.). Only the map knows this room.</p>}
      {revealed.length > 0 && (
        <p className="map-revealed">Turned up after examining and searching: {revealed.join(', ')}</p>
      )}
      {details?.search && <p className="map-noun-search">Searching anything here: {details.search}</p>}
      <dl>
        {nouns.map(([name, d]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>
              {d.look ? <span className="map-noun-text">{d.look}</span> : <span className="section-note">nothing to see</span>}
              {d.search && <span className="map-noun-text map-noun-search">Search: {d.search}</span>}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

