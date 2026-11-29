import { useEffect, useState } from 'react'

// A very small router, so the site needs no routing library. Pages have real
// addresses (/character/byron), which nginx serves as the app (try_files).

// The address without the host: the path and any ?query
function current() {
  return window.location.pathname + window.location.search
}

export function navigate(path) {
  if (path === current()) return
  window.history.pushState({}, '', path)
  window.dispatchEvent(new PopStateEvent('popstate'))
  window.scrollTo(0, 0)
}

// The path and query (/items?name=ring), so a page re-renders when either changes
export function usePath() {
  const [path, setPath] = useState(current())
  useEffect(() => {
    const onChange = () => setPath(current())
    window.addEventListener('popstate', onChange)
    return () => window.removeEventListener('popstate', onChange)
  }, [])
  return path
}

// A link that changes page without reloading. Ctrl/middle-click still opens a new tab
export function Link({ to, className, children, ...rest }) {
  function onClick(e) {
    if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
    e.preventDefault()
    navigate(to)
  }
  return (
    <a href={to} className={className} onClick={onClick} {...rest}>
      {children}
    </a>
  )
}

// Matches a path like /character/:name and returns the parts, or null. Any ?query is ignored
export function match(pattern, path) {
  const want = pattern.split('/').filter(Boolean)
  const have = path.split('?')[0].split('/').filter(Boolean)
  if (want.length !== have.length) return null
  const params = {}
  for (let i = 0; i < want.length; i++) {
    if (want[i].startsWith(':')) params[want[i].slice(1)] = decodeURIComponent(have[i])
    else if (want[i] !== have[i]) return null
  }
  return params
}

// One value from the address's ?query
export function queryParam(name) {
  return new URLSearchParams(window.location.search).get(name) || ''
}
