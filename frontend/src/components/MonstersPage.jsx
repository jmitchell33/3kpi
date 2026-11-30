import { useEffect, useMemo, useState } from 'react'
import { fetchAllPages } from '../api'
import { Link } from '../router'
import PreviewLink from './Preview'

const THREATS = ['trivial', 'easy', 'moderate', 'challenging', 'hard', 'dangerous', 'deadly']

const COLUMNS = [
  { key: 'short', label: 'Monster', text: true },
  { key: 'area_name', label: 'Area', text: true },
  { key: 'threat', label: 'Threat', text: true },
  { key: 'rooms_seen', label: 'Rooms' },
  { key: 'times_seen', label: 'Seen' },
]

// Every monster seen: search by name, pick an area, sort by any column. Each links to its page
export default function MonstersPage() {
  const [mobs, setMobs] = useState(null)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const [area, setArea] = useState('')
  const [sort, setSort] = useState({ key: 'short', dir: 1 })

  useEffect(() => {
    fetchAllPages('/api/monster/?page_size=500').then(setMobs).catch(e => setError(e.message))
  }, [])

  const areas = useMemo(
    () => [...new Set((mobs || []).map(m => m.area_name).filter(Boolean))].sort((a, b) => a.localeCompare(b)),
    [mobs])

  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    const col = COLUMNS.find(c => c.key === sort.key)
    return (mobs || [])
      .filter(m => !area || m.area_name === area)
      .filter(m => words.every(w => m.short.toLowerCase().includes(w)))
      .sort((a, b) => {
        let cmp
        if (sort.key === 'threat') cmp = THREATS.indexOf(a.threat) - THREATS.indexOf(b.threat)
        else if (col.text) cmp = String(a[sort.key] || '').localeCompare(String(b[sort.key] || ''))
        else cmp = (a[sort.key] || 0) - (b[sort.key] || 0)
        return cmp * sort.dir || a.short.localeCompare(b.short)
      })
  }, [mobs, search, area, sort])

  function sortBy(key) {
    setSort(s => ({ key, dir: s.key === key ? -s.dir : (COLUMNS.find(c => c.key === key).text ? 1 : -1) }))
  }

  return (
    <div className="page">
      <Link to="/" className="back-link">← back to the Hall</Link>
      <h1 className="page-title">Monsters</h1>
      <p className="section-note">Every monster 3kdb has posted. Click one for its description, lore, rooms and what it carries.</p>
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
            <span className="section-note">{shown.length} of {mobs.length}</span>
          </div>
          <div className="table-wrap">
            <table className="satchel">
              <thead>
                <tr>
                  {COLUMNS.map(c => (
                    <th key={c.key} className={`${c.text ? 'col-text' : 'col-num'} sortable ${sort.key === c.key ? 'sorted' : ''}`}
                      onClick={() => sortBy(c.key)} aria-sort={sort.key === c.key ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}>
                      {c.label}{sort.key === c.key && <span className="sort-arrow">{sort.dir > 0 ? '▲' : '▼'}</span>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map(m => (
                  <tr key={m.id}>
                    <td className="col-text"><PreviewLink kind="monster" id={m.id} to={`/monster/${m.id}`} className="map-mob">{m.short}</PreviewLink></td>
                    <td className="col-text">{m.area_name || '–'}</td>
                    <td className="col-text">{m.threat || <span className="zero">not lored</span>}</td>
                    <td className="col-num">{m.rooms_seen}</td>
                    <td className="col-num">{m.times_seen}</td>
                  </tr>
                ))}
                {shown.length === 0 && <tr><td colSpan={COLUMNS.length} className="room-empty">No monsters match.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
