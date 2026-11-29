import { useMemo, useState } from 'react'

const QUALITIES = ['legendary', 'superior', 'good', 'average', 'poor']

const COLUMNS = [
  { key: 'component', label: 'Component', text: true },
  { key: 'min_level', label: 'Level' },
  ...QUALITIES.map(q => ({ key: q, label: q.charAt(0).toUpperCase() + q.slice(1) })),
  { key: 'total', label: 'Total' },
]

function titleCase(name) {
  return name.replace(/\b\w/g, c => c.toUpperCase())
}

// One character's satchel: a row per component with a count per quality.
// Search by name, sort by any column, and give a crafting level to pick out
// what can be worked at that level (min to trivial).
export default function SatchelTable({ rows }) {
  const [search, setSearch] = useState('')
  const [level, setLevel] = useState('')
  const [sort, setSort] = useState({ key: 'component', dir: 1 })

  const shown = useMemo(() => {
    const words = search.toLowerCase().split(/\s+/).filter(Boolean)
    const lvl = parseInt(level, 10)
    return rows
      .filter(r => words.every(w => r.component.includes(w)))
      .filter(r => Number.isNaN(lvl) || (r.min_level <= lvl && lvl <= r.max_level))
      .sort((a, b) => {
        const col = COLUMNS.find(c => c.key === sort.key)
        const cmp = col.text ? a[sort.key].localeCompare(b[sort.key]) : a[sort.key] - b[sort.key]
        return cmp * sort.dir || a.component.localeCompare(b.component)
      })
  }, [rows, search, level, sort])

  const totals = useMemo(() => {
    const t = { total: 0 }
    QUALITIES.forEach(q => { t[q] = 0 })
    shown.forEach(r => {
      QUALITIES.forEach(q => { t[q] += r[q] })
      t.total += r.total
    })
    return t
  }, [shown])

  function sortBy(key) {
    setSort(s => ({ key, dir: s.key === key ? -s.dir : (key === 'component' ? 1 : -1) }))
  }

  return (
    <>
      <div className="table-tools">
        <input
          className="search"
          type="search"
          placeholder="Search components"
          value={search}
          onChange={e => setSearch(e.target.value)}
          aria-label="Search components"
        />
        <input
          className="search search-level"
          type="number"
          min="1"
          max="200"
          placeholder="Crafting level"
          value={level}
          onChange={e => setLevel(e.target.value)}
          aria-label="Only components workable at this crafting level"
        />
        <span className="section-note">
          {shown.length} of {rows.length} components, {totals.total} items
        </span>
      </div>
      <div className="table-wrap">
        <table className="satchel">
          <thead>
            <tr>
              {COLUMNS.map(c => (
                <th
                  key={c.key}
                  className={`${c.text ? 'col-text' : 'col-num'} sortable ${sort.key === c.key ? 'sorted' : ''}`}
                  onClick={() => sortBy(c.key)}
                  aria-sort={sort.key === c.key ? (sort.dir > 0 ? 'ascending' : 'descending') : 'none'}
                >
                  {c.label}
                  {sort.key === c.key && <span className="sort-arrow">{sort.dir > 0 ? '▲' : '▼'}</span>}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {shown.map(r => (
              <tr key={r.component}>
                <td className="col-text">{titleCase(r.component)}</td>
                <td className="col-num">{r.min_level}–{r.max_level}</td>
                {QUALITIES.map(q => (
                  <td key={q} className={`col-num q-${q} ${r[q] ? '' : 'zero'}`}>{r[q] || '·'}</td>
                ))}
                <td className="col-num col-total">{r.total}</td>
              </tr>
            ))}
            {shown.length === 0 && (
              <tr><td colSpan={COLUMNS.length} className="room-empty">No components match.</td></tr>
            )}
          </tbody>
          {shown.length > 0 && (
            <tfoot>
              <tr>
                <td className="col-text">Total</td>
                <td></td>
                {QUALITIES.map(q => <td key={q} className={`col-num q-${q}`}>{totals[q]}</td>)}
                <td className="col-num col-total">{totals.total}</td>
              </tr>
            </tfoot>
          )}
        </table>
      </div>
    </>
  )
}
