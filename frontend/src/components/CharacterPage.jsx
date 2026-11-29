import { useEffect, useState } from 'react'
import { capitalize, fetchJson } from '../api'
import { Link } from '../router'
import EternalPowersGrid from './EternalPowersGrid'
import SatchelTable from './SatchelTable'

// One character, opened from the Hall: their eternal powers and satchel.
// Equipment and stats join these once 3kdb posts them.
export default function CharacterPage({ name }) {
  const [data, setData] = useState(undefined)
  const [error, setError] = useState(null)

  useEffect(() => {
    setData(undefined)
    fetchJson(`/api/characters/${encodeURIComponent(name)}/`)
      .then(setData)
      .catch(err => setError(err.message))
  }, [name])

  const back = <Link to="/" className="back-link">← back to the Hall</Link>

  if (error) return <div className="page">{back}<div className="status-error">Error: {error}</div></div>
  if (data === undefined) return <div className="page">{back}<div className="status-loading">Loading {capitalize(name)}…</div></div>
  if (data === null) {
    return (
      <div className="page">
        {back}
        <div className="room">
          <h1 className="room-title">Nobody here</h1>
          <p className="room-desc">You don't see {capitalize(name)} anywhere. 3kpi has no data for that name yet.</p>
        </div>
      </div>
    )
  }

  return (
    <div className="page">
      {back}
      <h1 className="page-title">{capitalize(data.name)}</h1>

      <section className="section">
        <h2 className="section-title">Eternal powers</h2>
        {data.eternal_powers
          ? <EternalPowersGrid row={data.eternal_powers} />
          : <p className="room-empty">No eternal powers posted. Run apiPostEternal on this character.</p>}
      </section>

      <section className="section">
        <h2 className="section-title">Crafting satchel</h2>
        {data.satchel.length
          ? <SatchelTable rows={data.satchel} />
          : <p className="room-empty">No satchel posted. Run apiPostSatchel on this character.</p>}
      </section>

      <section className="section section-soon">
        <h2 className="section-title">Equipment and stats</h2>
        <p className="room-empty">Coming soon, once 3kdb posts them.</p>
      </section>
    </div>
  )
}
