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
