import { useEffect, useMemo, useState } from 'react'
import { fetchAllPages, xpText, XP_STEP_NOTE } from '../api'
import { Link } from '../router'
import PreviewLink from './Preview'

const THREATS = ['trivial', 'easy', 'moderate', 'challenging', 'hard', 'dangerous', 'deadly']

const fmt = n => (n === null || n === undefined ? null : Number(n).toLocaleString())
const empty = v => v === null || v === undefined || v === ''

// text: sorted A to Z first. The rest are numbers, highest first on the first click
const BASE = [
  { key: 'short', label: 'Monster', text: true },
  { key: 'area_name', label: 'Area', text: true },
  { key: 'threat', label: 'Threat', text: true, rank: m => THREATS.indexOf(m.threat) },
  { key: 'kills', label: 'Kills', show: m => m.kills || null },
  { key: 'class_max', label: 'Class', show: m => fmt(m.class_max) },
  { key: 'coins_avg', label: 'Coins', show: m => fmt(m.coins_avg), title: 'Average coins a kill' },
  { key: 'xp_avg', label: 'XP', show: m => xpText(m.xp_avg), title: 'Average xp a kill. ≤ 8,192: ' + XP_STEP_NOTE },
  { key: 'rounds_avg', label: 'Rounds', title: 'Average rounds to kill it' },
  { key: 'items_carried', label: 'Items', show: m => m.items_carried || null, title: 'Different things seen carried' },
  { key: 'rooms_seen', label: 'Rooms' },
  { key: 'times_seen', label: 'Seen' },
]
const MORE = [
  { key: 'race', label: 'Race', text: true },
  { key: 'alignment', label: 'Alignment', text: true },
  { key: 'coins_max', label: 'Coins best', show: m => fmt(m.coins_max) },
  { key: 'xp_max', label: 'XP best', show: m => xpText(m.xp_max) },
  { key: 'damage_dealt_avg', label: 'Dmg dealt', show: m => fmt(m.damage_dealt_avg), title: 'Average damage dealt to it a kill' },
  { key: 'damage_received_avg', label: 'Dmg taken', show: m => fmt(m.damage_received_avg), title: 'Average damage it did a kill' },
  { key: 'scaler', label: 'Scaler', show: m => m.scaler || null },
]

// Every monster seen: search by name, filter by area and threat, sort by any column, with what its
// fights paid out. Each links to its page
export default function MonstersPage() {
  const [mobs, setMobs] = useState(null)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const [area, setArea] = useState('')
  const [threat, setThreat] = useState('')
  const [fought, setFought] = useState(false)
  const [more, setMore] = useState(false)
  const [sort, setSort] = useState({ key: 'short', dir: 1 })

  useEffect(() => {
    fetchAllPages('/api/monster/?page_size=500').then(setMobs).catch(e => setError(e.message))
  }, [])

  const columns = useMemo(() => (more ? [...BASE.slice(0, 3), ...MORE.slice(0, 2), ...BASE.slice(3, 7), ...MORE.slice(2), ...BASE.slice(7)] : BASE), [more])

  const areas = useMemo(
    () => [...new Set((mobs || []).map(m => m.area_name).filter(Boolean))].sort((a, b) => a.localeCompare(b)),
    [mobs])

  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    const col = columns.find(c => c.key === sort.key) || BASE[0]
    const value = m => (col.rank ? col.rank(m) : m[sort.key])
    return (mobs || [])
      .filter(m => !area || m.area_name === area)
      .filter(m => !threat || m.threat === threat)
      .filter(m => !fought || m.kills > 0)
      .filter(m => words.every(w => m.short.toLowerCase().includes(w) || (m.short_name || '').toLowerCase().includes(w)))
      .sort((a, b) => {
        const va = value(a)
        const vb = value(b)
        // Monsters without the number go last, whichever way it's sorted
        const ea = empty(va) || va === -1 || (!col.text && !va)
        const eb = empty(vb) || vb === -1 || (!col.text && !vb)
        if (ea !== eb) return ea ? 1 : -1
        let cmp = 0
        if (!ea) cmp = col.text && !col.rank ? String(va).localeCompare(String(vb)) : Number(va) - Number(vb)
        return cmp * sort.dir || a.short.localeCompare(b.short)
      })
  }, [mobs, search, area, threat, fought, sort, columns])

  function sortBy(key) {
    const col = columns.find(c => c.key === key)
    setSort(s => ({ key, dir: s.key === key ? -s.dir : (col.text && !col.rank ? 1 : -1) }))
  }

  return (
    <div className="page">
      <Link to="/" className="back-link">← back to the Hall</Link>
      <h1 className="page-title">Monsters</h1>
      <p className="section-note">
        Every monster 3kdb has posted. Click a column to sort by it, again to reverse; monsters without that number go last.
        Coins, XP and rounds are averages over its kills.
      </p>
      {error && <p className="status-error">{error}</p>}
      {!mobs && !error && <p className="status-loading">Loading monsters…</p>}
      {mobs && (
        <>
          <div className="table-tools">
            <input className="search" type="search" placeholder="Search monsters" value={search}
              onChange={e => setSearch(e.target.value)} aria-label="Search monsters" />
            <select className="search" value={area} onChange={e => setArea(e.target.value)} aria-label="Area">
              <option value="">Every area</option>
              {areas.map(a => <option key={a} value={a}>{a}</option>)}
            </select>
            <select className="search" value={threat} onChange={e => setThreat(e.target.value)} aria-label="Threat">
              <option value="">Any threat</option>
              {THREATS.map(t => <option key={t} value={t}>{t}</option>)}
            </select>
            <label className="section-note"><input type="checkbox" checked={fought} onChange={e => setFought(e.target.checked)} /> Killed only</label>
            <label className="section-note"><input type="checkbox" checked={more} onChange={e => setMore(e.target.checked)} /> More columns</label>
            <span className="section-note">{shown.length} of {mobs.length}</span>
          </div>
          <div className="table-wrap">
            <table className="satchel">
              <thead>
                <tr>
                  {columns.map(c => (
                    <th key={c.key} className={`${c.text ? 'col-text' : 'col-num'} sortable ${sort.key === c.key ? 'sorted' : ''}`}
                      title={c.title} onClick={() => sortBy(c.key)}
                      aria-sort={sort.key === c.key ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}>
                      {c.label}{sort.key === c.key && <span className="sort-arrow">{sort.dir > 0 ? '▲' : '▼'}</span>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map(m => (
                  <tr key={m.id}>
                    {columns.map(c => {
                      if (c.key === 'short') {
                        return (
                          <td key={c.key} className="col-text">
                            <PreviewLink kind="monster" id={m.id} to={`/monster/${m.id}`} className="map-mob">{m.short}</PreviewLink>
                            {m.short_name && <span className="tag" style={{ marginLeft: '0.4rem' }} title="What the game calls it in a fight">{m.short_name}</span>}
                          </td>
                        )
                      }
                      if (c.key === 'threat') {
                        return <td key={c.key} className="col-text">{m.threat || <span className="zero">not lored</span>}</td>
                      }
                      const v = c.show ? c.show(m) : m[c.key]
                      return (
                        <td key={c.key} className={`${c.text ? 'col-text' : 'col-num'}${empty(v) ? ' zero' : ''}`}>
                          {empty(v) ? '–' : v}
                        </td>
                      )
                    })}
                  </tr>
                ))}
                {shown.length === 0 && <tr><td colSpan={columns.length} className="room-empty">No monsters match.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
