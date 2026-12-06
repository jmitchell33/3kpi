import { useEffect, useMemo, useState } from 'react'
import { fetchAllPages } from '../api'
import { Link } from '../router'

const COLUMNS = [
  { key: 'name', label: 'Area', text: true },
  { key: 'room_count', label: 'Rooms' },
  { key: 'rooms_seen', label: 'Rooms seen' },
  { key: 'unseen', label: 'Unseen' },
  { key: 'monsters', label: 'Monsters' },
]

// Every area on the map, with how much of it has been seen. Click one for its page, or a heading to sort by it
export default function AreasPage() {
  const [areas, setAreas] = useState(null)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const [seenOnly, setSeenOnly] = useState(false)
  const [sort, setSort] = useState({ key: 'name', dir: 1 })

  useEffect(() => {
    fetchAllPages('/api/area/?mapped=1&counts=1&page_size=500').then(setAreas).catch(e => setError(e.message))
  }, [])

  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    const col = COLUMNS.find(c => c.key === sort.key)
    return (areas || [])
      .map(a => ({ ...a, unseen: Math.max(0, (a.room_count || 0) - (a.rooms_seen || 0)) }))
      .filter(a => words.every(w => a.name.toLowerCase().includes(w)))
      .filter(a => !seenOnly || a.monsters > 0 || a.rooms_seen > 0)
      .sort((a, b) => {
        const cmp = col.text ? a.name.localeCompare(b.name) : (a[sort.key] || 0) - (b[sort.key] || 0)
        return cmp * sort.dir || a.name.localeCompare(b.name)
      })
  }, [areas, search, seenOnly, sort])

  // A heading clicked again turns the order round. Numbers start biggest first
  function sortBy(key) {
    setSort(s => ({ key, dir: s.key === key ? -s.dir : (COLUMNS.find(c => c.key === key).text ? 1 : -1) }))
  }

  return (
    <div className="page">
      <Link to="/" className="back-link">← back to the Hall</Link>
      <h1 className="page-title">Areas</h1>
      <p className="section-note">Every area on the map. Open one for its map, monsters, items and rooms.</p>
      {error && <p className="status-error">{error}</p>}
      {!areas && !error && <p className="status-loading">Loading areas…</p>}
      {areas && (
        <>
          <div className="table-tools">
            <input className="search" type="search" placeholder="Search areas" value={search}
              onChange={e => setSearch(e.target.value)} aria-label="Search areas" />
            <label className="section-note">
              <input type="checkbox" checked={seenOnly} onChange={e => setSeenOnly(e.target.checked)} /> only ones with something seen
            </label>
            <span className="section-note">{shown.length} of {areas.length}</span>
          </div>
          <div className="table-wrap">
            <table className="satchel">
              <thead>
                <tr>
                  {COLUMNS.map(c => (
                    <th key={c.key} className={`${c.text ? 'col-text' : 'col-num'} sortable ${sort.key === c.key ? 'sorted' : ''}`}
                      onClick={() => sortBy(c.key)}
                      aria-sort={sort.key === c.key ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}>
                      {c.label}{sort.key === c.key && <span className="sort-arrow">{sort.dir > 0 ? '▲' : '▼'}</span>}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {shown.map(a => (
                  <tr key={a.id}>
                    <td className="col-text"><Link to={`/area/${a.id}`}>{a.name}</Link></td>
                    <td className="col-num">{a.room_count}</td>
                    <td className={`col-num ${a.rooms_seen ? '' : 'zero'}`}>{a.rooms_seen || '·'}</td>
                    <td className={`col-num ${a.unseen ? '' : 'zero'}`}>{a.unseen || '·'}</td>
                    <td className={`col-num ${a.monsters ? '' : 'zero'}`}>{a.monsters || '·'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}
