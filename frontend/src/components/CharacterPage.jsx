import { useEffect, useState } from 'react'
import { capitalize, fetchJson } from '../api'
import { Link } from '../router'
import { EternalScreens, Equipment, GuildScore, GuildScreen, guildScreenLabel, Inventory, Mskills, ProfileHeader, ScoreAndStats } from './CharacterProfile'
import EternalPowersGrid from './EternalPowersGrid'
import SatchelTable from './SatchelTable'

const ETERNAL_SCREENS = ['ehp', 'egs', 'etrain']
// Screens shown with score and stats, not as guild sections of their own
const SCORE_SCREENS = ['craft', 'profs']

function Empty({ children }) {
  return <p className="room-empty">{children}</p>
}

// The sections of a character's page, in the order the list shows them. count is the
// small number beside a name in the list, empty is true when nothing is posted for it
function sectionsFor(data) {
  const p = data.profile
  const noProfile = <Empty>Nothing posted yet. Run apiPostCharacter on this character.</Empty>
  const eternal = data.eternal_powers
  const ready = eternal
    ? Object.keys(eternal).filter(k => !k.startsWith('cooldown_') && eternal[k] === true &&
        !(eternal[`cooldown_${k}`] && new Date(eternal[`cooldown_${k}`]) > Date.now())).length
    : 0
  return [
    { id: 'score', label: 'Score and stats', empty: !p?.score_updated && !p?.stats_updated,
      render: () => (p ? <ScoreAndStats profile={p} /> : noProfile) },
    // Each guild screen (gs, gs2 ...) is a section of its own. Posted before screens were kept apart: one Guild section
    ...(p?.guild_score?.screens?.length
      ? p.guild_score.screens.filter(screen => !ETERNAL_SCREENS.includes(screen.name) && !SCORE_SCREENS.includes(screen.name)).map(screen => ({
        id: `guild-${screen.name}`, label: guildScreenLabel(screen.name),
        render: () => <GuildScreen profile={p} screen={screen} />,
      }))
      : [{ id: 'guild', label: 'Guild', empty: !p?.guild_score_updated,
        render: () => (p ? <GuildScore profile={p} /> : noProfile) }]),
    // Eternal's own screens together: its hp line, then (gs, then (train
    ...(p?.guild_score?.screens?.some(s => ETERNAL_SCREENS.includes(s.name))
      ? [{ id: 'eternal-guild', label: 'Eternal', render: () => <EternalScreens profile={p} /> }]
      : []),
    { id: 'mskills', label: 'Mud skills', empty: !p?.mskills_updated,
      count: p?.mskills?.points_total != null ? `${p.mskills.points_left} left` : null,
      render: () => (p ? <Mskills profile={p} /> : noProfile) },
    { id: 'equipment', label: 'Equipment', count: p?.equipment.length, empty: !p?.equipment.length,
      render: () => (p ? <Equipment profile={p} /> : noProfile) },
    { id: 'inventory', label: 'Inventory', count: p?.inventory.length, empty: !p?.inventory.length,
      render: () => (p ? <Inventory profile={p} /> : noProfile) },
    { id: 'eternal', label: 'Eternal powers', count: eternal ? `${ready} ready` : null, empty: !eternal,
      render: () => (eternal
        ? <EternalPowersGrid row={eternal} />
        : <Empty>No eternal powers posted. Run apiPostEternal on this character.</Empty>) },
    { id: 'visited', label: 'Visited', render: () => <Visited name={data.profile?.name || data.name} /> },
    { id: 'satchel', label: 'Crafting satchel', count: data.satchel.length, empty: !data.satchel.length,
      render: () => (data.satchel.length
        ? <SatchelTable rows={data.satchel} />
        : <Empty>No satchel posted. Run apiPostSatchel on this character.</Empty>) },
  ]
}

// The open section is in the address (#satchel), so a link or a reload opens the same one
function useHashSection() {
  const [hash, setHash] = useState(window.location.hash.slice(1))
  useEffect(() => {
    const onChange = () => setHash(window.location.hash.slice(1))
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  function open(id) {
    window.history.replaceState({}, '', `${window.location.pathname}#${id}`)
    setHash(id)
  }
  return [hash, open]
}

// One character, opened from the Hall. A list of sections on the left (a row of tabs
// on a phone), and the one picked shows on the right
export default function CharacterPage({ name }) {
  const [data, setData] = useState(undefined)
  const [error, setError] = useState(null)
  const [hash, open] = useHashSection()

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

  const sections = sectionsFor(data)
  // With no section in the address, open the first one that has something in it
  const current = sections.find(s => s.id === hash) || sections.find(s => !s.empty) || sections[0]

  return (
    <div className="page">
      {back}
      <div>
        <h1 className="page-title">{capitalize(data.name)}</h1>
        <ProfileHeader profile={data.profile} />
      </div>

      <div className="char-layout">
        <nav className="char-nav" aria-label={`${capitalize(data.name)}'s sections`}>
          {sections.map(s => (
            <a
              key={s.id}
              href={`#${s.id}`}
              className={`char-nav-item ${s.id === current.id ? 'active' : ''} ${s.empty ? 'is-empty' : ''}`}
              aria-current={s.id === current.id ? 'page' : undefined}
              onClick={e => { e.preventDefault(); open(s.id) }}
            >
              <span>{s.label}</span>
              {s.count !== null && s.count !== undefined && <span className="char-nav-count">{s.count}</span>}
            </a>
          ))}
        </nav>

        <section className="section char-panel" aria-labelledby="char-panel-title">
          <h2 className="section-title" id="char-panel-title">{current.label}</h2>
          {current.render()}
        </section>
      </div>
    </div>
  )
}
// The areas this character has been in, with how many of each area's rooms
function Visited({ name }) {
  const [areas, setAreas] = useState(null)
  useEffect(() => {
    fetchJson(`/api/characters/${encodeURIComponent(name)}/visited/`).then(setAreas).catch(() => setAreas([]))
  }, [name])
  if (!areas) return <p className="status-loading">Loading…</p>
  if (!areas.length) return <Empty>No rooms posted from this character yet. apiAuto or apiWalk post each room you go in.</Empty>
  return (
    <>
      <h3 className="sub-title">Areas visited <span className="section-note">{areas.length}</span></h3>
      <div className="table-wrap">
        <table className="satchel">
          <thead><tr><th className="col-text">Area</th><th className="col-num">Rooms visited</th><th className="col-num">Of</th><th className="col-num">%</th></tr></thead>
          <tbody>
            {areas.map(a => (
              <tr key={a.area_id}>
                <td className="col-text"><Link to={`/area/${a.area_id}`}>{a.area}</Link></td>
                <td className="col-num">{a.visited}</td>
                <td className="col-num">{a.rooms}</td>
                <td className="col-num">{a.rooms ? Math.round((100 * a.visited) / a.rooms) : 0}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  )
}

