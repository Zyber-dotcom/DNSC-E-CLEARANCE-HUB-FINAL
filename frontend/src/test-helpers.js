// Shared by the screen tests (demo data) and the real-server screen tests.
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createRouter, createMemoryHistory } from 'vue-router'
import { useAuth } from './stores/auth.js'

const blank = { template: '<div />' }
export async function mountAs(component, username, { password = 'demo', props = {} } = {}) {
  const pinia = createPinia()
  setActivePinia(pinia)
  if (username) await useAuth().login(username, password)
  const router = createRouter({ history: createMemoryHistory(), routes: [{ path: '/:p(.*)*', component: blank }] })
  router.push('/')
  await router.isReady()
  return mount(component, { props, global: { plugins: [pinia, router] }, attachTo: document.body })
}
export async function until(w, test, ms = 8000) {
  const end = Date.now() + ms
  while (Date.now() < end) {
    await flushPromises()
    if (test(w)) return
    await new Promise((r) => setTimeout(r, 40))
  }
  throw new Error('timed out waiting. The page says: ' + w.text().slice(0, 400))
}
export const has = (t) => (w) => w.text().includes(t)
export const click = async (w, text, sel = 'button') => { await w.findAll(sel).find((b) => b.text().includes(text)).trigger('click'); await flushPromises() }
