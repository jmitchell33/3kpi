import { useEffect, useMemo, useState } from 'react'
import { fetchAllPages } from '../api'
import { Link } from '../router'

// Every area on the map, with how much of it has been seen. Click one for its page
export default function AreasPage() {
  const [areas, setAreas] = useState(null)
  const [error, setError] = useState(null)
  const [search, setSearch] = useState('')
  const [seenOnly, setSeenOnly] = useState(false)

  useEffect(() => {
    fetchAllPages('/api/area/?mapped=1&counts=1&page_size=500').then(setAreas).catch(e => setError(e.message))
  }, [])

  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    return (areas || [])
      .filter(a => words.every(w => a.name.toLowerCase().includes(w)))
      .filter(a => !seenOnly || a.monsters > 0 || a.rooms_seen > 0)
  }, [areas, search, seenOnly])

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
                  <th className="col-text">Area</th>
                  <th className="col-num">Rooms</th>
                  <th className="col-num">Rooms seen</th>
                  <th className="col-num">Monsters</th>
                </tr>
              </thead>
              <tbody>
                {shown.map(a => (
                  <tr key={a.id}>
                    <td className="col-text"><Link to={`/area/${a.id}`}>{a.name}</Link></td>
                    <td className="col-num">{a.room_count}</td>
                    <td className={`col-num ${a.rooms_seen ? '' : 'zero'}`}>{a.rooms_seen || '·'}</td>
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
