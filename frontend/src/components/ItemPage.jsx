import { useEffect, useState } from 'react'
import { fetchJson } from '../api'
import { Link, navigate } from '../router'
import { useAuth } from '../auth'
import ItemEditor from './ItemEditor'
import PreviewLink from './Preview'

const RESISTS = ['edged', 'blunt', 'fire', 'ice', 'acid', 'electricity', 'mind', 'energy', 'poison', 'radiation']
const STATS = [['stats_str', 'Str'], ['stats_con', 'Con'], ['stats_int', 'Int'], ['stats_wis', 'Wis'], ['stats_dex', 'Dex'], ['stats_cha', 'Cha']]
const REGEN = [['hit_bonus', 'Hit bonus'], ['wc_total', 'WC total'], ['ac_total', 'AC total'], ['smd', 'SMD (melee dodge)'], ['block', 'Block %'], ['hp_regen', 'HP regen'], ['sp_regen', 'SP regen'], ['hp_drain', 'HP drain'], ['sp_drain', 'SP drain']]
const FLAGS = [
  ['legendary', 'Legendary'], ['unbreakable', 'Unbreakable'], ['cursed', 'Cursed'],
  ['bind_on_pickup', 'Binds on pickup'], ['bind_on_equip', 'Binds on equip'], ['ftouchable', 'F-touchable'],
  ['transmutable', 'Transmutable'], ['duplicable', 'Duplicable'], ['enchanted', 'Enchanted'], ['special_attacks', 'Special attacks'],
  ['reactive', 'Reactive'], ['sustained', 'Sustained'], ['on_wear', 'On wear'], ['on_wield', 'On wield'],
  ['cannot_duplicate', "Can't be duplicated"], ['crafted', 'Player-crafted'],
]
const DETAILS = [['value_tier', 'Value'], ['durability_tier', 'Durability'], ['weapon_tier', 'Weapon rating'],
  ['protection_tier', 'Armour protection'], ['compared_tier', 'Compared to its type'], ['smd_tier', 'SMD'],
  ['composition', 'Composition'], ['gemchant', 'Gemchant'], ['mod', 'Mod'], ['skill_adj', 'Skill adjustments'], ['stat_adj', 'Stat adjustments']]
const TYPES = { w: 'Weapon', a: 'Armour', i: 'Item', o: 'Object' }

function present(v) {
  return v !== null && v !== undefined && v !== '' && v !== 0
}

// One item: what it is, its numbers, its flags and description, and where it was found
export default function ItemPage({ id }) {
  const [item, setItem] = useState(undefined)
  const [error, setError] = useState(null)
  const [editing, setEditing] = useState(false)
  const [deleteError, setDeleteError] = useState(null)
  const { me, send } = useAuth()

  function load() {
    fetchJson(`/api/item/${encodeURIComponent(id)}/`).then(setItem).catch(err => setError(err.message))
  }

  useEffect(() => {
    setItem(undefined)
    setEditing(false)
    load()
  }, [id])

  async function remove() {
    if (!window.confirm(`Delete item #${item.id}, ${item.short}? This can't be undone.`)) return
    try {
      await send('DELETE', `/api/item/${item.id}/`)
      navigate('/items')
    } catch (err) {
      setDeleteError(err.message)
    }
  }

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

  const kind = [item.classification && item.classification !== 'Normal' && item.classification, item.slot, item.kind, TYPES[item.type]]
    .filter(Boolean).filter((v, i, a) => a.findIndex(x => x.toLowerCase() === v.toLowerCase()) === i)
  const resists = RESISTS.filter(r => present(item[r]))
  const stats = STATS.filter(([k]) => present(item[k]))
  const regen = REGEN.filter(([k]) => present(item[k]))
  const flags = FLAGS.filter(([k]) => item[k])
  const weapon = item.type === 'w'
  const use = [
    item.weapon_skill && ['Weapon skill', item.weapon_skill],
    item.level_required && ['Level', item.level_required],
    item.exceptionally_balanced && ['Balance', 'Exceptionally balanced'],
    item.condition && ['Condition', item.condition],
    item.value && ['Value', item.value],
  ].filter(Boolean)
  const details = DETAILS.filter(([k]) => present(item[k])).map(([k, label]) => [label,
    k === 'value_tier' && item.value_coins ? `${Number(item.value_coins).toLocaleString()} coins (${item[k]})`
      : k === 'durability_tier' && item.durability_pct ? `${item[k]} (${item.durability_pct > 0 ? '+' : ''}${item.durability_pct}%)` : item[k]])
  const lore = item.lore || {}
  const hasLore = lore.type || lore.value || lore.quality?.length || lore.breakdown?.length || lore.enhancements?.length || lore.legend
  const found = [
    item.monster && ['Carried by', item.monster],
    item.room && ['Room', `${item.room}${item.roomID ? ` (#${item.roomID})` : ''}`],
    item.area && ['Area', item.area],
  ].filter(Boolean)

  return (
    <div className="page">
      {back}
      {me.is_staff && !editing && (
        <div className="staff-bar">
          <button type="button" className="button" onClick={() => setEditing(true)}>Edit</button>
          <button type="button" className="button button-danger" onClick={remove}>Delete</button>
          <span className="section-note">Item #{item.id}</span>
          {deleteError && <span className="status-error form-error">{deleteError}</span>}
        </div>
      )}
      {editing && <ItemEditor item={item} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); load() }} />}
      <div>
        <h1 className="page-title item-title">{item.short}</h1>
        {kind.length > 0 && <p className="section-note">{kind.join(' · ')}{item.weight ? ` · ${item.weight}` : ''}</p>}
      </div>

      <div className="item-layout">
        <section className="section">
          <h2 className="section-title">Numbers</h2>
          {resists.length > 0 && (
            <>
              <h3 className="sub-title">{weapon ? 'Weapon class' : 'Resistances'}</h3>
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
            <dl className="facts">{regen.map(([k, label]) => <div key={k}><dt>{label}</dt><dd>{k === 'smd' ? `+${Number(item[k])}%` : k === 'ac_total' && item.ac_slot_max ? `${item[k]} / ${item.ac_slot_max}` : item[k]}</dd></div>)}</dl>
          )}
          {use.length > 0 && (
            <dl className="facts">{use.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
          )}
          {!resists.length && !stats.length && !regen.length && !use.length && <p className="room-empty">No numbers recorded for this item.</p>}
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
          {details.length > 0 && (
            <>
              <h3 className="sub-title">Lore</h3>
              <dl className="lore-list">{details.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            </>
          )}
          {item.seen?.length > 0 && (
            <>
              <h3 className="sub-title">Seen in</h3>
              <ul className="plain-list">
                {item.seen.map((s, i) => (
                  <li key={i}>
                    <PreviewLink kind="room" id={s.roomID} to={`/map?room=${s.roomID}`}>{s.room || `Room ${s.roomID}`}</PreviewLink>
                    {s.area ? ` · ${s.area}` : ''}{s.monster ? ` · carried by ${s.monster}` : ' · on the floor'}
                    {s.times_seen > 1 ? ` · ${s.times_seen}×` : ''}
                  </li>
                ))}
              </ul>
            </>
          )}
          {item.versions?.length > 0 && (
            <>
              <h3 className="sub-title">Other versions</h3>
              <p className="section-note">Same name, different stats:</p>
              <ul className="plain-list">
                {item.versions.map(v => <li key={v.id}><PreviewLink kind="item" id={v.id} to={`/item/${v.id}`}>{v.short}</PreviewLink>{v.slot ? ` · ${v.slot}` : ''}</li>)}
              </ul>
            </>
          )}
        </section>

        {hasLore && (
          <section className="section">
            <h2 className="section-title">Bard Lore</h2>
            {lore.quality?.length > 0 && lore.quality.map((q, i) => <p key={i} className="section-note">{q}</p>)}
            {lore.breakdown?.length > 0 && (
              <dl className="facts">{lore.breakdown.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            )}
            {lore.enhancements?.length > 0 && (
              <dl className="lore-list">{lore.enhancements.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            )}
            {lore.legend && <blockquote className="lore-legend">{lore.legend}</blockquote>}
          </section>
        )}
      </div>
    </div>
  )
}
