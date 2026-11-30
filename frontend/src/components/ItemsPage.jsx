import { useEffect, useState } from 'react'
import { fetchJson } from '../api'
import { Link, navigate, queryParam } from '../router'
import PreviewLink from './Preview'

const TYPES = { w: 'Weapon', a: 'Armour', i: 'Item', o: 'Object' }

// All items, searchable. /items?name=Ring of Hearts lists the versions of one name
// (a character's gear links here when several items share it)
export default function ItemsPage() {
  const name = queryParam('name')
  const [search, setSearch] = useState(queryParam('search'))
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    const q = name ? `name=${encodeURIComponent(name)}` : `search=${encodeURIComponent(search)}`
    const t = setTimeout(() => {
      fetchJson(`/api/item/?page_size=200&${q}`).then(setData).catch(err => setError(err.message))
    }, name ? 0 : 250)
    return () => clearTimeout(t)
  }, [name, search])

  return (
    <div className="page">
      <Link to="/" className="back-link">← back to the Hall</Link>
      <h1 className="page-title">{name ? name : 'Items'}</h1>
      {name
        ? <p className="section-note">Every stored item with this name. They differ in their stats. <Link to="/items">All items</Link></p>
        : (
          <div className="table-tools">
            <input className="search" type="search" placeholder="Search items" value={search} autoFocus
              onChange={e => setSearch(e.target.value)} aria-label="Search items" />
            {data && <span className="section-note">{data.count} items</span>}
          </div>
        )}
      {error && <div className="status-error">Error: {error}</div>}
      {data && data.results.length === 0 && <p className="room-empty">No items found. apiPostItem in 3kdb adds them.</p>}
      {data && data.results.length > 0 && (
        <div className="table-wrap">
          <table className="satchel">
            <thead><tr><th className="col-text">Item</th><th className="col-text">Slot</th><th className="col-text">Type</th><th className="col-text">Class</th></tr></thead>
            <tbody>
              {data.results.map(i => (
                <tr key={i.id} className="click-row" onClick={() => navigate(`/item/${i.id}`)}>
                  <td className="col-text"><PreviewLink kind="item" id={i.id} to={`/item/${i.id}`} className="item-link">{i.short}</PreviewLink></td>
                  <td className="col-text">{i.slot}</td>
                  <td className="col-text">{TYPES[i.type] || ''}</td>
                  <td className="col-text">{i.classification}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
