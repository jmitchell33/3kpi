import { useState } from 'react'
import { useAuth } from '../auth'

// The values the server accepts for these (data/models.py)
const SLOTS = ['Object', 'Weapon', 'Wand', 'Head', 'Around neck', 'Heavy Body', 'Upper body', 'On legs', 'Light body', 'Hands',
  'Feet', 'On fingers', 'Shield', 'Other', 'Magical', 'Unknown', 'Cloak', 'Ring', 'Armour', 'Amulet', 'Helmet', 'Gloves', 'Boots', 'Headband']
const CLASSES = ['Normal', 'Legendary', 'World Drop', 'Guild Artifact']
const WEIGHTS = ['It looks very light.', 'It looks light.', "It doesn't look too heavy.", 'It looks heavy.', 'It looks very heavy.',
  'It would take considerable effort to lift this.', "You'll most likely herniate a disc lifting this."]
const TYPES = [['w', 'Weapon'], ['a', 'Armour'], ['i', 'Item'], ['o', 'Object']]

const TEXT = [['short', 'Name'], ['kind', 'Lore type'], ['value', 'Value (as lore shows it)'], ['weapon_skill', 'Weapon skill'], ['condition', 'Condition']]

// Lore's tiers, worst to best, from "info lore categories". The boxes suggest these but take anything
export const TIERS = {
  value_tier: ['negative value', 'worthless', 'cheap', 'common', 'notable', 'expensive', 'very expensive!'],
  durability_tier: ['extremely fragile', 'very fragile', 'fragile', 'slightly fragile', 'slightly durable', 'notably durable',
    'very durable', 'exceptionally durable', 'unbreakable'],
  weapon_tier: ['hardly a weapon', 'trivial', 'minor', 'modest', 'respectable', 'strong', 'exceptional', 'masterwork'],
  protection_tier: ['negligible', 'hardly an armor', 'trivial', 'minor', 'modest', 'respectable', 'strong', 'exceptional', 'masterwork'],
  compared_tier: ['negligible', 'weak', 'below average', 'average', 'above average', 'excellent', 'remarkable', 'outstanding'],
  smd_tier: ['very cumbersome', 'cumbersome', 'slightly cumbersome', 'slight', 'moderate', 'notable', 'excellent', 'maximum', 'off-the-charts'],
}
const TIER_FIELDS = [['value_tier', 'Value tier'], ['durability_tier', 'Durability'], ['weapon_tier', 'Weapon rating'],
  ['protection_tier', 'Armour protection'], ['compared_tier', 'Compared to its type'], ['smd_tier', 'SMD tier']]
const LORE_TEXT = [['composition', 'Composition'], ['gemchant', 'Gemchant'], ['mod', 'Mod'], ['skill_adj', 'Skill adjustments'],
  ['stat_adj', 'Stat adjustments']]
const NUMBERS = [
  ['level_required', 'Level'], ['block', 'Block %'], ['smd', 'SMD %'], ['hit_bonus', 'Hit bonus'], ['wc_total', 'WC total'],
  ['ac_total', 'AC total'], ['ac_slot_max', 'AC slot max'], ['value_coins', 'Value (coins)'], ['durability_pct', 'Durability %'],
  ['edged', 'Edged'], ['blunt', 'Blunt'], ['fire', 'Fire'], ['ice', 'Ice'], ['acid', 'Acid'],
  ['electricity', 'Electricity'], ['mind', 'Mind'], ['energy', 'Energy'], ['poison', 'Poison'], ['radiation', 'Radiation'],
  ['stats_str', 'Str'], ['stats_con', 'Con'], ['stats_int', 'Int'], ['stats_wis', 'Wis'], ['stats_dex', 'Dex'], ['stats_cha', 'Cha'],
  ['hp_regen', 'HP regen'], ['sp_regen', 'SP regen'], ['hp_drain', 'HP drain'], ['sp_drain', 'SP drain'],
]
const FLAGS = [
  ['legendary', 'Legendary'], ['unbreakable', 'Unbreakable'], ['cursed', 'Cursed'],
  ['bind_on_pickup', 'Binds on pickup'], ['bind_on_equip', 'Binds on equip'], ['exceptionally_balanced', 'Exceptionally balanced'],
  ['standard_resist_range', 'Standard resist range'], ['ftouchable', 'F-touchable'], ['transmutable', 'Transmutable'], ['duplicable', 'Duplicable'],
  ['enchanted', 'Enchanted'], ['special_attacks', 'Special attacks'], ['reactive', 'Reactive'], ['sustained', 'Sustained'],
  ['on_wear', 'On wear'], ['on_wield', 'On wield'], ['cannot_duplicate', "Can't be duplicated"], ['crafted', 'Player-crafted'],
]

function asText(v) {
  return v === null || v === undefined ? '' : String(v)
}

function pairsToText(pairs) {
  return (pairs || []).map(([k, v]) => `${k}: ${v}`).join('\n')
}

function textToPairs(text) {
  return text.split('\n').map(l => l.trim()).filter(Boolean).map(l => {
    const at = l.indexOf(':')
    return at > 0 ? [l.slice(0, at).trim(), l.slice(at + 1).trim()] : [l, '']
  })
}

function loreToText(lore) {
  return {
    quality: (lore.quality || []).join('\n'),
    breakdown: pairsToText(lore.breakdown),
    enhancements: pairsToText(lore.enhancements),
    legend: lore.legend || '',
  }
}

function textToLore(t) {
  return {
    quality: t.quality.split('\n').map(l => l.trim()).filter(Boolean),
    breakdown: textToPairs(t.breakdown),
    enhancements: textToPairs(t.enhancements),
    legend: t.legend.trim(),
  }
}

// Edit an item in place. Only the fields you change are sent. A blank number is cleared
export default function ItemEditor({ item, onSaved, onCancel }) {
  const { send } = useAuth()
  const [form, setForm] = useState(() => {
    const f = {}
    for (const [k] of [...TEXT, ...NUMBERS, ...TIER_FIELDS, ...LORE_TEXT]) f[k] = asText(item[k])
    for (const k of ['description', 'specials', 'slot', 'classification', 'weight', 'type']) f[k] = asText(item[k])
    for (const [k] of FLAGS) f[k] = !!item[k]
    return f
  })
  // Where it was found, by name. The server looks them up and refuses one it can't find
  const startFound = { area_name: asText(item.area), room_vnum: asText(item.roomID), monster_name: asText(item.monster) }
  const [found, setFound] = useState(startFound)
  // Lore as text: notes one per line, the breakdown and enhancements as "Label: value" per line
  const startLore = loreToText(item.lore || {})
  const [lore, setLore] = useState(startLore)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  const set = (k, v) => setForm(f => ({ ...f, [k]: v }))

  async function save(e) {
    e.preventDefault()
    const changes = {}
    for (const [k, v] of Object.entries(form)) {
      const was = typeof v === 'boolean' ? !!item[k] : asText(item[k])
      if (v === was) continue
      const isNumber = NUMBERS.some(([n]) => n === k)
      changes[k] = isNumber ? (v.trim() === '' ? null : Number(v)) : v
    }
    for (const [k, v] of Object.entries(found)) {
      if (v.trim() !== startFound[k]) changes[k] = v.trim()
    }
    if (Object.keys(lore).some(k => lore[k] !== startLore[k])) {
      changes.lore = { ...(item.lore || {}), ...textToLore(lore) }
    }
    if (!Object.keys(changes).length) { onCancel(); return }
    if (Object.entries(changes).some(([k, v]) => typeof v === 'number' && Number.isNaN(v))) {
      setError('Numbers only in the number boxes.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await send('PATCH', `/api/item/${item.id}/`, changes)
      onSaved()
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  const select = (k, options, label) => (
    <label className="field">
      <span>{label}</span>
      <select value={form[k]} onChange={e => set(k, e.target.value)}>
        <option value="">—</option>
        {options.map(o => Array.isArray(o)
          ? <option key={o[0]} value={o[0]}>{o[1]}</option>
          : <option key={o} value={o}>{o}</option>)}
      </select>
    </label>
  )

  return (
    <form className="section item-editor" onSubmit={save}>
      <h2 className="section-title">Edit item #{item.id}</h2>
      <div className="field-grid">
        {TEXT.map(([k, label]) => (
          <label key={k} className={`field ${k === 'short' ? 'field-wide' : ''}`}>
            <span>{label}</span>
            <input value={form[k]} onChange={e => set(k, e.target.value)} />
          </label>
        ))}
        {select('slot', SLOTS, 'Slot')}
        {select('type', TYPES, 'Type')}
        {select('classification', CLASSES, 'Class')}
        {select('weight', WEIGHTS, 'Weight')}
      </div>

      <label className="field field-wide">
        <span>Description</span>
        <textarea rows={4} value={form.description} onChange={e => set('description', e.target.value)} />
      </label>
      <label className="field field-wide">
        <span>Specials (one per line)</span>
        <textarea rows={3} value={form.specials} onChange={e => set('specials', e.target.value)} />
      </label>

      <h3 className="sub-title">Numbers</h3>
      <div className="field-grid field-grid-small">
        {NUMBERS.map(([k, label]) => (
          <label key={k} className="field">
            <span>{label}</span>
            <input inputMode={k === 'smd' ? 'decimal' : 'numeric'} value={form[k]} onChange={e => set(k, e.target.value)} />
          </label>
        ))}
      </div>

      <h3 className="sub-title">Flags</h3>
      <div className="flag-grid">
        {FLAGS.map(([k, label]) => (
          <label key={k} className="check">
            <input type="checkbox" checked={form[k]} onChange={e => set(k, e.target.checked)} /> {label}
          </label>
        ))}
      </div>

      <h3 className="sub-title">Lore details</h3>
      <div className="field-grid">
        {TIER_FIELDS.map(([k, label]) => (
          <label key={k} className="field">
            <span>{label}</span>
            <input list={`tiers-${k}`} value={form[k]} onChange={e => set(k, e.target.value)} />
            <datalist id={`tiers-${k}`}>{TIERS[k].map(t => <option key={t} value={t} />)}</datalist>
          </label>
        ))}
        {LORE_TEXT.map(([k, label]) => (
          <label key={k} className="field">
            <span>{label}</span>
            <input value={form[k]} onChange={e => set(k, e.target.value)} />
          </label>
        ))}
      </div>

      <h3 className="sub-title">Found</h3>
      <p className="section-note">By name. Blank clears it. Several monsters can share a name: type #12 for monster 12.</p>
      <div className="field-grid">
        <label className="field">
          <span>Area</span>
          <input value={found.area_name} onChange={e => setFound(f => ({ ...f, area_name: e.target.value }))} />
        </label>
        <label className="field">
          <span>Room number</span>
          <input inputMode="numeric" value={found.room_vnum} onChange={e => setFound(f => ({ ...f, room_vnum: e.target.value }))} />
        </label>
        <label className="field">
          <span>Carried by (monster)</span>
          <input value={found.monster_name} onChange={e => setFound(f => ({ ...f, monster_name: e.target.value }))} />
        </label>
      </div>

      <h3 className="sub-title">Lore text</h3>
      <p className="section-note">What lore said, as it said it. The fields above are read from it when it's posted. Breakdown and enhancements: one "Label: value" per line.</p>
      <div className="field-grid">
        <label className="field">
          <span>Quality notes (one per line)</span>
          <textarea rows={3} value={lore.quality} onChange={e => setLore(l => ({ ...l, quality: e.target.value }))} />
        </label>
        <label className="field">
          <span>Breakdown</span>
          <textarea rows={3} value={lore.breakdown} onChange={e => setLore(l => ({ ...l, breakdown: e.target.value }))} />
        </label>
      </div>
      <label className="field field-wide">
        <span>Enhancements</span>
        <textarea rows={5} value={lore.enhancements} onChange={e => setLore(l => ({ ...l, enhancements: e.target.value }))} />
      </label>
      <label className="field field-wide">
        <span>Legend</span>
        <textarea rows={4} value={lore.legend} onChange={e => setLore(l => ({ ...l, legend: e.target.value }))} />
      </label>

      {error && <p className="status-error form-error">{error}</p>}
      <div className="form-buttons">
        <button type="submit" className="button" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button>
        <button type="button" className="button button-quiet" onClick={onCancel} disabled={busy}>Cancel</button>
      </div>
    </form>
  )
}
