import { useState, useEffect } from 'react'

export const POWERS = [
  'hmheal', 'destroy', 'divine_insight', 'duplicate_creature', 'duplicate_item',
  'embiggen', 'energy_well', 'enlarge', 'farsight', 'fry', 'hasten', 'heal',
  'heightened_awareness', 'immortality', 'pick_pocket', 'protection', 'quicken',
  'redact', 'refresh_area', 'refresh_item', 'reset_dungeon', 'resurrect', 'shred',
  'summon', 'teleport', 'unload_room', 'reload_item',
]

export function formatPower(key) {
  return key.split('_').map(w => w.charAt(0).toUpperCase() + w.slice(1)).join(' ')
}

export function getRemainingMs(isoString) {
  if (!isoString) return 0
  return Math.max(0, new Date(isoString) - Date.now())
}

export function formatDuration(ms) {
  if (ms <= 0) return null
  const h = Math.floor(ms / 3600000)
  const m = Math.floor((ms % 3600000) / 60000)
  const s = Math.floor((ms % 60000) / 1000)
  if (h > 0) return `${h}h ${m}m`
  if (m > 0) return `${m}m ${s}s`
  return `${s}s`
}

async function fetchAllPages(url) {
  const results = []
  let next = url
  while (next) {
    const res = await fetch(next)
    if (!res.ok) throw new Error(`API error ${res.status}`)
    const data = await res.json()
    results.push(...data.results)
    next = data.next
  }
  return results
}

function PowerCell({ row, power, now }) {
  const cooldownKey = `cooldown_${power}`
  const remainingMs = getRemainingMs(row[cooldownKey])
  const onCooldown = remainingMs > 0

  if (onCooldown) {
    return (
      <span className="power-on-cooldown">
        <span className="cooldown-icon">⏳</span>
        <span className="cooldown-timer">{formatDuration(remainingMs)}</span>
      </span>
    )
  }

  if (row[power]) return <span className="power-unlocked">✓</span>
  return <span className="power-locked">·</span>
}

// What the row doesn't show: the power's tier, its energy cost and how long its cooldown is
function DetailCell({ row, power }) {
  const d = row.details?.[power]
  if (!d) return <span className="cooldown-na">—</span>
  if (!d.tier || d.tier === '0') return <span className="cooldown-na">not learned</span>
  return (
    <span className="power-detail">
      <span>Tier {d.tier}</span>
      {d.energy && <span>{d.energy} nrg</span>}
      {d.cooldown && <span>{d.cooldown} cd</span>}
    </span>
  )
}

export default function EternalPowersTable() {
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [expanded, setExpanded] = useState(new Set())
  const [now, setNow] = useState(Date.now())

  useEffect(() => {
    fetchAllPages('/api/eternal_powers/')
      .then(data => {
        const sorted = [...data].sort((a, b) =>
          a.character.localeCompare(b.character)
        )
        setRows(sorted)
      })
      .catch(err => setError(err.message))
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    const interval = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(interval)
  }, [])

  function toggleExpanded(id) {
    setExpanded(prev => {
      const next = new Set(prev)
      next.has(id) ? next.delete(id) : next.add(id)
      return next
    })
  }

  if (loading) return <div className="status-loading">Loading powers…</div>
  if (error) return <div className="status-error">Error: {error}</div>

  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th className="col-character">
              Character
              <span className="count-badge">{rows.length}</span>
            </th>
            {POWERS.map(p => (
              <th key={p} title={formatPower(p)}>{formatPower(p)}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(row => {
            const isExpanded = expanded.has(row.id)
            return (
              <>
                <tr key={row.id} className={isExpanded ? 'row-expanded' : ''}>
                  <td className="col-character">
                    <button
                      className="toggle-btn"
                      onClick={() => toggleExpanded(row.id)}
                      title={isExpanded ? 'Hide tiers' : 'Show tiers, energy and full cooldowns'}
                    >
                      {isExpanded ? '▾' : '▸'}
                    </button>
                    {row.character}
                  </td>
                  {POWERS.map(p => (
                    <td key={p}>
                      <PowerCell row={row} power={p} now={now} />
                    </td>
                  ))}
                </tr>

                {isExpanded && (
                  <tr key={`${row.id}-cooldowns`} className="row-cooldown">
                    <td className="col-character col-cooldown-label">
                      {row.details && Object.keys(row.details).length ? 'Tier · energy · cooldown' : 'Post again for tiers'}
                    </td>
                    {POWERS.map(p => (
                      <td key={p} className="td-cooldown">
                        <DetailCell row={row} power={p} />
                      </td>
                    ))}
                  </tr>
                )}
              </>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
