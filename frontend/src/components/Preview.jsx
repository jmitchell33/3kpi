import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { fetchJson } from '../api'
import { Link } from '../router'

// A link to an item, monster or room that shows a small card about it when hovered for a moment.
// Clicking goes to its page as any link does. Each card is fetched once, then remembered.
const URLS = {
  item: id => `/api/item/${id}/`,
  monster: id => `/api/monster/${id}/`,
  room: vnum => `/api/room/vnum/${vnum}/`,
}
const cache = new Map()

function load(kind, id) {
  const key = `${kind}:${id}`
  if (!cache.has(key)) cache.set(key, fetchJson(URLS[kind](id)).catch(() => null))
  return cache.get(key)
}

export default function PreviewLink({ kind, id, to, className, children }) {
  const [card, setCard] = useState(null)   // {data, x, y}
  const timer = useRef(null)
  const anchor = useRef(null)

  useEffect(() => () => clearTimeout(timer.current), [])

  function show() {
    clearTimeout(timer.current)
    timer.current = setTimeout(async () => {
      const data = await load(kind, id)
      const r = anchor.current?.getBoundingClientRect()
      if (!data || !r) return
      setCard({ data, x: r.left, y: r.bottom, top: r.top })
    }, 300)
  }

  function hide() {
    clearTimeout(timer.current)
    setCard(null)
  }

  return (
    <>
      <span ref={anchor} onMouseEnter={show} onMouseLeave={hide} onFocus={show} onBlur={hide} className="preview-anchor">
        <Link to={to} className={className}>{children}</Link>
      </span>
      {card && createPortal(<Card kind={kind} data={card.data} x={card.x} y={card.y} top={card.top} />, document.body)}
    </>
  )
}

function Card({ kind, data, x, y, top }) {
  const ref = useRef(null)
  const [pos, setPos] = useState({ left: x, top: y + 6 })

  // Keep it on screen: flip above the link if there's no room below, and pull it in from the right edge
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const w = el.offsetWidth, h = el.offsetHeight
    const left = Math.max(8, Math.min(x, window.innerWidth - w - 8))
    const below = y + 6 + h <= window.innerHeight - 8
    setPos({ left, top: below ? y + 6 : Math.max(8, top - h - 6) })
  }, [x, y, top])

  return (
    <div ref={ref} className="preview-card" style={pos} role="tooltip">
      {kind === 'item' && <ItemCard item={data} />}
      {kind === 'monster' && <MonsterCard mob={data} />}
      {kind === 'room' && <RoomCard room={data} />}
    </div>
  )
}

const TYPES = { w: 'Weapon', a: 'Armour', i: 'Item', o: 'Object' }

function firstLines(text, n) {
  const lines = String(text || '').split('\n').filter(l => l.trim())
  return lines.slice(0, n).join('\n') + (lines.length > n ? '\n…' : '')
}

function Facts({ rows }) {
  const shown = rows.filter(([, v]) => v !== null && v !== undefined && v !== '' && v !== false)
  if (!shown.length) return null
  return <dl className="preview-facts">{shown.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
}

function ItemCard({ item }) {
  const kind = [item.slot, item.kind, TYPES[item.type]].filter(Boolean).join(' · ')
  return (
    <>
      <div className="preview-title">{item.short}</div>
      {kind && <div className="preview-sub">{kind}{item.weight ? ` · ${item.weight}` : ''}</div>}
      <Facts rows={[
        ['Level', item.level_required], ['WC', item.wc_total], ['AC', item.ac_total],
        ['Hit', item.hit_bonus], ['SMD', item.smd != null ? `+${Number(item.smd)}%` : null],
        ['Value', item.value_coins ? `${Number(item.value_coins).toLocaleString()} coins` : null],
        ['Made of', item.composition],
      ]} />
      {item.description && <pre className="preview-desc">{firstLines(item.description, 4)}</pre>}
      {item.seen?.length > 0 && <div className="preview-sub">Seen {item.seen.length} time{item.seen.length === 1 ? '' : 's'}, last in {item.seen[0].room || `room ${item.seen[0].roomID}`}</div>}
    </>
  )
}

function MonsterCard({ mob }) {
  const lore = mob.lore || {}
  const seen = lore.seen || {}
  const all = key => (seen[key] || (lore[key] ? [lore[key]] : [])).join(', ')
  return (
    <>
      <div className="preview-title preview-mob">{mob.short}</div>
      <div className="preview-sub">{mob.area || 'Area unknown'} · seen {mob.times_seen}× in {mob.rooms_seen} room{mob.rooms_seen === 1 ? '' : 's'}</div>
      <Facts rows={[
        ['Threat', all('threat')], ['Aggressive', all('aggressive') || (lore.lines?.length ? 'no' : '')],
        ['Damage', all('enh:Damage')], ['Spells', all('enh:Spellcaster')],
        ['Weakest', mob.evaluation?.weakest], ['Carries', (mob.carries || []).map(c => c.name).join(', ')],
      ]} />
      {mob.description && <pre className="preview-desc">{firstLines(mob.description, 3)}</pre>}
    </>
  )
}

function RoomCard({ room }) {
  return (
    <>
      <div className="preview-title">{room.room_short}</div>
      <div className="preview-sub">{room.area || 'Area unknown'} · room {room.roomID}</div>
      <Facts rows={[
        ['Exits', room.exits.map(e => e.name).join(', ')],
        ['Monsters', room.monsters.map(m => m.short).join(', ')],
        ['Items', room.items.map(i => i.name).join(', ')],
        ['Things', Object.keys(room.room_details?.nouns || {}).join(', ')],
        ['Revealed', (room.room_details?.revealed || []).join(', ')],
      ]} />
      {room.room_long && <p className="preview-desc preview-wrap">{room.room_long.length > 220 ? `${room.room_long.slice(0, 220)}…` : room.room_long}</p>}
    </>
  )
}
