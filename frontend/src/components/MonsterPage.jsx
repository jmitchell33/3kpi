import { useEffect, useState } from 'react'
import { fetchJson } from '../api'
import { Link } from '../router'

// One monster: what it looks like, a bard's lore of it, where it's been seen and what it carried
export default function MonsterPage({ id }) {
  const [mob, setMob] = useState(undefined)
  const [error, setError] = useState(null)

  useEffect(() => {
    setMob(undefined)
    fetchJson(`/api/monster/${id}/`).then(setMob).catch(e => setError(e.message))
  }, [id])

  if (error) return <p className="status-error">{error}</p>
  if (mob === undefined) return <p className="status-loading">Loading…</p>
  if (mob === null) return <p className="room-empty">No monster #{id}.</p>

  // Every value each lore field has had, across all the bard's lores of it (one turkey hits with fire, the next edged)
  const lore = mob.lore || {}
  const seen = lore.seen || {}
  const all = key => (seen[key] || (lore[key] ? [lore[key]] : [])).join(', ')
  const facts = [['Race', all('race')], ['Threat', all('threat')], ['Alignment', all('alignment')],
    ['Aggressive', all('aggressive') || (lore.lines?.length ? 'no' : '')], ['Inventory', all('inventory')]]
    .filter(([, v]) => v)
  const enhancements = Object.keys(seen).some(k => k.startsWith('enh:'))
    ? Object.entries(seen).filter(([k]) => k.startsWith('enh:')).map(([k, v]) => [k.slice(4), v.join(', ')])
    : (lore.enhancements || [])

  return (
    <div className="page">
      <Link to="/monsters" className="back-link">← all monsters</Link>
      <h1 className="page-title">{mob.short}</h1>
      <p className="section-note">
        {mob.area || 'Area unknown'} · seen {mob.times_seen}× in {mob.rooms_seen} room{mob.rooms_seen === 1 ? '' : 's'}
      </p>

      <section className="section">
        <h2 className="section-title">Description</h2>
        {mob.description ? <p className="item-desc">{mob.description}</p> : <p className="room-empty">No description yet.</p>}
      </section>

      <section className="section">
        <h2 className="section-title">Bard Lore</h2>
        {lore.lines?.length ? (
          <>
            {facts.length > 0 && <dl className="facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>}
            {enhancements.length > 0 && (
              <>
                <h3 className="sub-title">Enhancements</h3>
                <dl className="lore-list">{enhancements.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
              </>
            )}
            {lore.lored > 1 && <p className="section-note">From {lore.lored} lores. Where one varies, every value seen is listed.</p>}
          </>
        ) : <p className="room-empty">Not lored yet. A bard's apiPostMonster or apiAuto adds it.</p>}
      </section>

      <section className="section">
        <h2 className="section-title">Seen in</h2>
        {mob.sightings?.length ? (
          <ul className="plain-list">
            {mob.sightings.map((s, i) => (
              <li key={i}>
                <Link to={`/map?room=${s.roomID}`}>{s.room_short || `Room ${s.roomID}`}</Link>
                {s.area ? ` · ${s.area}` : ''} · {s.times_seen}×{s.most_at_once > 1 ? `, up to ${s.most_at_once} at once` : ''}
              </li>
            ))}
          </ul>
        ) : <p className="room-empty">No rooms yet.</p>}
      </section>

      {mob.carries?.length > 0 && (
        <section className="section">
          <h2 className="section-title">Seen carrying</h2>
          <ul className="plain-list">
            {mob.carries.map(c => (
              <li key={c.name}>
                {c.item ? <Link to={`/item/${c.item}`}>{c.name}</Link> : c.name}
                {c.times_seen > 1 ? <span className="section-note"> ×{c.times_seen}</span> : null}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
