import { useState } from 'react'
import { useAuth } from '../auth'

// The values the server accepts for these (data/models.py)
const SLOTS = ['Object', 'Weapon', 'Wand', 'Head', 'Around neck', 'Heavy Body', 'Upper body', 'On legs', 'Light body', 'Hands',
  'Feet', 'On fingers', 'Shield', 'Other', 'Magical', 'Unknown', 'Cloak', 'Ring', 'Armour', 'Amulet', 'Helmet', 'Gloves', 'Boots', 'Headband']
const CLASSES = ['Normal', 'Legendary', 'World Drop', 'Guild Artifact']
const WEIGHTS = ['It looks very light.', 'It looks light.', "It doesn't look too heavy.", 'It looks heavy.', 'It looks very heavy.',
  'It would take considerable effort to lift this.', "You'll most likely herniate a disc lifting this."]
const TYPES = [['w', 'Weapon'], ['a', 'Armour'], ['i', 'Item'], ['o', 'Object']]

const TEXT = [['short', 'Name'], ['kind', 'Lore type'], ['value', 'Value'], ['weapon_skill', 'Weapon skill'], ['condition', 'Condition']]
const NUMBERS = [
  ['level_required', 'Level'], ['block', 'Block %'], ['smd', 'SMD %'],
  ['edged', 'Edged'], ['blunt', 'Blunt'], ['fire', 'Fire'], ['ice', 'Ice'], ['acid', 'Acid'],
  ['electricity', 'Electricity'], ['mind', 'Mind'], ['energy', 'Energy'], ['poison', 'Poison'], ['radiation', 'Radiation'],
  ['stats_str', 'Str'], ['stats_con', 'Con'], ['stats_int', 'Int'], ['stats_wis', 'Wis'], ['stats_dex', 'Dex'], ['stats_cha', 'Cha'],
  ['hp_regen', 'HP regen'], ['sp_regen', 'SP regen'], ['hp_drain', 'HP drain'], ['sp_drain', 'SP drain'],
]
const FLAGS = [
  ['legendary', 'Legendary'], ['unbreakable', 'Unbreakable'], ['cursed', 'Cursed'],
  ['bind_on_pickup', 'Binds on pickup'], ['bind_on_equip', 'Binds on equip'], ['exceptionally_balanced', 'Exceptionally balanced'],
  ['standard_resist_range', 'Standard resist range'], ['ftouchable', 'F-touchable'], ['transmutable', 'Transmutable'], ['duplicable', 'Duplicable'],
]

function asText(v) {
  return v === null || v === undefined ? '' : String(v)
}

// Edit an item in place. Only the fields you change are sent. A blank number is cleared
export default function ItemEditor({ item, onSaved, onCancel }) {
  const { send } = useAuth()
  const [form, setForm] = useState(() => {
    const f = {}
    for (const [k] of [...TEXT, ...NUMBERS]) f[k] = asText(item[k])
    for (const k of ['description', 'specials', 'slot', 'classification', 'weight', 'type']) f[k] = asText(item[k])
    for (const [k] of FLAGS) f[k] = !!item[k]
    return f
  })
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

      {error && <p className="status-error form-error">{error}</p>}
      <div className="form-buttons">
        <button type="submit" className="button" disabled={busy}>{busy ? 'Saving…' : 'Save'}</button>
        <button type="button" className="button button-quiet" onClick={onCancel} disabled={busy}>Cancel</button>
      </div>
    </form>
  )
}
