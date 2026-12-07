// Runs the UI's real API layer (src/api) against a running Hub and checks every answer has the shape the screens read.
//   HUB_URL=http://127.0.0.1:5000 SEED_ADMIN_PASSWORD=... SEED_STAFF_PASSWORD=... SEED_STUDENT_PASSWORD=... npm run test:contract
// Add HUB_WRITE_TESTS=1 to also test sign-off and hold (they change data, so use a practice database).
import { beforeAll, describe, expect, it } from 'vitest'

const URL_ = process.env.HUB_URL
const env = process.env
const run = URL_ && env.SEED_ADMIN_PASSWORD && env.SEED_STAFF_PASSWORD && env.SEED_STUDENT_PASSWORD
const WRITE = env.HUB_WRITE_TESTS === '1'

// The API layer expects a browser: give it sessionStorage and make relative /api addresses point at the Hub.
const store = new Map()
globalThis.sessionStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, String(v)), removeItem: (k) => store.delete(k) }
const realFetch = globalThis.fetch
if (run) globalThis.fetch = (u, o) => realFetch(String(u).startsWith('/') ? URL_ + u : u, o)

const CLEARED_STUDENT = { user: 'navarro.mark', id: '2026-29417' }
const HOLD_STUDENT = { user: 'santos.rhea', id: '2024-46072' }
const OFFICE_CODES = ['LIBRARY', 'ACCOUNTING', 'STUDENT_AFFAIRS']

let api, ApiFail, tokenStore
async function as(username) {
  const pw = username === 'admin1' ? env.SEED_ADMIN_PASSWORD : username.startsWith('staff_') ? env.SEED_STAFF_PASSWORD : env.SEED_STUDENT_PASSWORD
  tokenStore.clear()
  const res = await api.login(username, pw)
  tokenStore.set(res.token)
  return res
}
const failure = async (p) => { try { await p } catch (e) { return e } throw new Error('expected the call to fail') }

describe.skipIf(!run)('Hub API contract', () => {
  beforeAll(async () => { ({ api, ApiFail, tokenStore } = await import('../api/index.js')) })

  it('login returns the token, expiry and user the shell needs', async () => {
    const res = await as(CLEARED_STUDENT.user)
    expect(typeof res.token).toBe('string')
    expect(new Date(res.expires_at).getTime()).toBeGreaterThan(Date.now())
    expect(res.user).toMatchObject({ username: CLEARED_STUDENT.user, role: 'student', student_id: CLEARED_STUDENT.id })
    const staff = (await as('staff_library')).user
    expect(staff).toMatchObject({ role: 'staff', office_code: 'LIBRARY' })
    expect((await as('admin1')).user.role).toBe('admin')
  })

  it('a wrong password is refused with the code and message the login page shows', async () => {
    const e = await failure(api.login('navarro.mark', 'not-the-password'))
    expect(e).toBeInstanceOf(ApiFail)
    expect([e.status, e.code]).toEqual([401, 'INVALID_CREDENTIALS'])
    expect(e.message.length).toBeGreaterThan(5)
  })

  it('a student sees their own clearance with three offices', async () => {
    await as(HOLD_STUDENT.user)
    const c = await api.clearance(HOLD_STUDENT.id)
    expect(c).toMatchObject({ student_id: HOLD_STUDENT.id, overall_status: 'HOLD' })
    for (const k of ['name', 'program_code', 'year_level', 'registrar_status']) expect(c[k]).toBeTruthy()
    expect(c.offices.map((o) => o.office_code)).toEqual(OFFICE_CODES)
    for (const o of c.offices) {
      expect(Object.keys(o)).toEqual(expect.arrayContaining(['office_name', 'status', 'reason', 'has_record', 'source', 'updated_at']))
      expect(['CLEARED', 'HOLD']).toContain(o.status)
    }
    expect(c.holds.length).toBeGreaterThan(0)
    expect(c.holds[0]).toHaveProperty('reason')
  })

  it('a student cannot see another student or the staff and admin data', async () => {
    await as(HOLD_STUDENT.user)
    expect((await failure(api.clearance(CLEARED_STUDENT.id))).status).toBe(403)
    expect((await failure(api.clearanceList({ page: 1, size: 5 }))).status).toBe(403)
    expect((await failure(api.summary())).status).toBe(403)
    expect((await failure(api.audit({}))).status).toBe(403)
    expect((await failure(api.report({ format: 'csv' }))).status).toBe(403)
  })

  it('the deadline has every field the deadline card reads', async () => {
    await as(CLEARED_STUDENT.user)
    const d = await api.deadline()
    for (const k of ['label', 'start_date', 'deadline_date', 'status', 'today', 'note']) expect(d[k]).toBeTruthy()
    expect(['NOT_STARTED', 'OPEN', 'DUE_TODAY', 'PAST_DUE']).toContain(d.status)
    expect(Array.isArray(d.skipped_holidays)).toBe(true)
    expect(Array.isArray(d.warnings)).toBe(true)
    for (const h of d.skipped_holidays) expect(h).toMatchObject({ date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/), name: expect.any(String) })
    expect(Array.isArray(d.holidays)).toBe(true)
    for (const h of d.holidays) expect(h).toMatchObject({ date: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/), name: expect.any(String), kind: expect.any(String) })
    for (let i = 1; i < d.holidays.length; i++) expect(d.holidays[i].date).toBeGreaterThan(d.holidays[i - 1].date)
  })

  it('a cleared student gets a slip, staff verify it, and a forged token is refused', async () => {
    await as(CLEARED_STUDENT.user)
    const slip = await api.slip(CLEARED_STUDENT.id)
    expect(slip).toMatchObject({ student_id: CLEARED_STUDENT.id, overall_status: 'CLEARED' })
    expect(slip.short_code).toMatch(/^DNSC-[A-Z0-9]{4}-[A-Z0-9]{4}$/)
    expect(slip.qr_svg).toMatch(/<svg/)
    expect(slip.token).toMatch(/^[A-Za-z0-9_-]{20,400}\.[0-9a-f]{64}$/) // the same shape the verify screen checks before sending
    expect((await failure(api.verifySlip(slip.token))).status).toBe(403) // students cannot verify
    await as('staff_library')
    const v = await api.verifySlip(slip.token)
    expect(v).toMatchObject({ valid: true, status: 'VALID', student_id: CLEARED_STUDENT.id, short_code: slip.short_code })
    expect(v.offices.map((o) => o.office_code)).toEqual(OFFICE_CODES)
    const forged = slip.token.slice(0, -4) + (slip.token.endsWith('0000') ? '1111' : '0000')
    const e = await failure(api.verifySlip(forged))
    expect([e.status, e.code]).toEqual([400, 'INVALID_SLIP'])
  })

  it('a student on hold cannot get a slip', async () => {
    await as(HOLD_STUDENT.user)
    const e = await failure(api.slip(HOLD_STUDENT.id))
    expect(e.status).toBeGreaterThanOrEqual(400)
    expect(e.code).toBe('NOT_CLEARED')
  })

  it('staff list only their own office and see other offices as private', async () => {
    await as('staff_accounting')
    const res = await api.clearanceList({ hold_office: 'ACCOUNTING', page: 1, size: 50 })
    expect(res.total).toBeGreaterThan(0)
    expect(res.items.length).toBe(Math.min(50, res.total))
    for (const k of ['student_id', 'name', 'program_code', 'year_level', 'registrar_status', 'overall_status', 'holds']) expect(res.items[0]).toHaveProperty(k)
    expect(res.items.every((i) => i.holds.some((h) => h.office_code === 'ACCOUNTING'))).toBe(true)
    expect((await failure(api.clearanceList({ hold_office: 'LIBRARY' }))).status).toBe(403)
    expect((await failure(api.clearanceList({}))).status).toBe(403)
    const one = await api.clearance(res.items[0].student_id)
    for (const o of one.offices) if (o.office_code !== 'ACCOUNTING' && o.reason) expect(o.reason).toMatch(/held by/i)
  })

  it('admins can read everything and cannot sign off or hold', async () => {
    await as('admin1')
    const all = await api.clearanceList({ page: 1, size: 10 })
    expect(all.total).toBe(40)
    expect(all.items).toHaveLength(10)
    const filtered = await api.clearanceList({ status: 'CLEARED', page: 1, size: 50 })
    expect(filtered.items.every((i) => i.overall_status === 'CLEARED')).toBe(true)
    expect((await failure(api.decide({ sid: HOLD_STUDENT.id, office: 'LIBRARY', status: 'HOLD', reason: 'x' }))).status).toBe(403)
    expect((await failure(api.decide({ sid: HOLD_STUDENT.id, office: 'LIBRARY', status: 'CLEARED' }))).status).toBe(403)
  })

  it('the admin summary, imports, rejects and audit log have the fields the screens read', async () => {
    await as('admin1')
    const s = await api.summary()
    expect(s.students).toBe(40)
    expect(s.cleared + s.hold).toBe(s.students)
    expect(Object.keys(s.holds_by_office).sort()).toEqual([...OFFICE_CODES].sort())
    const imp = await api.imports({ page: 1, size: 10 })
    expect(imp.items.length).toBeGreaterThan(0)
    for (const k of ['batch_id', 'source', 'file_name', 'total_records', 'accepted_count', 'rejected_count', 'imported_at']) expect(imp.items[0]).toHaveProperty(k)
    expect((await api.imports({ source: 'LIBRARY' })).items.every((i) => i.source === 'LIBRARY')).toBe(true)
    const rej = await api.rejects({ page: 1, size: 50 })
    expect(rej.total).toBeGreaterThan(0)
    for (const k of ['reject_id', 'batch_id', 'row_ref', 'reason', 'logged_at']) expect(rej.items[0]).toHaveProperty(k)
    const one = await api.rejects({ batch_id: rej.items[0].batch_id })
    expect(one.items.every((r) => r.batch_id === rej.items[0].batch_id)).toBe(true)
    const log = await api.audit({ page: 1, size: 5 })
    for (const k of ['audit_id', 'username', 'action', 'created_at']) expect(log.items[0]).toHaveProperty(k)
    expect((await api.audit({ action: 'LOGIN_OK', size: 5 })).items.every((a) => a.action === 'LOGIN_OK')).toBe(true)
  })

  it('reports download in all three formats with masked numbers', async () => {
    await as('admin1')
    for (const format of ['csv', 'json', 'xml']) {
      const { blob, filename } = await api.report({ format, masked: 'true' })
      expect(filename).toMatch(new RegExp(`\\.${format}$`))
      const text = await blob.text()
      expect(text.length).toBeGreaterThan(200)
      expect(text).toMatch(/\d{4}-\*+\d{2}/)
      expect(text).not.toContain(CLEARED_STUDENT.id)
    }
    const hold = await (await api.report({ format: 'json', status: 'HOLD', masked: 'false' })).blob.text()
    expect(hold).toContain(HOLD_STUDENT.id)
    expect(hold).not.toContain(CLEARED_STUDENT.id)
  })

  it.skipIf(!WRITE)('staff can place a hold and sign off, and the student sees it', async () => {
    await as('staff_affairs')
    const placed = await api.decide({ sid: CLEARED_STUDENT.id, office: 'STUDENT_AFFAIRS', status: 'HOLD', reason: '  Projector   not returned ' })
    const mine = placed.offices.find((o) => o.office_code === 'STUDENT_AFFAIRS')
    expect([mine.status, mine.reason, mine.source]).toEqual(['HOLD', 'Projector not returned', 'MANUAL'])
    expect(placed.overall_status).toBe('HOLD')
    expect((await failure(api.decide({ sid: CLEARED_STUDENT.id, office: 'STUDENT_AFFAIRS', status: 'HOLD', reason: '' }))).status).toBe(400)
    expect((await failure(api.decide({ sid: CLEARED_STUDENT.id, office: 'LIBRARY', status: 'CLEARED' }))).status).toBe(403)
    await as(CLEARED_STUDENT.user)
    expect((await api.clearance(CLEARED_STUDENT.id)).overall_status).toBe('HOLD')
    await as('staff_affairs')
    const back = await api.decide({ sid: CLEARED_STUDENT.id, office: 'STUDENT_AFFAIRS', status: 'CLEARED' })
    expect(back.overall_status).toBe('CLEARED')
  })

  it('a made-up token is refused and the unauthenticated call is rejected', async () => {
    tokenStore.clear()
    const e = await failure(api.summary())
    expect(e.status).toBe(401)
    store.set('hub_token', 'abc.def')
    expect((await failure(api.summary())).status).toBe(401)
  })
})
