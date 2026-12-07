import { useEffect, useState } from 'react'
import { fetchJson, xpText, XP_STEP_NOTE } from '../api'
import { Link, navigate } from '../router'
import { useAuth } from '../auth'
import PreviewLink from './Preview'

// One monster: what it looks like, a bard's lore of it, where it's been seen and what it carried
export default function MonsterPage({ id }) {
  const [mob, setMob] = useState(undefined)
  const [error, setError] = useState(null)
  const [editing, setEditing] = useState(false)
  const { me, send } = useAuth()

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
      {me?.is_staff && !editing && (
        <div className="staff-bar">
          <button type="button" className="button" onClick={() => setEditing(true)}>Edit</button>
          <button type="button" className="button button-danger" onClick={async () => {
            if (!window.confirm(`Delete monster #${mob.id}, ${mob.short}? Its sightings go with it. This can't be undone.`)) return
            try { await send('DELETE', `/api/monster/${mob.id}/`); navigate('/monsters') } catch (e) { setError(e.message) }
          }}>Delete</button>
        </div>
      )}
      {editing && <MonsterEditor mob={mob} send={send} onDone={saved => { setEditing(false); if (saved) setMob(saved) }} />}
      <p className="section-note">
        {mob.area || 'Area unknown'}{mob.short_name ? <> · called {mob.short_name} in a fight</> : null} · seen {mob.times_seen}× in {mob.rooms_seen} room{mob.rooms_seen === 1 ? '' : 's'}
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

      <ThoughtWave ev={mob.evaluation} />

      <PsychicImpression pi={mob.impression} />

      <BioScan gs={mob.scan} />

      <Fights f={mob.fights} />

      <section className="section">
        <h2 className="section-title">Seen in</h2>
        {mob.sightings?.length ? (
          <ul className="plain-list">
            {mob.sightings.map((s, i) => (
              <li key={i}>
                <PreviewLink kind="room" id={s.roomID} to={`/map?room=${s.roomID}`}>{s.room_short || `Room ${s.roomID}`}</PreviewLink>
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
                {c.item ? <PreviewLink kind="item" id={c.item} to={`/item/${c.item}`}>{c.name}</PreviewLink> : c.name}
                {c.times_seen > 1 ? <span className="section-note"> ×{c.times_seen}</span> : null}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}

const DAMAGE_TYPES = ['Edged', 'Blunt', 'Fire', 'Ice', 'Acid', 'Electric', 'Mind', 'Energy', 'Poison', 'Radiation']

// A bard's thought wave: how it fights, how tough it is, and its armour out of 10 for each damage type.
// Where waves have differed, the armour shows its range (6–7)
function ThoughtWave({ ev }) {
  if (!ev || !ev.waves) {
    return (
      <section className="section">
        <h2 className="section-title">Thought Wave</h2>
        <p className="room-empty">No thought wave yet. A bard's thought wave on it adds one.</p>
      </section>
    )
  }
  const seen = ev.ac_seen || {}
  // The game's lines without their This None, as sentences. A best defended line cut off before its damage type
  // (posted by an older 3kdb) is left out
  const offense = (ev.offense_seen || ev.offense || [])
    .filter(l => !/^is (best defended against|most susceptible to)\s*$/.test(l))
  const armour = kind => {
    const v = seen[kind] || (ev.ac?.[kind] != null ? [ev.ac[kind]] : [])
    if (!v.length) return null
    return v.length > 1 ? `${Math.min(...v)}–${Math.max(...v)}` : `${v[0]}`
  }
  return (
    <section className="section">
      <h2 className="section-title">Thought Wave</h2>
      {offense.length > 0 && <ul className="plain-list">{offense.map(l => <li key={l}>It {l}.</li>)}</ul>}
      {ev.withstand && <p className="section-note">It {ev.withstand}.</p>}
      <h3 className="sub-title">Armour, out of 10</h3>
      <dl className="facts">
        {DAMAGE_TYPES.filter(k => armour(k) != null).map(k => (
          <div key={k}>
            <dt>{k}</dt>
            <dd className={k === ev.best ? 'bonus-up' : k === ev.weakest ? 'bonus-down' : ''}>{armour(k)}</dd>
          </div>
        ))}
      </dl>
      <p className="section-note">
        {ev.best && <>Best defended against <span className="bonus-up">{ev.best}</span>. </>}
        {ev.weakest && <>Most susceptible to <span className="bonus-down">{ev.weakest}</span>. </>}
        {ev.waves > 1 && `From ${ev.waves} thought waves.`}
      </p>
    </section>
  )
}
// A Psicorps psychic impression: its offensive risk and melee risk per swing as bars (filled out of the bar's
// length), its defences as the game marks them on its scale, and its attributes and overall rating
function PsychicImpression({ pi }) {
  if (!pi || !pi.impressions) {
    return (
      <section className="section">
        <h2 className="section-title">Psychic Impression</h2>
        <p className="room-empty">No psychic impression yet. A Psicorps [pi on it adds one.</p>
      </section>
    )
  }
  const bar = b => (b ? `${b.filled} / ${b.of}${b.over ? ' and beyond' : ''}` : '—')
  const melee = Object.entries(pi.melee || {})
  const defense = Object.entries(pi.defense || {})
  const specials = pi.specials || []
  const attributes = Object.entries(pi.attributes || {}).filter(([k]) => k !== 'Overall Assessment Rating')
  const ratings = pi.ratings_seen || []
  return (
    <section className="section">
      <h2 className="section-title">Psychic Impression</h2>
      <dl className="facts">
        <div><dt>Overall rating</dt><dd>{pi.rating ?? '—'}</dd></div>
        <div><dt>Offensive risk</dt><dd>{bar(pi.offense)}</dd></div>
        {attributes.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
      </dl>
      {melee.length > 0 && (
        <>
          <h3 className="sub-title">Melee risk per swing</h3>
          <dl className="facts">{melee.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{bar(v)}</dd></div>)}</dl>
        </>
      )}
      {defense.length > 0 && (
        <>
          <h3 className="sub-title">Defences</h3>
          <dl className="facts">{defense.map(([k, v]) => <div key={k}><dt>{k}</dt><dd><code>{v}</code></dd></div>)}</dl>
        </>
      )}
      {specials.length > 0 && (
        <>
          <h3 className="sub-title">Special attacks</h3>
          <dl className="facts">{specials.map(sp => <div key={sp.n}><dt>{sp.n}. {sp.kind}</dt><dd>{bar(sp.risk)}</dd></div>)}</dl>
        </>
      )}
      <p className="section-note">
        {pi.impressions > 1 && `From ${pi.impressions} impressions. `}
        {ratings.length > 1 && `Ratings seen: ${ratings.join(', ')}.`}
      </p>
    </section>
  )
}
// A Gentech bio scan: its overall, attack and defence scores, accuracy and damage kinds, bonuses, and its
// anomalies (Fear, Stun ... as Yes or No)
const SCAN_TOP = ['Overall', 'ATK', 'DEF', 'Accuracy', 'Comp Bonus', 'Damage Bonus', 'Prop Comp Bonus', 'Of Enemies Scanned']
function BioScan({ gs }) {
  if (!gs || !gs.scans) {
    return (
      <section className="section">
        <h2 className="section-title">Bio Scan</h2>
        <p className="room-empty">No bio scan yet. A Gentech genscan on it adds one.</p>
      </section>
    )
  }
  const f = gs.fields || {}
  const show = v => (v === true ? 'Yes' : v === false ? 'No' : v)
  const top = SCAN_TOP.filter(k => f[k] != null)
  const rest = Object.keys(f).filter(k => !SCAN_TOP.includes(k))
  const seen = gs.overall_seen || []
  return (
    <section className="section">
      <h2 className="section-title">Bio Scan</h2>
      <dl className="facts">
        {top.map(k => <div key={k}><dt>{k}</dt><dd>{show(f[k])}</dd></div>)}
        {gs.damage?.length > 0 && <div><dt>Damage</dt><dd>{gs.damage.join(', ')}</dd></div>}
      </dl>
      {rest.length > 0 && (
        <>
          <h3 className="sub-title">Anomalies</h3>
          <dl className="facts">{rest.map(k => <div key={k}><dt>{k}</dt><dd>{show(f[k])}</dd></div>)}</dl>
        </>
      )}
      <p className="section-note">
        {gs.scans > 1 && `From ${gs.scans} scans. `}
        {seen.length > 1 && `Overall seen: ${seen.join(', ')}.`}
      </p>
    </section>
  )
}
// The name, description, notes and area of a monster, for staff
function MonsterEditor({ mob, send, onDone }) {
  const [form, setForm] = useState({ short: mob.short, description: mob.description || '', notes: mob.notes || '', area_name: mob.area || '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = key => e => setForm(f => ({ ...f, [key]: e.target.value }))
  async function save(e) {
    e.preventDefault()
    setBusy(true)
    try {
      await send('PATCH', `/api/monster/${mob.id}/`, form)
      onDone(await fetchJson(`/api/monster/${mob.id}/`))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <form className="section monster-editor" onSubmit={save}>
      <label>Name<input className="search" value={form.short} onChange={set('short')} required /></label>
      <label>Area<input className="search" value={form.area_name} onChange={set('area_name')} /></label>
      <label>Description<textarea className="search" value={form.description} onChange={set('description')} /></label>
      <label>Notes<textarea className="search" value={form.notes} onChange={set('notes')} /></label>
      {error && <p className="status-error">{error}</p>}
      <div className="staff-bar">
        <button type="submit" className="button" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button>
        <button type="button" className="button" onClick={() => onDone(null)}>Cancel</button>
      </div>
    </form>
  )
}

const num = n => (n == null ? '–' : Number(n).toLocaleString())

// How killing it has gone, from 3kdb's death report of each kill
function Fights({ f }) {
  if (!f || !f.count) {
    return (
      <section className="section">
        <h2 className="section-title">Fights</h2>
        <p className="room-empty">Not killed yet. Each kill's report is posted to its monster.</p>
      </section>
    )
  }
  const facts = [
    ['Killed', `${f.count}×`], ['Rounds', f.rounds_avg != null ? `${f.rounds_avg} (best ${f.rounds_best})` : null],
    ['Damage dealt', num(f.damage_dealt_avg)], ['Damage taken', num(f.damage_received_avg)],
    ['XP', f.xp_avg != null ? `${xpText(f.xp_avg)} (best ${xpText(f.xp_best)})` : null], ['GXP', f.gxp_avg != null ? num(f.gxp_avg) : null],
    ['Coins', f.coins_avg != null ? num(f.coins_avg) : null], ['Class', f.class ? num(f.class) : null],
    ['Attacks a fight', f.attacks_avg != null ? `${f.attacks_avg} melee, ${f.specials_avg ?? 0} special` : null],
    ['Dodges a fight', f.dodges_avg],
  ].filter(([, v]) => v != null && v !== '–')
  return (
    <section className="section">
      <h2 className="section-title">Fights</h2>
      <p className="section-note">Averages over every kill.</p>
      <dl className="facts">{facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <h3 className="sub-title">Last kills</h3>
      <div className="table-wrap">
        <table className="satchel">
          <thead><tr><th className="col-text">When</th><th className="col-text">By</th><th className="col-num">Rounds</th>
            <th className="col-num">Dealt</th><th className="col-num">Taken</th><th className="col-num">XP</th><th className="col-num">Coins</th></tr></thead>
          <tbody>
            {f.recent.map((r, i) => (
              <tr key={i}>
                <td className="col-text">{new Date(r.fought_at).toLocaleString()}</td>
                <td className="col-text">{r.killer || r.character || '–'}</td>
                <td className="col-num">{num(r.rounds)}</td>
                <td className="col-num">{num(r.damage_dealt)}</td>
                <td className="col-num">{num(r.damage_received)}</td>
                <td className="col-num" title={Number(r.xp) === 8192 ? XP_STEP_NOTE : undefined}>{r.xp == null ? '–' : xpText(r.xp)}</td>
                <td className="col-num">{num(r.coins)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

