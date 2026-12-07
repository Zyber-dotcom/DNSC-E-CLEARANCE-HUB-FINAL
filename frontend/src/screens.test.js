// Screen tests: every screen mounted against the demo copy of the API (same shapes and permission rules as the real Hub).
// The same screens are checked against the REAL Hub by the contract tests (npm run test:contract).
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { mountAs, until, has, click } from './test-helpers.js'
import { useAuth } from './stores/auth.js'
import { api } from './api/index.js'
import { tokenStore } from './api/http.js'

import LoginView from './views/LoginView.vue'
import StudentHome from './views/StudentHome.vue'
import SlipView from './views/SlipView.vue'
import StaffOffice from './views/StaffOffice.vue'
import VerifyView from './views/VerifyView.vue'
import AdminOverview from './views/AdminOverview.vue'
import AdminStudents from './views/AdminStudents.vue'
import AdminImports from './views/AdminImports.vue'
import AdminAudit from './views/AdminAudit.vue'
import ReportsView from './views/ReportsView.vue'

beforeEach(async () => { (await import('./api/mock.js')).resetMock(); tokenStore.clear(); URL.createObjectURL = vi.fn(() => 'blob:test'); URL.revokeObjectURL = vi.fn() })

describe('sign in', () => {
  it('shows the demo roles and refuses a wrong username', async () => {
    const w = await mountAs(LoginView, null)
    expect(w.text()).toContain('Welcome back'); expect(w.text()).toContain('Student Affairs')
    await w.find('#username').setValue('nobody.here'); await w.find('#password').setValue('x')
    await w.find('#login-form').trigger('submit')
    await until(w, has('Wrong username or password'))
  })
})

describe('student', () => {
  it('on hold: ring, checklist with reasons, what to do next', async () => {
    const w = await mountAs(StudentHome, 'santos.rhea')
    await until(w, has('Office checklist'))
    expect(w.text()).toContain('2 offices still need your attention.')
    expect(w.find('[role=img]').attributes('aria-label')).toBe('1 of 3 offices cleared')
    expect(w.text()).toContain('unpaid balance of PHP 1,500.00')
    expect(w.text()).toContain('What to do next'); expect(w.text()).toContain('Cashier')
    expect(w.text()).toContain('Wednesday, December 9, 2026'); expect(w.text()).toContain('8 working days left')
    expect(w.text()).toContain('Weekend or holiday')  // legend item for holidays
    expect(w.text()).not.toContain('Get my slip')
  })
  it('fully cleared: told so, with a link to the slip', async () => {
    const w = await mountAs(StudentHome, 'navarro.mark')
    await until(w, has("You're fully cleared."))
    expect(w.text()).toContain('Get my slip'); expect(w.text()).not.toContain('What to do next')
  })
  it('on leave (LOA): the registrar status is shown', async () => {
    const w = await mountAs(StudentHome, 'morales.ana')
    await until(w, has('Office checklist'))
    expect(w.text()).toContain('On leave of absence (LOA)')
  })
  it('slip is locked while on hold, and can be made when cleared', async () => {
    expect((await (async () => { const w = await mountAs(SlipView, 'santos.rhea'); await until(w, has('Your slip is locked')); return w })()).text()).toContain('2 offices are still on hold')
    const w = await mountAs(SlipView, 'navarro.mark')
    await until(w, has('Generate my slip'))
    await click(w, 'Generate my slip')
    await until(w, has('Official digital clearance slip'))
    expect(w.text()).toMatch(/DNSC-[0-9A-F]{4}-[0-9A-F]{4}/); expect(w.text()).toContain('2026-***17'); expect(w.text()).toContain('Mark D. Navarro')
    expect(w.text()).toContain('Print slip'); expect(w.text()).toContain('Copy token')
    await until(w, (x) => x.find('img[alt^="QR code"]').exists())
  })
})

describe('office staff', () => {
  it('lists the holds at their office, pages them, and searches', async () => {
    const w = await mountAs(StaffOffice, 'staff_accounting')
    await until(w, (x) => x.findAll('.item').length > 0)
    expect(w.find('#office-title').text()).toBe('Accounting / Cashier')
    expect(w.text()).toContain('21 on hold'); expect(w.findAll('.item')).toHaveLength(15); expect(w.text()).toContain('1-15 of 21')
    await w.find('.search input').setValue('santos')
    await until(w, (x) => x.findAll('.item').length === 1)
    expect(w.text()).toContain('Rhea D. Santos'); expect(w.text()).toContain('unpaid balance of PHP 1,500.00')
  })
  it('opens a student, asks to confirm, and signs off', async () => {
    const w = await mountAs(StaffOffice, 'staff_accounting')
    await until(w, (x) => x.findAll('.item').length > 0)
    await w.findAll('.item')[0].trigger('click')
    await until(w, has('Sign off'))
    expect(w.text()).toContain('Accounting / Cashier')
    await click(w, 'Sign off')
    expect(w.text()).toContain('Sign off this student?')
    await click(w, 'Confirm sign-off')
    await until(w, has('20 on hold'))
  })
  it('a hold needs a reason, and says what will happen before it is placed', async () => {
    const w = await mountAs(StaffOffice, 'staff_affairs')
    await w.find('#lookup-id').setValue('2026-29417')
    await w.find('#lookup-form').trigger('submit')
    await until(w, has('Place hold'))
    await click(w, 'Place hold')
    expect(w.text()).toContain('Write a short reason')
    await w.find('#why').setValue('  Projector   not returned ')
    await click(w, 'Place hold')
    expect(w.text()).toContain('Place a hold?'); expect(w.text()).toContain('"Projector not returned"')
    await click(w, 'Confirm hold')
    await until(w, (x) => x.text().includes('1 on hold'))
    expect(w.text()).toContain('Mark D. Navarro')
  })
  it('lookup refuses anything that is not a student number', async () => {
    const w = await mountAs(StaffOffice, 'staff_library')
    await w.find('#lookup-id').setValue("2026-1' OR 1=1"); await w.find('#lookup-form').trigger('submit')
    expect(w.text()).toContain('Type a student number like 2026-12345.')
  })
})

describe('verify a slip', () => {
  async function slipFor(student) { await useAuth().login(student, 'demo'); return (await api.slip(await api.me().then((u) => u.student_id))).token }
  it('accepts a genuine slip, then reports a hold placed afterwards', async () => {
    setActivePinia(createPinia())
    const token = await slipFor('navarro.mark')
    const w = await mountAs(VerifyView, 'staff_library')
    await w.find('#verify-slip-token').setValue(token); await w.find('#verify-slip-form').trigger('submit')
    await until(w, has('Genuine and cleared'))
    expect(w.text()).toContain('Mark D. Navarro'); expect(w.text()).toContain('2026-29417'); expect(w.text()).toContain('Student Affairs')
    await useAuth().login('staff_affairs', 'demo')
    await api.decide({ sid: '2026-29417', office: 'STUDENT_AFFAIRS', status: 'HOLD', reason: 'Late equipment' })
    await w.find('#verify-slip-form').trigger('submit')
    await until(w, has('No longer valid'))
  })
  it('refuses text that is not a token, and a forged token', async () => {
    const w = await mountAs(VerifyView, 'admin1')
    await w.find('#verify-slip-token').setValue('DNSC-ABCD-EFGH'); await w.find('#verify-slip-form').trigger('submit')
    expect(w.text()).toContain('does not look like a slip token')
    await w.find('#verify-slip-token').setValue('A'.repeat(40) + '.' + 'f'.repeat(64)); await w.find('#verify-slip-form').trigger('submit')
    await until(w, has('Not a genuine slip'))
  })
})

describe('admin', () => {
  it('overview: counts and a bar for each of the three offices', async () => {
    const w = await mountAs(AdminOverview, 'admin1')
    await until(w, has('Holds by office'))
    expect(w.text()).toContain('28%'); expect(w.text()).toContain('11 of 40 students'); expect(w.findAll('.bars li')).toHaveLength(3)
    expect(w.text()).toContain('Read-only oversight')
  })
  it('students: filters, paging and a read-only panel', async () => {
    const w = await mountAs(AdminStudents, 'admin1')
    await until(w, (x) => x.findAll('tbody tr').length === 15)
    await w.find('#f-status').setValue('CLEARED')
    await until(w, (x) => x.findAll('tbody tr').length === 11)
    await w.findAll('tbody tr')[0].trigger('click')
    await until(w, has('Read only'))
    expect(w.text()).not.toContain('Sign off')
  })
  it('imports: history, rejected records with their reason codes, filter by batch', async () => {
    const w = await mountAs(AdminImports, 'admin1')
    await until(w, (x) => x.findAll('#import-history tbody tr').length === 2)
    await until(w, (x) => x.findAll('#reject-log li').length === 6)
    expect(w.text()).toMatch(/[A-Z_]{6,}/)
    await w.findAll('#import-history tbody tr')[0].trigger('click')
    await until(w, (x) => x.findAll('#reject-log li').length < 6)
  })
  it('audit log: shows what happened and filters by action', async () => {
    await mountAs(StudentHome, 'santos.rhea')
    const w = await mountAs(AdminAudit, 'admin1')
    await until(w, (x) => x.findAll('tbody tr').length > 0)
    expect(w.text()).toContain('Signed in')
    await w.find('#a-student').setValue('bad number'); await w.find('form').trigger('submit')
    expect(w.text()).toContain('Student number must look like')
  })
  it('reports: choose a format and download it with masked numbers', async () => {
    const w = await mountAs(ReportsView, 'admin1')
    await click(w, 'JSON')
    expect(w.text()).toContain('Download JSON')
    await click(w, 'Download JSON')
    await until(w, () => URL.createObjectURL.mock.calls.length === 1)
    const blob = URL.createObjectURL.mock.calls[0][0]
    expect(JSON.parse(await blob.text()).students[0].student_id).toMatch(/^\d{4}-\*+\d{2}$/)
  })
})
