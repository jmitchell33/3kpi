import { useEffect, useMemo, useState } from 'react'
import { fetchAllPages } from '../api'
import { Link, queryParam } from '../router'
import PreviewLink from './Preview'

const TYPES = { w: 'Weapon', a: 'Armour', i: 'Item', o: 'Object' }

// How heavy examine says it is, lightest first: a short label, and the order to sort by
const WEIGHTS = [
  ['It looks very light.', 'very light'],
  ['It looks light.', 'light'],
  ["It doesn't look too heavy.", 'medium'],
  ['It looks heavy.', 'heavy'],
  ['It looks very heavy.', 'very heavy'],
  ['It would take considerable effort to lift this.', 'huge'],
  ["You'll most likely herniate a disc lifting this.", 'herniating'],
]
const weightRank = w => WEIGHTS.findIndex(([full]) => full === w)
const weightLabel = w => (WEIGHTS.find(([full]) => full === w) || [null, w || ''])[1]

const FLAGS = [
  ['legendary', 'legendary'], ['enchanted', 'enchanted'], ['cursed', 'cursed'], ['unbreakable', 'unbreakable'],
  ['crafted', 'crafted'], ['bind_on_pickup', 'binds on pickup'], ['bind_on_equip', 'binds on equip'],
]

const fmt = n => (n === null || n === undefined || n === '' ? null : Number(n).toLocaleString())

// The columns, always shown. num: sorted as numbers, highest first on the first click
const BASE = [
  { key: 'short', label: 'Item', text: true },
  { key: 'area_name', label: 'Area', text: true },
  { key: 'from_name', label: 'From', text: true },
  { key: 'slot', label: 'Slot', text: true },
  { key: 'kind', label: 'Kind', text: true, show: i => i.kind || i.weapon_skill },
  { key: 'level_required', label: 'Level' },
  { key: 'wc_total', label: 'WC' },
  { key: 'ac_total', label: 'AC' },
  { key: 'hit_bonus', label: 'Hit' },
  { key: 'smd', label: 'SMD', show: i => (i.smd === null ? null : `${i.smd}%`) },
  { key: 'value_coins', label: 'Value', show: i => fmt(i.value_coins), title: i => i.value_tier },
  { key: 'weight', label: 'Weight', text: true, rank: i => weightRank(i.weight), show: i => weightLabel(i.weight) },
  { key: 'times_seen', label: 'Seen' },
]
const STATS = [['stats_str', 'Str'], ['stats_con', 'Con'], ['stats_int', 'Int'], ['stats_wis', 'Wis'], ['stats_dex', 'Dex'], ['stats_cha', 'Cha']]
  .map(([key, label]) => ({ key, label }))
const RESISTS = [['edged', 'Edged'], ['blunt', 'Blunt'], ['fire', 'Fire'], ['ice', 'Ice'], ['acid', 'Acid'], ['electricity', 'Elec'],
  ['mind', 'Mind'], ['energy', 'Energy'], ['poison', 'Poison'], ['radiation', 'Rad']].map(([key, label]) => ({ key, label }))

const empty = v => v === null || v === undefined || v === ''

// Every item, searchable and sortable by any column, with filters for area, slot and type, and the
// stats and resists as extra columns. /items?name=Ring of Hearts lists the versions of one name (a
// character's gear links here when several items share it)
export default function ItemsPage() {
  const name = queryParam('name')
  const [items, setItems] = useState(null)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState(queryParam('search'))
  const [area, setArea] = useState('')
  const [slot, setSlot] = useState('')
  const [type, setType] = useState('')
  const [flag, setFlag] = useState('')
  const [showStats, setShowStats] = useState(false)
  const [showResists, setShowResists] = useState(false)
  const [sort, setSort] = useState({ key: 'short', dir: 1 })

  useEffect(() => {
    setItems(null)
    const q = name ? `&name=${encodeURIComponent(name)}` : ''
    fetchAllPages(`/api/item/?page_size=500${q}`).then(setItems).catch(e => setError(e.message))
  }, [name])

  const columns = useMemo(
    () => [...BASE.slice(0, -1), ...(showStats ? STATS : []), ...(showResists ? RESISTS : []), BASE[BASE.length - 1]],
    [showStats, showResists])

  const choices = key => [...new Set((items || []).map(i => i[key]).filter(Boolean))].sort((a, b) => a.localeCompare(b))
  const areas = useMemo(() => choices('area_name'), [items])
  const slots = useMemo(() => choices('slot'), [items])

  const shown = useMemo(() => {
    const words = (search || '').toLowerCase().split(/\s+/).filter(Boolean)
    const col = columns.find(c => c.key === sort.key) || BASE[0]
    const value = i => (col.rank ? col.rank(i) : i[sort.key])
    return (items || [])
      .filter(i => !area || i.area_name === area)
      .filter(i => !slot || i.slot === slot)
      .filter(i => !type || i.type === type)
      .filter(i => !flag || i[flag])
      .filter(i => words.every(w => i.short.toLowerCase().includes(w)))
      .sort((a, b) => {
        const va = value(a)
        const vb = value(b)
        // Items without the number go last, whichever way it's sorted
        const ea = empty(va) || va === -1
        const eb = empty(vb) || vb === -1
        if (ea !== eb) return ea ? 1 : -1
        let cmp = 0
        if (!ea) cmp = col.text && !col.rank ? String(va).localeCompare(String(vb)) : Number(va) - Number(vb)
        return cmp * sort.dir || a.short.localeCompare(b.short)
      })
  }, [items, search, area, slot, type, flag, sort, columns])

  function sortBy(key) {
    const col = columns.find(c => c.key === key)
    setSort(s => ({ key, dir: s.key === key ? -s.dir : (col.text && !col.rank ? 1 : -1) }))
  }

  return (
    <div className="page">
      <Link to="/" className="back-link">← back to the Hall</Link>
      <h1 className="page-title">{name || 'Items'}</h1>
      <p className="section-note">
        {name
          ? <>Every stored item with this name. They differ in their stats. <Link to="/items">All items</Link></>
          : 'Every item 3kdb has posted. Click a column to sort by it, again to reverse. Items without that number go last.'}
      </p>
      {error && <p className="status-error">Error: {error}</p>}
      {!items && !error && <p className="status-loading">Loading items…</p>}
      {items && (
        <>
          <div className="table-tools">
            <input className="search" type="search" placeholder="Search items" value={search || ''} autoFocus
              onChange={e => setSearch(e.target.value)} aria-label="Search items" />
            <select className="search" value={area} onChange={e => setArea(e.target.value)} aria-label="Area">
              <option value="">Every area</option>
              {areas.map(a => <option key={a} value={a}>{a}</option>)}
            </select>
            <select className="search" value={slot} onChange={e => setSlot(e.target.value)} aria-label="Slot">
              <option value="">Every slot</option>
              {slots.map(s => <option key={s} value={s}>{s}</option>)}
            </select>
            <select className="search" value={type} onChange={e => setType(e.target.value)} aria-label="Type">
              <option value="">Every type</option>
              {Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select className="search" value={flag} onChange={e => setFlag(e.target.value)} aria-label="Flag">
              <option value="">Any flags</option>
              {FLAGS.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <label className="section-note"><input type="checkbox" checked={showStats} onChange={e => setShowStats(e.target.checked)} /> Stats</label>
            <label className="section-note"><input type="checkbox" checked={showResists} onChange={e => setShowResists(e.target.checked)} /> Resists</label>
            <span className="section-note">{shown.length} of {items.length}</span>
          </div>
          <div className="table-wrap">
            <table className="satchel">
              <thead>
                <tr>
                  {columns.map(c => (
                    <th key={c.key} className={`${c.text ? 'col-text' : 'col-num'} sortable ${sort.key === c.key ? 'sorted' : ''}`}
                      onClick={() => sortBy(c.key)} aria-sort={sort.key === c.key ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}>
                      {c.label}{sort.key === c.key && <span className="sort-arrow">{sort.dir > 0 ? '▲' : '▼'}</span>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map(i => (
                  <tr key={i.id}>
                    {columns.map(c => {
                      if (c.key === 'short') {
                        const flags = FLAGS.filter(([k]) => i[k]).map(([, v]) => v)
                        return (
                          <td key={c.key} className="col-text">
                            <PreviewLink kind="item" id={i.id} to={`/item/${i.id}`} className="item-link">{i.short}</PreviewLink>
                            {flags.map(f => <span key={f} className="tag" style={{ marginLeft: '0.4rem' }}>{f}</span>)}
                          </td>
                        )
                      }
                      const v = c.show ? c.show(i) : i[c.key]
                      return (
                        <td key={c.key} className={`${c.text ? 'col-text' : 'col-num'}${empty(v) ? ' zero' : ''}`} title={c.title ? c.title(i) : undefined}>
                          {empty(v) ? '–' : v}
                        </td>
                      )
                    })}
                  </tr>
                ))}
                {shown.length === 0 && <tr><td colSpan={columns.length} className="room-empty">No items match.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
