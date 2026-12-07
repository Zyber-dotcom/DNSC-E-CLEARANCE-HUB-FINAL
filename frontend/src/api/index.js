import { http, tokenStore, ApiFail } from './http.js'
import { EP } from './endpoints.js'

export { tokenStore, ApiFail }
export const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true'

// Every screen calls these functions and nothing else. One function per Hub endpoint (docs/api_spec.md).
const real = {
  login: (username, password) => http('POST', EP.login, { body: { username, password }, auth: false }),
  logout: () => http('POST', EP.logout),
  me: () => http('GET', EP.me),
  deadline: () => http('GET', EP.deadline),
  deadlineUpdate: (data) => http('PUT', EP.deadline, { body: data }),
  clearance: (sid) => http('GET', EP.clearanceOne(sid)),
  clearanceList: (query) => http('GET', EP.clearanceList, { query }),
  // Sign-off must send exactly {} and a hold exactly {reason} (the API rejects any other body).
  decide: ({ sid, office, status, reason }) =>
    status === 'CLEARED'
      ? http('POST', EP.signoff(sid, office), { body: {} })
      : http('POST', EP.hold(sid, office), { body: { reason } }),
  slip: (sid) => http('GET', EP.slip(sid)),
  verifySlip: (token) => http('POST', EP.slipVerify, { body: { token } }),
  summary: () => http('GET', EP.summary),
  imports: (query) => http('GET', EP.imports, { query }),
  rejects: (query) => http('GET', EP.rejects, { query }),
  audit: (query) => http('GET', EP.audit, { query }),
  report: (query) => http('GET', EP.report, { query, blob: true }),
}

// Demo mode (VITE_USE_MOCK=true) swaps in an in-browser copy of the API. In a normal build this branch is removed.
function makeMock() {
  let loaded
  return new Proxy({}, { get: (_, name) => async (...args) => (await (loaded ??= import('./mock.js'))).mock[name](...args) })
}
export const api = USE_MOCK ? makeMock() : real
