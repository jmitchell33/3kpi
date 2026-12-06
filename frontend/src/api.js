// Reading from the 3kpi API. Everything the site shows is public, so no token is needed.

export async function fetchJson(url) {
  const res = await fetch(url, { headers: { Accept: 'application/json' } })
  if (res.status === 404) return null
  if (!res.ok) throw new Error(`API error ${res.status}`)
  return res.json()
}

// Lists come a page at a time. This follows "next" until it has them all
export async function fetchAllPages(url) {
  const results = []
  let next = url
  while (next) {
    const data = await fetchJson(next)
    if (!data) break
    results.push(...data.results)
    next = data.next
  }
  return results
}

export function capitalize(name) {
  return name ? name.charAt(0).toUpperCase() + name.slice(1) : ''
}

// A kill's xp was the change in the character's total xp, which at trillions only moves in steps of
// 8192. So 8192 means it gave 8192 or less, and is shown that way. 3kdb now reads the exact amount
export const XP_STEP_NOTE = 'The total xp only moves in steps of 8192 at this size, so the kill gave 8,192 or less'
export function xpText(n) {
  if (n === null || n === undefined) return null
  return Number(n) === 8192 ? '≤ 8,192' : Number(n).toLocaleString()
}
