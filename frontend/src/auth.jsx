import { createContext, useCallback, useContext, useEffect, useState } from 'react'

// Who's logged in on this browser. Logging in uses a staff account (the same as the admin)
// and the server keeps a session cookie. Changes send the CSRF token /api/auth/me/ gives,
// since the CSRF cookie itself can't be read by the page.

const AuthContext = createContext(null)

async function post(url, body, csrf) {
  const res = await fetch(url, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': csrf || '' },
    body: JSON.stringify(body || {}),
  })
  const data = await res.json().catch(() => ({}))
  if (res.status === 429) throw new Error('Too many tries. Wait a minute and try again.')
  if (!res.ok) throw new Error(data.detail || `Error ${res.status}`)
  return data
}

export function AuthProvider({ children }) {
  const [me, setMe] = useState({ authenticated: false, is_staff: false, username: null, csrf: '' })

  const refresh = useCallback(async () => {
    const res = await fetch('/api/auth/me/', { credentials: 'same-origin', headers: { Accept: 'application/json' } })
    if (res.ok) setMe(await res.json())
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const login = useCallback(async (username, password) => {
    setMe(await post('/api/auth/login/', { username, password }, me.csrf))
  }, [me.csrf])

  const logout = useCallback(async () => {
    setMe(await post('/api/auth/logout/', {}, me.csrf))
  }, [me.csrf])

  // A change (PATCH, DELETE) as the logged-in user
  const send = useCallback(async (method, url, body) => {
    const res = await fetch(url, {
      method,
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json', 'X-CSRFToken': me.csrf },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
    if (res.status === 204) return null
    const data = await res.json().catch(() => ({}))
    if (!res.ok) {
      const detail = data.detail || Object.entries(data).map(([k, v]) => `${k}: ${[].concat(v).join(' ')}`).join('; ')
      throw new Error(detail || `Error ${res.status}`)
    }
    return data
  }, [me.csrf])

  return <AuthContext.Provider value={{ me, login, logout, send, refresh }}>{children}</AuthContext.Provider>
}

export function useAuth() {
  return useContext(AuthContext)
}

// The Log in link in the header, its form, and Log out once you're in
export function LoginControl() {
  const { me, login, logout } = useAuth()
  const [open, setOpen] = useState(false)
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (me.authenticated) {
    return (
      <span className="login-control">
        <span className="section-note">Editing as {me.username}</span>
        <button type="button" className="link-button login-link" onClick={() => logout()}>Log out</button>
      </span>
    )
  }

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await login(username, password)
      setOpen(false)
      setPassword('')
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <span className="login-control">
      <button type="button" className="link-button login-link" onClick={() => setOpen(o => !o)}>Log in</button>
      {open && (
        <form className="login-form" onSubmit={submit}>
          <input className="search" autoComplete="username" placeholder="Username" value={username}
            onChange={e => setUsername(e.target.value)} aria-label="Username" autoFocus />
          <input className="search" type="password" autoComplete="current-password" placeholder="Password" value={password}
            onChange={e => setPassword(e.target.value)} aria-label="Password" />
          <button type="submit" className="button" disabled={busy || !username || !password}>{busy ? 'Logging in…' : 'Log in'}</button>
          {error && <span className="status-error form-error">{error}</span>}
        </form>
      )}
    </span>
  )
}
