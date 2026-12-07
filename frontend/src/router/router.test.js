import { describe, it, expect, beforeEach } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import router from './index.js'
import { useAuth } from '../stores/auth.js'
import { tokenStore } from '../api/http.js'

async function go(path, username) {
  tokenStore.clear()
  setActivePinia(createPinia())
  if (username) await useAuth().login(username, 'demo')
  await router.replace('/login'); await router.push(path).catch(() => {})
  return router.currentRoute.value.path
}
beforeEach(() => tokenStore.clear())

describe('who may open which page', () => {
  it('a visitor who is not signed in is sent to the sign-in page', async () => {
    expect(await go('/admin', null)).toBe('/login'); expect(await go('/slip', null)).toBe('/login'); expect(await go('/office', null)).toBe('/login')
  })
  it('each role lands on its own home and cannot open the others', async () => {
    expect(await go('/admin', 'navarro.mark')).toBe('/')
    expect(await go('/office', 'navarro.mark')).toBe('/')
    expect(await go('/slip', 'staff_library')).toBe('/office')
    expect(await go('/admin/audit', 'staff_library')).toBe('/office')
    expect(await go('/admin/reports', 'staff_library')).toBe('/office')
    expect(await go('/office', 'admin1')).toBe('/admin')
    expect(await go('/verify', 'navarro.mark')).toBe('/')
  })
  it('staff and admins may verify slips; admins reach every admin page', async () => {
    expect(await go('/verify', 'staff_affairs')).toBe('/verify'); expect(await go('/verify', 'admin1')).toBe('/verify')
    for (const p of ['/admin', '/admin/students', '/admin/imports', '/admin/audit', '/admin/reports']) expect(await go(p, 'admin1')).toBe(p)
  })
  it('a signed-in person who opens the sign-in page is sent home', async () => {
    expect(await go('/login', 'staff_accounting')).toBe('/office')
  })
})
