import { useMemo, useState } from 'react'
import ItemLink from './ItemLink'

const STATS = [
  ['strength', 'Strength'], ['dexterity', 'Dexterity'], ['wisdom', 'Wisdom'],
  ['intelligence', 'Intelligence'], ['constitution', 'Constitution'], ['charisma', 'Charisma'],
  ['max_hp', 'Max HP'], ['max_sp', 'Max SP'],
]

function when(iso) {
  if (!iso) return null
  const mins = Math.round((Date.now() - new Date(iso)) / 60000)
  if (mins < 1) return 'just now'
  if (mins < 60) return `${mins} min ago`
  const hours = Math.round(mins / 60)
  if (hours < 48) return `${hours} h ago`
  return `${Math.round(hours / 24)} days ago`
}

function Updated({ at }) {
  const text = when(at)
  return text ? <span className="section-note updated">posted {text}</span> : null
}

// The line under the name: level, title, guild
export function ProfileHeader({ profile }) {
  if (!profile) return null
  const bits = []
  if (profile.level) bits.push(`Level ${profile.level}`)
  if (profile.guild) bits.push(profile.guild_level ? `${profile.guild} (${profile.guild_level})` : profile.guild)
  return (
    <div className="profile-header">
      {profile.level_title && <p className="profile-title">{profile.level_title}</p>}
      {bits.length > 0 && <p className="section-note">{bits.join(' · ')}</p>}
    </div>
  )
}

// Score's stat columns (Str: 321 (275)) are left out here, the Stats table has them
const SCORE_STAT_LABELS = new Set(['Str', 'Dex', 'Wis', 'Int', 'Con', 'Cha'])

export function ScoreAndStats({ profile }) {
  const fromLines = (profile.score_details || []).filter(([label]) => !SCORE_STAT_LABELS.has(label))
  const facts = (fromLines.length ? fromLines : [
    ['Status', profile.status], ['Age', profile.age], ['Explore', profile.explore],
    ['Kills', profile.kills?.toLocaleString()], ['Deaths', profile.deaths?.toLocaleString()],
    ['Circle', profile.circle],
  ]).concat([['Coins', profile.coins?.toLocaleString()], ['Load', profile.encumbrance]])
    .filter(([, v]) => v !== null && v !== undefined && v !== '')
  const hasStats = STATS.some(([k]) => profile[k] !== null)

  return (
    <div className="profile-grid">
      <div>
        <h3 className="sub-title">Score <Updated at={profile.score_updated} /></h3>
        {profile.title && <p className="score-title">{profile.title}</p>}
        {facts.length
          ? <dl className="facts">{facts.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
          : <p className="room-empty">No score posted yet.</p>}
      </div>
      <div>
        <h3 className="sub-title">Stats <Updated at={profile.stats_updated} /></h3>
        {hasStats ? (
          <table className="stats">
            <thead><tr><th className="col-text">Stat</th><th className="col-num">Value</th><th className="col-num">Real</th><th className="col-num">Bonus</th></tr></thead>
            <tbody>
              {STATS.map(([key, label]) => {
                const value = profile[key]
                const real = profile[`${key}_real`]
                if (value === null) return null
                const bonus = real !== null ? value - real : null
                return (
                  <tr key={key}>
                    <td className="col-text">{label}</td>
                    <td className="col-num stat-value">{value.toLocaleString()}</td>
                    <td className="col-num">{real?.toLocaleString() ?? '—'}</td>
                    <td className={`col-num ${bonus > 0 ? 'bonus-up' : bonus < 0 ? 'bonus-down' : ''}`}>
                      {bonus === null ? '—' : `${bonus > 0 ? '+' : ''}${bonus.toLocaleString()}`}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        ) : <p className="room-empty">No stats posted yet.</p>}
      </div>
      {[['craft', 'Crafting'], ['profs', 'Professions']].map(([name, label]) => {
        const screen = profile.guild_score?.screens?.find(s => s.name === name)
        return screen ? (
          <div key={name}>
            <h3 className="sub-title">{label} <Updated at={profile.guild_score_updated} /></h3>
            <pre className="item-desc guild-score-lines">{screen.lines.join('\n')}</pre>
          </div>
        ) : null
      })}
    </div>
  )
}

export function Equipment({ profile }) {
  const rows = profile.equipment
  return (
    <>
      <h3 className="sub-title">Worn and wielded <Updated at={profile.equipment_updated} /></h3>
      {rows.length ? (
        <dl className="equipment">
          {rows.map((e, i) => (
            <div key={i} className={i > 0 && rows[i - 1].slot === e.slot ? 'same-slot' : ''}>
              <dt>{i > 0 && rows[i - 1].slot === e.slot ? '' : e.slot}</dt>
              <dd><ItemLink name={e.item} itemId={e.item_id} items={e.items} /></dd>
            </div>
          ))}
        </dl>
      ) : <p className="room-empty">No equipment posted yet.</p>}
      {profile.resistances && <p className="section-note resist">Resistances: {profile.resistances}</p>}
    </>
  )
}

export function Inventory({ profile }) {
  const [search, setSearch] = useState('')
  const rows = profile.inventory
  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    return rows.filter(r => words.every(w => r.name.toLowerCase().includes(w) || r.state.toLowerCase().includes(w)))
  }, [rows, search])
  const count = rows.reduce((n, r) => n + r.quantity, 0)

  return (
    <>
      <h3 className="sub-title">Carried <Updated at={profile.inventory_updated} /></h3>
      {rows.length ? (
        <>
          <div className="table-tools">
            <input className="search" type="search" placeholder="Search inventory" value={search}
              onChange={e => setSearch(e.target.value)} aria-label="Search inventory" />
            <span className="section-note">{shown.length} of {rows.length} lines, {count} items. ★ is kept.</span>
          </div>
          <div className="table-wrap">
            <table className="inventory">
              <thead><tr><th className="col-num">#</th><th className="col-text">Item</th><th className="col-text">Use</th></tr></thead>
              <tbody>
                {shown.map((r, i) => (
                  <tr key={i}>
                    <td className="col-num">{r.quantity}</td>
                    <td className="col-text">{r.kept && <span className="kept" title="Kept">★ </span>}<ItemLink name={r.name} itemId={r.item_id} items={r.items} /></td>
                    <td className="col-text item-state">{r.state}</td>
                  </tr>
                ))}
                {shown.length === 0 && <tr><td colSpan={3} className="room-empty">Nothing matches.</td></tr>}
              </tbody>
            </table>
          </div>
        </>
      ) : <p className="room-empty">No inventory posted yet.</p>}
    </>
  )
}

// Guild score (gs). Each guild lays it out differently, so it's shown as the
// title and the label/value pairs 3kpi read from it, in the game's order
export function GuildScore({ profile }) {
  const gs = profile.guild_score || {}
  const fields = gs.fields || []
  return (
    <>
      <h3 className="sub-title">Guild score <Updated at={profile.guild_score_updated} /></h3>
      {/* Each guild lays its guild score out its own way, so it's shown as the game shows it */}
      {gs.lines?.length
        ? <pre className="item-desc guild-score-lines">{gs.lines.join('\n')}</pre>
        : (
          <>
            {gs.title && <p className="score-title">{gs.title}</p>}
            {fields.length
              ? <dl className="facts facts-wide">{fields.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
              : <p className="room-empty">No guild score posted yet.</p>}
          </>
        )}
    </>
  )
}
// mskills (Mud skills), as the game lays it out (each level indented under the one above), with the points left
export function Mskills({ profile }) {
  const m = profile.mskills || {}
  return (
    <>
      <h3 className="sub-title">
        Mud skills <Updated at={profile.mskills_updated} />
        {m.points_total != null && <span className="section-note">{m.points_left} of {m.points_total} points left</span>}
      </h3>
      {m.lines?.length
        ? <pre className="item-desc guild-score-lines">{m.lines.join('\n')}</pre>
        : <p className="room-empty">No mskills posted yet.</p>}
    </>
  )
}
// What a guild screen is called in the list: gs is the Guild score, gs2 Guild score 2, anything else its command
const OTHER_SCREENS = { egs: 'Eternal score', etrain: 'Eternal train', ehp: 'Eternal HP' }

export function guildScreenLabel(name) {
  if (OTHER_SCREENS[name]) return OTHER_SCREENS[name]
  if (name === 'gs') return 'Guild score'
  const n = /^gs(\d+)$/.exec(name)
  return n ? `Guild score ${n[1]}` : name
}

// One guild screen, as the game draws it
export function GuildScreen({ profile, screen }) {
  return (
    <>
      <h3 className="sub-title">{guildScreenLabel(screen.name)} <span className="section-note">({screen.name})</span> <Updated at={profile.guild_score_updated} /></h3>
      <pre className="item-desc guild-score-lines">{screen.lines.join('\n')}</pre>
    </>
  )
}
// Eternal's screens as one: the hp line on top, then its score, then its training
export function EternalScreens({ profile }) {
  const screens = profile.guild_score?.screens || []
  const get = name => screens.find(s => s.name === name)
  const hp = get('ehp'), score = get('egs'), train = get('etrain')
  return (
    <>
      <h3 className="sub-title">Eternal <Updated at={profile.guild_score_updated} /></h3>
      {hp && <pre className="item-desc guild-score-lines eternal-hp">{hp.lines.join('\n')}</pre>}
      {score && <pre className="item-desc guild-score-lines">{score.lines.join('\n')}</pre>}
      {train && <pre className="item-desc guild-score-lines">{train.lines.join('\n')}</pre>}
    </>
  )
}

