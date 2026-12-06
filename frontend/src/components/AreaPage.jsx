import { useEffect, useMemo, useState } from 'react'
import { fetchJson } from '../api'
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
                onClick={() => by(c.key)}>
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

const MOB_COLUMNS = [
  { key: 'short', label: 'Monster', text: true },
  { key: 'threat', label: 'Threat', text: true, sort: (a, b) => THREATS.indexOf(a.threat) - THREATS.indexOf(b.threat) },
  { key: 'aggressive', label: 'Aggressive', text: true },
  { key: 'weakest', label: 'Weakest to', text: true },
  { key: 'rooms_seen', label: 'Rooms' },
  { key: 'times_seen', label: 'Seen' },
]

function MonsterTable({ monsters }) {
  return (
    <Table columns={MOB_COLUMNS} rows={monsters} first="short" empty="No monsters posted from here yet."
      cell={(m, k) => k === 'short'
        ? <PreviewLink kind="monster" id={m.id} to={`/monster/${m.id}`} className="map-mob">{m.short}</PreviewLink>
        : (m[k] ?? <span className="zero">–</span>)} />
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
