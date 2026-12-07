import { EP } from './endpoints.js'

const BASE = import.meta.env.VITE_API_BASE || '/api'
const TOKEN_KEY = 'hub_token' // same key as the Hub's own pages, so both interfaces share one login
const SESSION_KEY = 'hub_session'

export class ApiFail extends Error {
  constructor(message, status = 0, code = 'ERROR') {
    super(message)
    this.status = status
    this.code = code
  }
}

// sessionStorage can be blocked (private mode, strict settings), so every access is wrapped.
export const tokenStore = {
  get: () => { try { return sessionStorage.getItem(TOKEN_KEY) } catch { return null } },
  set: (t) => { try { sessionStorage.setItem(TOKEN_KEY, t) } catch { /* the login then lasts only for this page view */ } },
  clear: () => { try { sessionStorage.removeItem(TOKEN_KEY); sessionStorage.removeItem(SESSION_KEY) } catch { /* nothing to clear */ } },
  getSession: () => { try { return JSON.parse(sessionStorage.getItem(SESSION_KEY) || 'null') } catch { return null } },
  setSession: (s) => { try { sessionStorage.setItem(SESSION_KEY, JSON.stringify(s)) } catch { /* see above */ } },
}

let onUnauthorized = () => {}
export const setUnauthorizedHandler = (fn) => { onUnauthorized = fn }

function withQuery(path, query) {
  const q = new URLSearchParams()
  Object.entries(query || {}).forEach(([k, v]) => { if (v !== '' && v != null) q.set(k, String(v)) })
  const s = q.toString()
  return s ? `${path}?${s}` : path
}

/** Calls the Hub API. Throws ApiFail (with the server's own message and code) on any problem. */
export async function http(method, path, { body, query, blob = false, auth = true } = {}) {
  const headers = { Accept: 'application/json' }
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  const token = tokenStore.get()
  if (auth && token) headers.Authorization = `Bearer ${token}`
  let res
  try {
    res = await fetch(BASE + withQuery(path, query), {
      method, headers, cache: 'no-store',
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiFail('Cannot reach the server. Check your connection and try again.', 0, 'NETWORK')
  }
  if (res.status === 204) return null
  if (!res.ok) {
    let err = {}
    try { err = (await res.json()).error || {} } catch { /* the body was not JSON */ }
    const code = err.code || 'ERROR'
    if (res.status === 401 && auth && path !== EP.login) onUnauthorized(err.message, code)
    throw new ApiFail(err.message || 'Something went wrong. Please try again.', res.status, code)
  }
  if (blob) {
    const disposition = res.headers.get('Content-Disposition') || ''
    const m = /filename="?([^";]+)"?/.exec(disposition)
    return { blob: await res.blob(), filename: m ? m[1] : 'clearance_report' }
  }
  try { return await res.json() } catch { throw new ApiFail('The server sent an answer the page could not read.', res.status, 'BAD_JSON') }
}
