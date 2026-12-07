<template>
  <div class="shell">
    <aside class="side">
      <RouterLink :to="auth.homePath" class="brand"><BrandMark :size="52" glow /><span><strong>e-Clearance</strong><small>DNSC</small></span></RouterLink>
      <nav aria-label="Main">
        <RouterLink v-for="n in nav" :key="n.to" :to="n.to" class="nav" active-class="on" :exact-active-class="n.exact ? 'on' : ''">
          <component :is="n.icon" :size="19" aria-hidden="true" /><span>{{ n.label }}</span>
        </RouterLink>
      </nav>
      <div class="who">
        <span class="avatar">{{ initials(auth.user.username) }}</span>
        <div><strong>{{ displayName }}</strong><small>{{ roleText }}</small></div>
        <button class="out" type="button" aria-label="Sign out" @click="signOut"><LogOut :size="18" /></button>
      </div>
    </aside>

    <header class="top">
      <RouterLink :to="auth.homePath" class="brand"><BrandMark :size="40" /><strong>e-Clearance</strong></RouterLink>
      <button class="out" type="button" aria-label="Sign out" @click="signOut"><LogOut :size="19" /></button>
    </header>

    <main class="main"><slot /></main>

    <nav class="tabs" aria-label="Main">
      <RouterLink v-for="n in nav.slice(0, 6)" :key="n.to" :to="n.to" class="tab" active-class="on" :exact-active-class="n.exact ? 'on' : ''">
        <component :is="n.icon" :size="22" aria-hidden="true" /><span>{{ n.short || n.label }}</span>
      </RouterLink>
    </nav>
  </div>
</template>
<script setup>
import { computed } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import { ShieldCheck, QrCode, LayoutDashboard, ClipboardList, FileDown, ScanLine, FileInput, History, LogOut, Users } from 'lucide-vue-next'
import BrandMark from './BrandMark.vue'
import { useAuth } from '../stores/auth.js'
import { OFFICE_LABELS, initials } from '../utils/format.js'

const auth = useAuth()
const router = useRouter()

const nav = computed(() => {
  const u = auth.user
  if (u.role === 'student') return [
    { to: '/', label: 'My clearance', short: 'Status', icon: ShieldCheck, exact: true },
    { to: '/slip', label: 'Clearance slip', short: 'Slip', icon: QrCode },
  ]
  if (u.role === 'staff') return [
    { to: '/office', label: `${OFFICE_LABELS[u.office_code]} queue`, short: 'Queue', icon: ClipboardList },
    { to: '/verify', label: 'Verify slip', short: 'Verify', icon: ScanLine },
  ]
  return [
    { to: '/admin', label: 'Overview', icon: LayoutDashboard, exact: true },
    { to: '/admin/students', label: 'All students', short: 'Students', icon: Users },
    { to: '/admin/imports', label: 'Imports', icon: FileInput },
    { to: '/admin/audit', label: 'Audit log', short: 'Audit', icon: History },
    { to: '/admin/reports', label: 'Reports', icon: FileDown },
    { to: '/verify', label: 'Verify slip', short: 'Verify', icon: ScanLine },
  ]
})
const displayName = computed(() => auth.user.username)
const roleText = computed(() => ({ student: 'Student', admin: 'Administrator', staff: `${OFFICE_LABELS[auth.user.office_code]} staff` })[auth.user.role])

async function signOut() {
  await auth.logout()
  router.replace('/login')
}
</script>
<style scoped>
.shell { min-height: 100dvh; }
.side { display: none; }
.top { position: sticky; top: 0; z-index: 20; display: flex; align-items: center; justify-content: space-between; padding: calc(10px + env(safe-area-inset-top)) 18px 10px;
  background: rgba(246, 250, 248, .85); backdrop-filter: blur(14px); border-bottom: 1px solid var(--line); }
.brand { display: flex; align-items: center; gap: 10px; text-decoration: none; color: var(--g-950); }
.brand strong { font: 700 1.05rem var(--font-display); }
.out { border: 0; background: var(--line-2); width: 40px; height: 40px; border-radius: 12px; display: grid; place-items: center; cursor: pointer; color: var(--ink-2); }
.tabs { position: fixed; z-index: 30; left: 12px; right: 12px; bottom: calc(10px + env(safe-area-inset-bottom)); display: flex; justify-content: space-around; padding: 6px;
  background: rgba(255, 255, 255, .92); backdrop-filter: blur(18px); border: 1px solid var(--line); border-radius: 22px; box-shadow: var(--shadow-2); }
.tab { flex: 1; display: grid; justify-items: center; gap: 2px; padding: 8px 4px; border-radius: 16px; text-decoration: none; color: var(--muted); font-size: .7rem; font-weight: 600; transition: all .2s var(--ease); }
.tab.on { background: var(--g-100); color: var(--g-800); }

@media (min-width: 900px) {
  .shell { display: grid; grid-template-columns: 268px 1fr; }
  .top, .tabs { display: none; }
  .side { display: flex; flex-direction: column; gap: 28px; position: sticky; top: 0; height: 100dvh; padding: 24px 16px; color: #fff;
    background: radial-gradient(120% 80% at 0% 0%, var(--g-800) 0%, var(--g-950) 70%); }
  .side .brand { color: #fff; padding: 0 8px; }
  .side .brand span { display: grid; line-height: 1.1; } .side .brand small { color: var(--g-300); font-size: .72rem; letter-spacing: .1em; }
  .side nav { display: grid; gap: 4px; }
  .nav { display: flex; align-items: center; gap: 12px; padding: 12px 14px; border-radius: 14px; color: rgba(255, 255, 255, .78); text-decoration: none; font-weight: 600; transition: all .2s var(--ease); }
  .nav:hover { background: rgba(255, 255, 255, .08); color: #fff; }
  .nav.on { background: rgba(255, 255, 255, .14); color: #fff; box-shadow: inset 3px 0 0 var(--g-400); }
  .who { margin-top: auto; display: flex; align-items: center; gap: 10px; padding: 12px; border-radius: 16px; background: rgba(255, 255, 255, .08); }
  .who div { display: grid; min-width: 0; flex: 1; } .who strong { font-size: .88rem; overflow: hidden; text-overflow: ellipsis; } .who small { color: var(--g-300); font-size: .76rem; }
  .avatar { width: 38px; height: 38px; border-radius: 12px; background: var(--g-500); display: grid; place-items: center; font-weight: 700; font-size: .85rem; flex: none; }
  .who .out { background: rgba(255, 255, 255, .12); color: #fff; width: 36px; height: 36px; flex: none; }
}
</style>
