import { useEffect, useMemo, useState } from 'react'
import { Link } from '../router'
import { capitalize, fetchAllPages, fetchJson } from '../api'

const QUALITIES = ['legendary', 'superior', 'good', 'average', 'poor']
const KIND_LABELS = { gem: 'Gems', blacksmith: 'Blacksmith' }
const kindLabel = k => KIND_LABELS[k] || capitalize(k)

// The crafting bench: pick something to craft and a quality, and see which characters'
// satchels hold each piece it needs, and who could make it alone.
export default function BenchPage() {
  const [recipes, setRecipes] = useState(null)
  const [error, setError] = useState(null)
  const [kind, setKind] = useState('')
  const [search, setSearch] = useState('')
  const [level, setLevel] = useState('')
  const [picked, setPicked] = useState(null)
  const [quality, setQuality] = useState('legendary')
  const [orBetter, setOrBetter] = useState(false)
  const [bench, setBench] = useState(null)

  useEffect(() => {
    fetchAllPages('/api/recipes/?page_size=500').then(setRecipes).catch(e => setError(e.message))
  }, [])

  useEffect(() => {
    if (!picked) return
    setBench(null)
    fetchJson(`/api/bench/${picked}/?quality=${quality}${orBetter ? '&or_better=1' : ''}`)
      .then(setBench).catch(e => setError(e.message))
  }, [picked, quality, orBetter])

  const kinds = useMemo(() => [...new Set((recipes || []).map(r => r.kind))], [recipes])

  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    const lvl = parseInt(level, 10)
    return (recipes || [])
      .filter(r => !kind || r.kind === kind)
      .filter(r => words.every(w => `${r.name} ${r.effect} ${r.ingredients.map(i => i.name).join(' ')}`.toLowerCase().includes(w)))
      .filter(r => Number.isNaN(lvl) || (r.min_level <= lvl && lvl <= r.max_level))
  }, [recipes, kind, search, level])

  return (
    <div className="page">
      <Link to="/" className="back-link">← back to the Hall</Link>
      <h1 className="page-title">Crafting bench</h1>
      <p className="section-note">
        Pick something to craft and a quality, and see whose satchel holds each piece.
        Satchels are as of each character's last apiPostSatchel.
      </p>
      {error && <p className="status-error">{error}</p>}

      <div className="bench">
        <section className="section bench-pick">
          <h2 className="section-title">What to craft</h2>
          <div className="table-tools">
            {kinds.length > 1 && (
              <select className="search search-level" value={kind} onChange={e => setKind(e.target.value)} aria-label="Kind">
                <option value="">Everything</option>
                {kinds.map(k => <option key={k} value={k}>{kindLabel(k)}</option>)}
              </select>
            )}
            <input className="search" type="search" placeholder="Name, effect or ingredient" value={search}
              onChange={e => setSearch(e.target.value)} aria-label="Search recipes" />
            <input className="search search-level" type="number" min="1" max="200" placeholder="Crafting level"
              value={level} onChange={e => setLevel(e.target.value)} aria-label="Only recipes for this crafting level" />
          </div>
          {!recipes && !error && <p className="status-loading">Loading recipes…</p>}
          {recipes && (
            <>
              <p className="section-note">{shown.length} of {recipes.length}</p>
              <ul className="recipe-list">
                {shown.map(r => (
                  <li key={r.id}>
                    <button className={`recipe ${picked === r.id ? 'recipe-picked' : ''}`} onClick={() => setPicked(r.id)}>
                      <span className="recipe-name">{r.name}</span>
                      <span className="recipe-meta">{r.min_level}–{r.max_level}{r.effect ? ` · ${r.effect}` : ''}{!kind && kinds.length > 1 ? ` · ${kindLabel(r.kind)}` : ''}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </section>

        <section className="section bench-result">
          {!picked && <p className="room-empty">Pick something on the left.</p>}
          {picked && !bench && !error && <p className="status-loading">Checking satchels…</p>}
          {bench && <BenchResult bench={bench} quality={quality} setQuality={setQuality} orBetter={orBetter} setOrBetter={setOrBetter} />}
        </section>
      </div>
    </div>
  )
}

function BenchResult({ bench, quality, setQuality, orBetter, setOrBetter }) {
  const { recipe, characters, ingredients, makers, short, enough_together } = bench
  return (
    <>
      <h2 className="section-title">{recipe.name}</h2>
      <p className="section-note">
        {kindLabel(recipe.kind)}, levels {recipe.min_level}–{recipe.max_level}{recipe.effect ? `, ${recipe.effect}` : ''}
      </p>
      <div className="table-tools">
        <select className="search search-level" value={quality} onChange={e => setQuality(e.target.value)} aria-label="Quality">
          {QUALITIES.map(q => <option key={q} value={q}>{capitalize(q)}</option>)}
        </select>
        <label className="section-note">
          <input type="checkbox" checked={orBetter} onChange={e => setOrBetter(e.target.checked)} /> or better
        </label>
      </div>

      <p className="bench-verdict">
        {makers.length > 0
          ? <>Can make it now: {makers.map((c, n) => <span key={c}>{n > 0 && ', '}<Link to={`/character/${encodeURIComponent(c)}`} className="room-player-name">{capitalize(c)}</Link></span>)}</>
          : enough_together
            ? 'Nobody has it all, but there is enough between them. Move the pieces to one character.'
            : 'Not enough of everything between all the characters.'}
      </p>

      {characters.length === 0
        ? <p className="room-empty">No satchels posted yet. Run apiPostSatchel on each character.</p>
        : (
          <div className="table-wrap">
            <table className="satchel bench-grid">
              <thead>
                <tr>
                  <th className="col-text">Needs</th>
                  {characters.map(c => (
                    <th key={c} className={`col-num ${short[c].length ? '' : 'bench-maker'}`}>{capitalize(c)}</th>
                  ))}
                  <th className="col-num">All</th>
                </tr>
              </thead>
              <tbody>
                {ingredients.map(i => i.any_gem ? (
                  <tr key={i.component}>
                    <td className="col-text">{i.quantity > 1 ? `${i.quantity} × ` : ''}{i.name}</td>
                    <td colSpan={characters.length + 1} className="col-text section-note">Any {i.name} you've crafted. Not in satchels, so not counted.</td>
                  </tr>
                ) : (
                  <tr key={i.component}>
                    <td className="col-text">{i.quantity > 1 ? `${i.quantity} × ` : ''}{i.name}</td>
                    {characters.map(c => {
                      const held = i.by_character[c]
                      const others = QUALITIES.filter(q => held[q]).map(q => `${held[q]} ${q}`).join(', ')
                      return (
                        <td key={c} title={others || 'none'}
                          className={`col-num ${held.usable >= i.quantity ? 'bench-have' : held.usable ? 'bench-some' : 'zero'}`}>
                          {held.usable || (others ? <span className="bench-other">{others.split(',')[0]}</span> : '·')}
                        </td>
                      )
                    })}
                    <td className={`col-num col-total ${i.total_usable >= i.quantity ? '' : 'bench-short'}`}>{i.total_usable}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      <p className="section-note">
        Numbers count {bench.counts_as.join(' or ')} only. A grey note means they hold it, but at another quality (hover for all).
      </p>
    </>
  )
}
