import { useEffect, useState } from 'react'
import { fetchJson } from '../api'
import { Link } from '../router'

const RESISTS = ['edged', 'blunt', 'fire', 'ice', 'acid', 'electricity', 'mind', 'energy', 'poison', 'radiation']
const STATS = [['stats_str', 'Str'], ['stats_con', 'Con'], ['stats_int', 'Int'], ['stats_wis', 'Wis'], ['stats_dex', 'Dex'], ['stats_cha', 'Cha']]
const REGEN = [['hp_regen', 'HP regen'], ['sp_regen', 'SP regen'], ['hp_drain', 'HP drain'], ['sp_drain', 'SP drain'], ['block', 'Block %']]
const FLAGS = [
  ['legendary', 'Legendary'], ['unbreakable', 'Unbreakable'], ['cursed', 'Cursed'], ['smd', 'Special melee defense'],
  ['bind_on_pickup', 'Binds on pickup'], ['bind_on_equip', 'Binds on equip'], ['ftouchable', 'F-touchable'],
  ['transmutable', 'Transmutable'], ['duplicable', 'Duplicable'],
]
const TYPES = { w: 'Weapon', a: 'Armour', i: 'Item', o: 'Object' }

function present(v) {
  return v !== null && v !== undefined && v !== '' && v !== 0
}

// One item: what it is, its numbers, its flags and description, and where it was found
export default function ItemPage({ id }) {
  const [item, setItem] = useState(undefined)
  const [error, setError] = useState(null)

  useEffect(() => {
    setItem(undefined)
    fetchJson(`/api/item/${encodeURIComponent(id)}/`).then(setItem).catch(err => setError(err.message))
  }, [id])

  const back = <button type="button" className="back-link link-button" onClick={() => window.history.back()}>← back</button>
  if (error) return <div className="page">{back}<div className="status-error">Error: {error}</div></div>
  if (item === undefined) return <div className="page">{back}<div className="status-loading">Loading…</div></div>
  if (item === null) {
    return (
      <div className="page">{back}
        <div className="room"><h1 className="room-title">Nothing here</h1><p className="room-desc">3kpi has no item with that number.</p></div>
      </div>
    )
  }

  const kind = [item.classification && item.classification !== 'Normal' && item.classification, item.slot, TYPES[item.type]]
    .filter(Boolean).filter((v, i, a) => a.indexOf(v) === i)
  const resists = RESISTS.filter(r => present(item[r]))
  const stats = STATS.filter(([k]) => present(item[k]))
  const regen = REGEN.filter(([k]) => present(item[k]))
  const flags = FLAGS.filter(([k]) => item[k])
  const found = [
    item.monster && ['Carried by', item.monster],
    item.room && ['Room', `${item.room}${item.roomID ? ` (#${item.roomID})` : ''}`],
    item.area && ['Area', item.area],
  ].filter(Boolean)

  return (
    <div className="page">
      {back}
      <div>
        <h1 className="page-title item-title">{item.short}</h1>
        {kind.length > 0 && <p className="section-note">{kind.join(' · ')}{item.weight ? ` · ${item.weight}` : ''}</p>}
      </div>

      <div className="item-layout">
        <section className="section">
          <h2 className="section-title">Numbers</h2>
          {resists.length > 0 && (
            <>
              <h3 className="sub-title">Resistances</h3>
              <div className="resist-grid">
                {resists.map(r => (
                  <div key={r} className="resist-cell"><span>{r}</span><strong>{item[r]}</strong></div>
                ))}
              </div>
            </>
          )}
          {stats.length > 0 && (
            <>
              <h3 className="sub-title">Stat bonuses</h3>
              <div className="resist-grid">
                {stats.map(([k, label]) => (
                  <div key={k} className="resist-cell"><span>{label}</span><strong className={item[k] > 0 ? 'bonus-up' : 'bonus-down'}>{item[k] > 0 ? '+' : ''}{item[k]}</strong></div>
                ))}
              </div>
            </>
          )}
          {regen.length > 0 && (
            <dl className="facts">{regen.map(([k, label]) => <div key={k}><dt>{label}</dt><dd>{item[k]}</dd></div>)}</dl>
          )}
          {!resists.length && !stats.length && !regen.length && <p className="room-empty">No numbers recorded for this item.</p>}
          {!item.standard_resist_range && item.type === 'a' && <p className="section-note">Non-standard resistance range.</p>}
        </section>

        <section className="section">
          <h2 className="section-title">About</h2>
          {flags.length > 0 && <p className="flag-row">{flags.map(([k, label]) => <span key={k} className="tag">{label}</span>)}</p>}
          {item.specials && <p className="item-specials">{item.specials}</p>}
          {item.description ? <p className="item-desc">{item.description}</p> : <p className="room-empty">No description yet.</p>}
          {found.length > 0 && (
            <>
              <h3 className="sub-title">Found</h3>
              <dl className="facts">{found.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            </>
          )}
          {item.versions?.length > 0 && (
            <>
              <h3 className="sub-title">Other versions</h3>
              <p className="section-note">Same name, different stats:</p>
              <ul className="plain-list">
                {item.versions.map(v => <li key={v.id}><Link to={`/item/${v.id}`}>{v.short}</Link>{v.slot ? ` · ${v.slot}` : ''}</li>)}
              </ul>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
