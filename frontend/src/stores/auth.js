import { defineStore } from 'pinia'
import { api, tokenStore } from '../api/index.js'

export const useAuth = defineStore('auth', {
  state: () => ({ session: tokenStore.getSession() }),
  getters: {
    user: (s) => s.session?.user || null,
    isAuthed: (s) => !!s.session && !!tokenStore.get(),
    role: (s) => s.session?.user?.role,
    office: (s) => s.session?.user?.office_code,
    studentId: (s) => s.session?.user?.student_id,
    homePath() {
      if (this.role === 'student') return '/'
      if (this.role === 'staff') return '/office'
      if (this.role === 'admin') return '/admin'
      return '/login'
    },
  },
  actions: {
    async login(username, password) {
      const res = await api.login(username, password)
      tokenStore.set(res.token)
      this.session = { user: res.user, expires_at: res.expires_at }
      tokenStore.setSession(this.session)
    },
    async logout() {
      try { await api.logout() } catch { /* the session is being dropped anyway */ }
      this.clear()
    },
    clear() {
      tokenStore.clear()
      this.session = null
    },
  },
})
