// Demo copy of the Hub API for working without the backend (npm run dev:mock). It follows the same shapes
// and the same permission rules as app/api.py, with data taken from the starter kit. Any non-empty password works.
import data from './mock-data.json'
import { ApiFail } from './http.js'
import { OFFICES } from '../utils/format.js'

const wait = (ms = 250) => new Promise((r) => setTimeout(r, ms + Math.random() * 150))
const iso = (offsetMs = 0) => new Date(Date.now() + offsetMs).toISOString().replace(/\.\d{3}Z$/, 'Z')
let db = structuredClone(data.students)
const audit = []
let auditId = 0
const slips = new Map()

/** Puts the demo data back as it was (used by the tests, so one test cannot change the next). */
export function resetMock() { db = structuredClone(data.students); audit.length = 0; auditId = 0; slips.clear() }
const USERS = {
  admin1: { user_id: 1, username: 'admin1', role: 'admin', student_id: null, office_code: null },
  staff_library: { user_id: 2, username: 'staff_library', role: 'staff', student_id: null, office_code: 'LIBRARY' },
  staff_accounting: { user_id: 3, username: 'staff_accounting', role: 'staff', student_id: null, office_code: 'ACCOUNTING' },
  staff_affairs: { user_id: 4, username: 'staff_affairs', role: 'staff', student_id: null, office_code: 'STUDENT_AFFAIRS' },
  'navarro.mark': { user_id: 5, username: 'navarro.mark', role: 'student', student_id: '2026-29417', office_code: null },
  'santos.rhea': { user_id: 6, username: 'santos.rhea', role: 'student', student_id: '2024-46072', office_code: null },
  'morales.ana': { user_id: 7, username: 'morales.ana', role: 'student', student_id: '2025-81367', office_code: null },
}

const fail = (status, code, message) => { throw new ApiFail(message, status, code) }
function log(user, action, student_id = null, office_code = null, detail = null) {
  audit.unshift({ audit_id: ++auditId, user_id: user.user_id, username: user.username, action, student_id, office_code, detail, created_at: iso() })
}
function caller() {
  const t = (sessionStorage.getItem('hub_token') || '')
  const u = t.startsWith('mock.') && USERS[t.slice(5)]
  return u || fail(401, 'TOKEN_MISSING', 'Login required')
}
const rebuild = (c) => {
  c.holds = c.offices.filter((o) => o.status === 'HOLD').map((o) => ({ office_code: o.office_code, office_name: o.office_name, reason: o.reason }))
  c.overall_status = c.holds.length ? 'HOLD' : 'CLEARED'
  return c
}
function limit(c, user) {
  if (user.role !== 'staff') return structuredClone(c)
  const hide = (e) => (e.office_code === user.office_code || e.reason == null ? e : { ...e, reason: `Details are held by the ${e.office_name} office` })
  return { ...structuredClone(c), offices: c.offices.map(hide), holds: c.holds.map(hide) }
}
const find = (sid) => db.find((s) => s.student_id === sid)
const paged = (rows, q) => {
  const page = +q.page || 1, size = +q.size || 20
  return { page, size, total: rows.length, items: rows.slice((page - 1) * size, page * size) }
}

export const mock = {
  async login(username, password) {
    await wait(400)
    const user = USERS[username]
    if (!user || !password) fail(401, 'INVALID_CREDENTIALS', 'Wrong username or password')
    log(user, 'LOGIN_OK')
    return { token: 'mock.' + username, expires_at: iso(60 * 60 * 1000), user }
  },
  async logout() { const u = caller(); log(u, 'LOGOUT'); return null },
  async me() { await wait(80); return caller() },
  async deadline() { await wait(); caller(); return { ...data.deadline, today: iso().slice(0, 10) } },
  async deadlineUpdate(body) {
    await wait();
    const u = caller()
    if (u.role !== 'admin') fail(403, 'FORBIDDEN', 'Admins only')

    // Validate the input
    if (!body || typeof body !== 'object') fail(400, 'INVALID_PARAMETER', 'Request body must be an object')
    const label = (body.label || 'Clearance period').trim().substring(0, 80)

    const start_date = body.start_date
    const deadline_date = body.deadline_date

    if (!start_date) fail(400, 'INVALID_PARAMETER', 'start_date is required')
    if (!deadline_date) fail(400, 'INVALID_PARAMETER', 'deadline_date is required')

    // Validate date formats
    if (!/^\d{4}-\d{2}-\d{2}$/.test(start_date)) {
      fail(400, 'INVALID_PARAMETER', 'start_date must look like YYYY-MM-DD')
    }
    if (!/^\d{4}-\d{2}-\d{2}$/.test(deadline_date)) {
      fail(400, 'INVALID_PARAMETER', 'deadline_date must look like YYYY-MM-DD')
    }

    // Validate deadline_date > start_date
    if (deadline_date <= start_date) {
      fail(400, 'INVALID_PARAMETER', 'deadline_date must be after start_date')
    }

    // Check if deadline_date is a working day (weekday and not holiday)
    const deadlineDateObj = new Date(deadline_date)
    const dayOfWeek = deadlineDateObj.getUTCDay()
    if (dayOfWeek === 0 || dayOfWeek === 6) {
      fail(400, 'INVALID_PARAMETER', 'deadline_date must be a working day (not a weekend or Philippine holiday)')
    }

    // Check if it's a holiday (in the mock data's holidays array)
    const isHoliday = data.deadline.holidays?.some(h => h.date === deadline_date)
    if (isHoliday) {
      fail(400, 'INVALID_PARAMETER', 'deadline_date must be a working day (not a weekend or Philippine holiday)')
    }

    // Update the mock data (ignore working_days if provided, store only deadline_date)
    data.deadline = { ...data.deadline, label, start_date, deadline_date }

    // Compute working_days for backward compatibility with response
    // Count working days between start_date and deadline_date
    let working_days = 0
    const startDate = new Date(start_date)
    const endDate = new Date(deadline_date)
    const holidays = new Set(data.deadline.holidays?.map(h => h.date) || [])

    let currentDate = new Date(startDate)
    const oneDay = 24 * 60 * 60 * 1000
    currentDate = new Date(Math.floor(currentDate.getTime() / oneDay) * oneDay + oneDay) // move to next day

    while (currentDate <= endDate) {
      const day = currentDate.getUTCDay()
      const isoDate = currentDate.toISOString().split('T')[0]
      if (day >= 1 && day <= 5 && !holidays.has(isoDate)) {
        working_days++
      }
      currentDate = new Date(currentDate.getTime() + oneDay)
    }

    log(u, 'UPDATE_DEADLINE', null, null, `label=${label}, start_date=${start_date}, deadline_date=${deadline_date}`)
    return { status: 'updated', label, start_date, deadline_date, working_days }
  },
  async clearance(sid) {
    await wait(); const u = caller()
    if (u.role === 'student' && u.student_id !== sid) fail(403, 'FORBIDDEN', 'You may only view your own clearance')
    const c = find(sid) || fail(404, 'NOT_FOUND', 'No such student')
    if (u.role !== 'student') log(u, 'VIEW_CLEARANCE', sid)
    return limit(c, u)
  },
  async clearanceList(q = {}) {
    await wait(); const u = caller()
    if (u.role === 'student') fail(403, 'FORBIDDEN', 'Staff or admin only')
    if (u.role === 'staff' && q.hold_office !== u.office_code) fail(403, 'FORBIDDEN', 'Staff may only list students on hold at their own office (use hold_office)')
    let rows = db
    if (q.status) rows = rows.filter((c) => c.overall_status === q.status)
    if (q.hold_office) rows = rows.filter((c) => c.holds.some((h) => h.office_code === q.hold_office))
    const keys = ['student_id', 'name', 'program_code', 'year_level', 'registrar_status', 'overall_status', 'holds']
    return paged(rows.map((c) => { const l = limit(c, u); return Object.fromEntries(keys.map((k) => [k, l[k]])) }), q)
  },
  async decide({ sid, office, status, reason }) {
    await wait(350); const u = caller()
    if (!(u.role === 'staff' && u.office_code === office)) fail(403, 'FORBIDDEN', 'Only staff of this office may sign off or place holds here')
    const c = find(sid) || fail(404, 'NOT_FOUND', 'No such student')
    const o = c.offices.find((x) => x.office_code === office)
    const clean = (reason || '').split(/\s+/).filter(Boolean).join(' ')
    if (status === 'HOLD' && (!clean || clean.length > 200)) fail(400, 'INVALID_REASON', 'reason must be 1 to 200 printable characters')
    const before = o.has_record ? o.status : 'NONE'
    Object.assign(o, { status, reason: status === 'HOLD' ? clean : null, has_record: true, source: 'MANUAL', updated_at: iso() })
    rebuild(c)
    log(u, status === 'CLEARED' ? 'SIGNOFF' : 'HOLD_PLACED', sid, office, `${before} -> ${status}` + (status === 'HOLD' ? `: ${clean}` : ''))
    return limit(c, u)
  },
  async slip(sid) {
    await wait(500); const u = caller()
    if (u.role === 'student' && u.student_id !== sid) fail(403, 'FORBIDDEN', 'You may only access your own clearance slip')
    const c = find(sid) || fail(404, 'NOT_FOUND', 'No such student')
    if (c.overall_status !== 'CLEARED') fail(409, 'NOT_CLEARED', 'Clearance slip is available only after all offices are CLEARED.')
    const rand = (n) => Array.from({ length: n }, () => '0123456789abcdef'[Math.floor(Math.random() * 16)]).join('')
    const token = `${btoa(JSON.stringify({ student_id: sid, n: rand(8) })).replace(/=/g, '')}.${rand(64)}`
    const s = { student_id: sid, name: c.name, program_code: c.program_code, year_level: c.year_level, overall_status: 'CLEARED',
      issued_at: iso(), expires_at: iso(24 * 3600 * 1000), short_code: `DNSC-${rand(4).toUpperCase()}-${rand(4).toUpperCase()}`, token }
    slips.set(token, s)
    log(u, 'ISSUE_SLIP', sid, null, `code=${s.short_code}`)
    return s
  },
  async verifySlip(token) {
    await wait(450); const u = caller()
    if (u.role === 'student') fail(403, 'FORBIDDEN', 'Only office staff or administrators may verify clearance slips')
    const s = slips.get((token || '').trim())
    if (!s) fail(400, 'INVALID_SLIP', 'Slip token format is invalid.')
    const c = find(s.student_id)
    const ok = c.overall_status === 'CLEARED'
    log(u, 'VERIFY_SLIP', s.student_id, u.office_code, `code=${s.short_code}, status=${ok ? 'VALID' : 'REVOKED_HOLD'}`)
    return { valid: ok, status: ok ? 'VALID' : 'REVOKED_HOLD',
      message: ok ? 'Verified authentic clearance slip. Student is currently CLEARED across all offices.' : 'Signature is authentic, but a HOLD was placed after this slip was issued.',
      short_code: s.short_code, student_id: c.student_id, name: c.name, program_code: c.program_code, year_level: c.year_level,
      overall_status: c.overall_status, issued_at: s.issued_at, expires_at: s.expires_at,
      offices: c.offices.map((o) => ({ office_code: o.office_code, office_name: o.office_name, status: o.status })) }
  },
  async summary() {
    await wait(); const u = caller(); if (u.role !== 'admin') fail(403, 'FORBIDDEN', 'Admins only')
    const holds_by_office = Object.fromEntries(OFFICES.map((o) => [o, db.filter((c) => c.holds.some((h) => h.office_code === o)).length]))
    const hold = db.filter((c) => c.overall_status === 'HOLD').length
    return { students: db.length, cleared: db.length - hold, hold, holds_by_office }
  },
  async imports(q = {}) { await wait(); if (caller().role !== 'admin') fail(403, 'FORBIDDEN', 'Admins only'); return paged(data.imports.filter((i) => !q.source || i.source === q.source), q) },
  async rejects(q = {}) { await wait(); if (caller().role !== 'admin') fail(403, 'FORBIDDEN', 'Admins only'); return paged(data.rejects.filter((r) => !q.batch_id || r.batch_id === +q.batch_id), q) },
  async audit(q = {}) {
    await wait(); if (caller().role !== 'admin') fail(403, 'FORBIDDEN', 'Admins only')
    return paged(audit.filter((a) => (!q.action || a.action === q.action) && (!q.student_id || a.student_id === q.student_id) && (!q.office_code || a.office_code === q.office_code)), q)
  },
  async report({ format = 'csv', status, masked = 'true' }) {
    await wait(450); const u = caller(); if (u.role !== 'admin') fail(403, 'FORBIDDEN', 'Admins only')
    const mask = masked !== 'false'
    const rows = db.filter((c) => !status || c.overall_status === status).map((c) => ({
      student_id: mask ? c.student_id.replace(/^(\d{4}-)\d{3}/, '$1***') : c.student_id, name: c.name, program_code: c.program_code, year_level: c.year_level,
      registrar_status: c.registrar_status, overall_status: c.overall_status,
      library_status: c.offices[0].status, accounting_status: c.offices[1].status, student_affairs_status: c.offices[2].status, hold_count: c.holds.length }))
    log(u, 'EXPORT_REPORT', null, null, `format=${format}, masked=${mask}` + (status ? `, status=${status}` : ''))
    const text = format === 'json' ? JSON.stringify({ masked: mask, total: rows.length, students: rows }, null, 2)
      : format === 'xml' ? `<?xml version="1.0" encoding="UTF-8"?>\n<report>${rows.map((r) => `<student>${Object.entries(r).map(([k, v]) => `<${k}>${v}</${k}>`).join('')}</student>`).join('')}</report>`
      : [Object.keys(rows[0]).join(','), ...rows.map((r) => Object.values(r).map((v) => `"${v}"`).join(','))].join('\n')
    const type = { csv: 'text/csv', json: 'application/json', xml: 'application/xml' }[format]
    return { blob: new Blob([text], { type }), filename: `registrar_clearance_report.${format}` }
  },
}
