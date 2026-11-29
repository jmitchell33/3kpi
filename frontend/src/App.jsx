import { useEffect } from 'react'
import { Link, match, usePath } from './router'
import HomeRoom from './components/HomeRoom'
import CharacterPage from './components/CharacterPage'
import EternalPowersTable from './components/EternalPowersTable'

function Page({ path }) {
  if (path === '/') return <HomeRoom />

  const character = match('/character/:name', path)
  if (character) return <CharacterPage name={character.name} />

  if (path === '/eternal') {
    return (
      <div className="page">
        <Link to="/" className="back-link">← back to the Hall</Link>
        <h1 className="page-title">Eternal powers</h1>
        <p className="section-note">Every character's powers. ▸ shows the cooldowns.</p>
        <EternalPowersTable />
      </div>
    )
  }

  return (
    <div className="room">
      <h1 className="room-title">A dead end</h1>
      <p className="room-desc">There's nothing here.</p>
      <p className="room-exits"><span className="room-exits-label">Obvious exits:</span> <Link to="/" className="room-exit">hall</Link></p>
    </div>
  )
}

export default function App() {
  const path = usePath()

  useEffect(() => {
    const character = match('/character/:name', path)
    document.title = character ? `${character.name} · 3KPI` : '3KPI'
  }, [path])

  return (
    <div className="app">
      <header className="site-header">
        <Link to="/" className="site-name">3KPI</Link>
        <span className="site-tagline">3 Kingdoms data, posted from 3kdb</span>
      </header>
      <main>
        <Page path={path} />
      </main>
    </div>
  )
}
