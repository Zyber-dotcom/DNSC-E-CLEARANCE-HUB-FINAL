// @vitest-environment happy-dom
// The real screens drawn from the REAL Hub's answers (no demo data). Needs a running Hub: see hub.contract.test.js.
import { beforeAll, describe, expect, it, vi } from 'vitest'
import { mountAs, until, has, click } from '../test-helpers.js'
import { api } from '../api/index.js'
import { tokenStore } from '../api/http.js'

const env = process.env
const run = env.HUB_URL && env.SEED_ADMIN_PASSWORD && env.SEED_STAFF_PASSWORD && env.SEED_STUDENT_PASSWORD
const pw = (u) => (u === 'admin1' ? env.SEED_ADMIN_PASSWORD : u.startsWith('staff_') ? env.SEED_STAFF_PASSWORD : env.SEED_STUDENT_PASSWORD)
const as = (view, user) => mountAs(view, user, { password: pw(user) })

describe.skipIf(!run)('screens on the real Hub', () => {
  let V
  beforeAll(async () => {
    URL.createObjectURL = vi.fn(() => 'blob:test'); URL.revokeObjectURL = vi.fn()
    V = {
      Login: (await import('../views/LoginView.vue')).default, Student: (await import('../views/StudentHome.vue')).default,
      Slip: (await import('../views/SlipView.vue')).default, Staff: (await import('../views/StaffOffice.vue')).default,
      Verify: (await import('../views/VerifyView.vue')).default, Overview: (await import('../views/AdminOverview.vue')).default,
      Students: (await import('../views/AdminStudents.vue')).default, Imports: (await import('../views/AdminImports.vue')).default,
      Audit: (await import('../views/AdminAudit.vue')).default, Reports: (await import('../views/ReportsView.vue')).default,
    }
  })

  it('sign in: a wrong password shows the Hub\'s own message', async () => {
    tokenStore.clear()
    const w = await mountAs(V.Login, null)
    await w.find('#username').setValue('navarro.mark'); await w.find('#password').setValue('definitely-wrong')
    await w.find('#login-form').trigger('submit')
    await until(w, (x) => x.find('[role=alert]').exists())
    expect(w.find('[role=alert]').text().length).toBeGreaterThan(5)
  })

  it('student on hold sees real reasons, the real deadline and next steps', async () => {
    const w = await as(V.Student, 'santos.rhea')
    await until(w, has('Office checklist'))
    expect(w.find('#overall-message').text()).toContain('still need')
    expect(w.text()).toContain('PHP 1,500.00'); expect(w.text()).toContain('What to do next')
    expect(w.text()).toMatch(/deadline/i); expect(w.text()).toMatch(/working days? left|Due today|Past due|Opens/)
  })

  it('cleared student makes a slip, and staff verify it on screen', async () => {
    const s = await as(V.Slip, 'navarro.mark')
    await until(s, has('Generate my slip')); await click(s, 'Generate my slip')
    await until(s, has('Official digital clearance slip'))
    expect(s.text()).toMatch(/DNSC-[A-Z0-9]{4}-[A-Z0-9]{4}/)
    await until(s, (x) => x.find('img[alt^="QR code"]').exists())
    expect(s.find('img[alt^="QR code"]').attributes('src')).toMatch(/^data:image\/svg\+xml/)
    const token = (await api.slip('2026-29417')).token
    const v = await as(V.Verify, 'staff_library')
    await v.find('#verify-slip-token').setValue(token); await v.find('#verify-slip-form').trigger('submit')
    await until(v, has('Genuine and cleared'))
    expect(v.text()).toContain('2026-29417')
  })

  it('staff queue lists only holds at their office and the panel opens', async () => {
    const w = await as(V.Staff, 'staff_accounting')
    await until(w, (x) => x.findAll('.item').length > 0)
    expect(w.find('#office-title').text()).toBe('Accounting / Cashier')
    expect(w.findAll('.item').length).toBeLessThanOrEqual(15)
    await w.findAll('.item')[0].trigger('click')
    await until(w, has('Sign off'))
    expect(w.text()).toContain('Place hold')
  })

  it('admin screens show real totals, imports, rejects, audit entries and offer reports', async () => {
    const o = await as(V.Overview, 'admin1')
    await until(o, has('Holds by office'))
    expect(o.text()).toContain('40'); expect(o.findAll('.bars li')).toHaveLength(3)
    const s = await as(V.Students, 'admin1')
    await until(s, (x) => x.findAll('tbody tr').length > 0)
    const i = await as(V.Imports, 'admin1')
    await until(i, (x) => x.findAll('#import-history tbody tr').length >= 2)
    await until(i, (x) => x.findAll('#reject-log li').length > 0)
    const a = await as(V.Audit, 'admin1')
    await until(a, (x) => x.findAll('tbody tr').length > 0)
    const r = await as(V.Reports, 'admin1')
    await click(r, 'CSV'); await click(r, 'Download CSV')
    await until(r, () => URL.createObjectURL.mock.calls.length > 0)
    expect(await URL.createObjectURL.mock.calls.at(-1)[0].text()).toMatch(/\d{4}-\*+\d{2}/)
  })
})
