import { useEffect, useState } from 'react'
import { capitalize, fetchJson } from '../api'
import { Link } from '../router'
import { Equipment, GuildScore, Inventory, ProfileHeader, ScoreAndStats } from './CharacterProfile'
import EternalPowersGrid from './EternalPowersGrid'
import SatchelTable from './SatchelTable'

// One character, opened from the Hall: score, guild score and stats, what they wear and
// carry (from apiPostCharacter), then their eternal powers and satchel.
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
      <ProfileHeader profile={data.profile} />

      {data.profile ? (
        <>
          <section className="section">
            <h2 className="section-title">Score and stats</h2>
            <ScoreAndStats profile={data.profile} />
          </section>
          <section className="section">
            <h2 className="section-title">Guild</h2>
            <GuildScore profile={data.profile} />
          </section>
          <section className="section">
            <h2 className="section-title">Equipment</h2>
            <Equipment profile={data.profile} />
          </section>
          <section className="section">
            <Inventory profile={data.profile} />
          </section>
        </>
      ) : (
        <section className="section">
          <h2 className="section-title">Equipment and stats</h2>
          <p className="room-empty">Nothing posted yet. Run apiPostCharacter on this character.</p>
        </section>
      )}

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
    </div>
  )
}
