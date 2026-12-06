import { useEffect, useState } from 'react'
import { capitalize, fetchJson } from '../api'
import { Link } from '../router'

// The front page, drawn like a room in the game: a title, a description, the
// exits, and your characters standing in it. Click one to see their page.
export default function HomeRoom() {
  const [characters, setCharacters] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetchJson('/api/characters/')
      .then(setCharacters)
      .catch(err => setError(err.message))
  }, [])

  return (
    <div className="room">
      <h1 className="room-title">The 3KPI Hall</h1>
      <p className="room-desc">
        A wide stone hall where your heroes gather between adventures. Banners from a
        hundred realms hang from the rafters, and a great ledger on a lectern records
        every power, component and treasure they have brought back.
      </p>
      <p className="room-exits">
        <span className="room-exits-label">Obvious exits:</span>{' '}
        <Link to="/eternal" className="room-exit">eternal</Link>
        <Link to="/items" className="room-exit">items</Link>
        <Link to="/bench" className="room-exit">bench</Link>
        <Link to="/map" className="room-exit">map</Link>
        <Link to="/areas" className="room-exit">areas</Link>
        <Link to="/monsters" className="room-exit">monsters</Link>
      </p>

      <div className="room-contents">
        {error && <div className="status-error">Error: {error}</div>}
        {!characters && !error && <div className="status-loading">Looking around…</div>}
        {characters && characters.length === 0 && (
          <p className="room-empty">The hall is empty. Post a satchel or eternal powers from 3kdb to see someone here.</p>
        )}
        {characters && characters.map(c => (
          <Link key={c.name} to={`/character/${encodeURIComponent(c.name)}`} className="room-player">
            <span className="room-player-name">{capitalize(c.name)}</span>
            {c.guild ? ` the ${c.guild}` : ''}
            {c.level ? ` (level ${c.level})` : ''} is standing here.
            <span className="room-player-tags">
              {c.has_eternal_powers && <span className="tag">eternal powers</span>}
              {c.satchel_entries > 0 && <span className="tag">satchel</span>}
            </span>
          </Link>
        ))}
      </div>
    </div>
  )
}
