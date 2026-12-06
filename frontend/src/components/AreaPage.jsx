import { useEffect, useMemo, useState } from 'react'
import { fetchJson, xpText, XP_STEP_NOTE } from '../api'
import { Link } from '../router'
import MapPage from './MapPage'
import PreviewLink from './Preview'

const THREATS = ['trivial', 'easy', 'moderate', 'challenging', 'hard', 'dangerous', 'deadly']

// One area and everything seen in it: its map, monsters, items, rooms, and what turned up after searching
export default function AreaPage({ id, path }) {
  const [data, setData] = useState(undefined)
  const [error, setError] = useState(null)

  useEffect(() => {
    setData(undefined)
    fetchJson(`/api/area/${id}/summary/`).then(setData).catch(e => setError(e.message))
  }, [id])

  if (error) return <p className="status-error">{error}</p>
  if (data === undefined) return <p className="status-loading">Loading…</p>
  if (data === null) return <p className="room-empty">No area #{id}.</p>

  const { area, monsters, items, rooms, revealed } = data
  return (
    <div className="page">
      <Link to="/areas" className="back-link">← all areas</Link>
      <h1 className="page-title">{area.name}</h1>
      <p className="section-note">
        {area.room_count ?? 0} rooms on the map · {rooms.length} with something seen · {monsters.length} monster
        {monsters.length === 1 ? '' : 's'} · {items.length} item{items.length === 1 ? '' : 's'}
        {area.realm ? ` · ${area.realm}` : ''}
      </p>

      <section className="section">
        <h2 className="section-title">Map</h2>
        <MapPage fixedArea={area.id} path={path} />
      </section>

      <section className="section">
        <h2 className="section-title">Monsters</h2>
        <MonsterTable monsters={monsters} />
      </section>

      <section className="section">
        <h2 className="section-title">Items</h2>
        <ItemTable items={items} />
        {revealed.length > 0 && (
          <>
            <h3 className="sub-title">Turned up after examining and searching</h3>
            <ul className="plain-list">
              {revealed.map((r, i) => (
                <li key={i}>
                  <span className="map-revealed">{r.name}</span> in{' '}
                  <PreviewLink kind="room" id={r.vnum} to={`/map?room=${r.vnum}`}>{r.room || `room ${r.vnum}`}</PreviewLink>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      <section className="section">
        <h2 className="section-title">Rooms</h2>
        <RoomTable rooms={rooms} />
      </section>
    </div>
  )
}

// A sortable table: columns are {key, label, text, sort?}, rows are rendered by cell(row, key)
function useSorted(rows, columns, first) {
  const [sort, setSort] = useState({ key: first, dir: 1 })
  const sorted = useMemo(() => {
    const col = columns.find(c => c.key === sort.key)
    return [...rows].sort((a, b) => {
      const cmp = col.sort ? col.sort(a, b) : col.text
        ? String(a[sort.key] ?? '').localeCompare(String(b[sort.key] ?? ''))
        : (a[sort.key] || 0) - (b[sort.key] || 0)
      return cmp * sort.dir
    })
  }, [rows, columns, sort])
  const by = key => setSort(s => ({ key, dir: s.key === key ? -s.dir : (columns.find(c => c.key === key).text ? 1 : -1) }))
  return [sorted, sort, by]
}

function Table({ columns, rows, first, cell, empty }) {
  const [sorted, sort, by] = useSorted(rows, columns, first)
  if (!rows.length) return <p className="room-empty">{empty}</p>
  return (
    <div className="table-wrap">
      <table className="satchel">
        <thead>
          <tr>
            {columns.map(c => (
              <th key={c.key} className={`${c.text ? 'col-text' : 'col-num'} sortable ${sort.key === c.key ? 'sorted' : ''}`}
                title={c.title} onClick={() => by(c.key)}>
                {c.label}{sort.key === c.key && <span className="sort-arrow">{sort.dir > 0 ? '▲' : '▼'}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {sorted.map((r, i) => (
            <tr key={i}>{columns.map(c => <td key={c.key} className={c.text ? 'col-text' : 'col-num'}>{cell(r, c.key)}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const fmt = n => (n === null || n === undefined ? null : Number(n).toLocaleString())
const dash = <span className="zero">–</span>

// The numbers come from its kills: class at its highest, coins and xp on average. Hit points aren't shown by the
// game, so they're the damage it took to kill it
const MOB_BASE = [
  { key: 'short', label: 'Monster', text: true },
  { key: 'threat', label: 'Threat', text: true, sort: (a, b) => THREATS.indexOf(a.threat) - THREATS.indexOf(b.threat) },
  { key: 'kills', label: 'Kills' },
  { key: 'class_max', label: 'Class', show: m => fmt(m.class_max) },
  { key: 'hp_avg', label: 'Hit points', show: m => fmt(m.hp_avg), title: 'Damage it took to kill it, on average over its kills' },
  { key: 'coins_avg', label: 'Coins', show: m => fmt(m.coins_avg), title: 'Coins a kill, on average' },
  { key: 'xp_avg', label: 'XP', show: m => xpText(m.xp_avg), title: 'XP a kill, on average. ≤ 8,192: ' + XP_STEP_NOTE },
  { key: 'carries', label: 'Items carried', text: true, sort: (a, b) => a.carries.length - b.carries.length },
  { key: 'aggressive', label: 'Aggressive', text: true },
  { key: 'weakest', label: 'Weakest to', text: true },
]
const MOB_MORE = [
  { key: 'race', label: 'Race', text: true },
  { key: 'alignment', label: 'Alignment', text: true },
  { key: 'coins_max', label: 'Coins best', show: m => fmt(m.coins_max) },
  { key: 'hp_max', label: 'Hit points most', show: m => fmt(m.hp_max), title: 'The most damage one kill took' },
  { key: 'rounds_avg', label: 'Rounds', title: 'Rounds to kill it, on average' },
  { key: 'damage_received_avg', label: 'Dmg to you', show: m => fmt(m.damage_received_avg), title: 'Damage it did to you a kill, on average' },
  { key: 'rooms_seen', label: 'Rooms' },
  { key: 'times_seen', label: 'Seen' },
]

function MonsterTable({ monsters }) {
  const [more, setMore] = useState(false)
  const columns = useMemo(() => (more ? [...MOB_BASE, ...MOB_MORE] : MOB_BASE), [more])
  return (
    <>
      <label className="section-note"><input type="checkbox" checked={more} onChange={e => setMore(e.target.checked)} /> More columns</label>
      <Table key={more ? 'more' : 'base'} columns={columns} rows={monsters} first="short" empty="No monsters posted from here yet."
        cell={(m, k) => {
          if (k === 'short') {
            return (
              <>
                <PreviewLink kind="monster" id={m.id} to={`/monster/${m.id}`} className="map-mob">{m.short}</PreviewLink>
                {m.short_name && <span className="tag" style={{ marginLeft: '0.4rem' }} title="What the game calls it in a fight">{m.short_name}</span>}
              </>
            )
          }
          if (k === 'carries') {
            if (!m.carries.length) return dash
            return m.carries.map((c, i) => (
              <span key={c.name}>
                {i > 0 && ', '}
                {c.item ? <PreviewLink kind="item" id={c.item} to={`/item/${c.item}`}>{c.name}</PreviewLink> : c.name}
              </span>
            ))
          }
          const col = columns.find(c => c.key === k)
          const v = col.show ? col.show(m) : m[k]
          return v === null || v === undefined || v === '' || v === 0 ? dash : v
        }} />
    </>
  )
}

const ITEM_COLUMNS = [
  { key: 'name', label: 'Item', text: true },
  { key: 'carried_by', label: 'Carried by', text: true, sort: (a, b) => a.carried_by.join().localeCompare(b.carried_by.join()) },
  { key: 'on_floor', label: 'On the floor', text: true, sort: (a, b) => Number(a.on_floor) - Number(b.on_floor) },
  { key: 'rooms', label: 'Rooms' },
  { key: 'times_seen', label: 'Seen' },
]

function ItemTable({ items }) {
  return (
    <Table columns={ITEM_COLUMNS} rows={items} first="name" empty="No items seen here yet."
      cell={(it, k) => {
        if (k === 'name') return it.item ? <PreviewLink kind="item" id={it.item} to={`/item/${it.item}`}>{it.name}</PreviewLink> : it.name
        if (k === 'carried_by') return it.carried_by.join(', ') || <span className="zero">–</span>
        if (k === 'on_floor') return it.on_floor ? 'yes' : <span className="zero">–</span>
        return it[k]
      }} />
  )
}

const ROOM_COLUMNS = [
  { key: 'vnum', label: 'Room' },
  { key: 'short', label: 'Name', text: true },
  { key: 'monsters', label: 'Monsters' },
  { key: 'items', label: 'Items' },
  { key: 'nouns', label: 'Things' },
]

function RoomTable({ rooms }) {
  return (
    <Table columns={ROOM_COLUMNS} rows={rooms} first="vnum" empty="Nothing posted from these rooms yet. apiWalk walks them all."
      cell={(r, k) => k === 'short'
        ? <PreviewLink kind="room" id={r.vnum} to={`/map?room=${r.vnum}`}>{r.short || `Room ${r.vnum}`}</PreviewLink>
        : (r[k] || <span className="zero">–</span>)} />
  )
}
