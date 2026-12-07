import { createRouter, createWebHashHistory } from 'vue-router'
import { useAuth } from '../stores/auth.js'

// Who may open what. The API enforces the same rules; these only keep people off pages that would just show "forbidden".
const routes = [
  { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { public: true } },
  { path: '/', name: 'student', component: () => import('../views/StudentHome.vue'), meta: { roles: ['student'] } },
  { path: '/slip', name: 'slip', component: () => import('../views/SlipView.vue'), meta: { roles: ['student'] } },
  { path: '/office', name: 'office', component: () => import('../views/StaffOffice.vue'), meta: { roles: ['staff'] } },
  { path: '/verify', name: 'verify', component: () => import('../views/VerifyView.vue'), meta: { roles: ['staff', 'admin'] } },
  { path: '/admin', name: 'admin', component: () => import('../views/AdminOverview.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/students', name: 'students', component: () => import('../views/AdminStudents.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/deadlines', name: 'deadlines', component: () => import('../views/DeadlinesView.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/imports', name: 'imports', component: () => import('../views/AdminImports.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/audit', name: 'audit', component: () => import('../views/AdminAudit.vue'), meta: { roles: ['admin'] } },
  { path: '/admin/reports', name: 'reports', component: () => import('../views/ReportsView.vue'), meta: { roles: ['admin'] } },
  { path: '/:rest(.*)*', name: 'notfound', component: () => import('../views/NotFound.vue'), meta: { public: true } },
]

const router = createRouter({ history: createWebHashHistory(), routes, scrollBehavior: () => ({ top: 0 }) })

router.beforeEach((to) => {
  const auth = useAuth()
  if (to.meta.public) return to.name === 'login' && auth.isAuthed ? auth.homePath : true
  if (!auth.isAuthed) return { name: 'login', query: { next: to.fullPath } }
  if (to.meta.roles && !to.meta.roles.includes(auth.role)) return auth.homePath
  return true
})

export default router
