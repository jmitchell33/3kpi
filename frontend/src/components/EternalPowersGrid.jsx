import { useEffect, useState } from 'react'
import { POWERS, formatDuration, formatPower, getRemainingMs } from './EternalPowersTable'

// One character's eternal powers as tiles: ready, on cooldown (counting down),
// or not unlocked. Ready and cooling-down powers come first.
export default function EternalPowersGrid({ row }) {
  const [, setTick] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setTick(n => n + 1), 1000)
    return () => clearInterval(t)
  }, [])

  const powers = POWERS.map(p => {
    const remaining = getRemainingMs(row[`cooldown_${p}`])
    const state = remaining > 0 ? 'cooldown' : row[p] ? 'ready' : 'locked'
    return { key: p, state, remaining }
  })
  const order = { ready: 0, cooldown: 1, locked: 2 }
  powers.sort((a, b) => order[a.state] - order[b.state] || a.key.localeCompare(b.key))
  const ready = powers.filter(p => p.state === 'ready').length
  const cooling = powers.filter(p => p.state === 'cooldown').length

  return (
    <>
      <p className="section-note">
        {ready} ready, {cooling} on cooldown, {powers.length - ready - cooling} not unlocked
      </p>
      <div className="power-grid">
        {powers.map(p => (
          <div key={p.key} className={`power-tile power-${p.state}`}>
            <span className="power-name">{formatPower(p.key)}</span>
            <span className="power-status">
              {p.state === 'ready' && 'Ready'}
              {p.state === 'cooldown' && `⏳ ${formatDuration(p.remaining)}`}
              {p.state === 'locked' && 'Not unlocked'}
            </span>
          </div>
        ))}
      </div>
    </>
  )
}
