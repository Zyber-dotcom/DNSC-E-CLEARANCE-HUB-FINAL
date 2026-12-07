<template>
  <div class="page wide">
    <div class="page-head reveal"><span class="eyebrow">Security</span><h1>Audit log</h1><p class="muted">Who did what, and when. Everything that changes data is recorded, and so is every time staff look up a student.</p></div>

    <section class="card reveal" style="--i:1" id="audit-log">
      <form class="filters" @submit.prevent="apply" novalidate>
        <div class="field"><label for="a-action">Action</label>
          <select id="a-action" v-model="action" class="input"><option value="">All actions</option><option v-for="a in ACTIONS" :key="a" :value="a">{{ label(a) }}</option></select></div>
        <div class="field"><label for="a-office">Office</label>
          <select id="a-office" v-model="office" class="input"><option value="">Any office</option><option v-for="o in OFFICES" :key="o" :value="o">{{ OFFICE_LABELS[o] }}</option></select></div>
        <div class="field"><label for="a-student">Student number</label>
          <input id="a-student" v-model.trim="student" class="input mono" placeholder="2026-12345" maxlength="10" :aria-invalid="!!filterError" /></div>
        <button class="btn btn-soft" type="submit">Apply</button>
        <p v-if="filterError" class="error-text full" role="alert">{{ filterError }}</p>
      </form>

      <SkeletonBlock v-if="loading" h="320px" />
      <EmptyState v-else-if="error" :icon="CircleAlert" title="Could not load the audit log" :text="error"><button class="btn btn-primary btn-sm" @click="load">Try again</button></EmptyState>
      <EmptyState v-else-if="!items.length" :icon="Inbox" title="No entries" text="Nothing matches these filters yet." />
      <div v-else class="table-wrap"><table class="table">
        <thead><tr><th>When</th><th>Who</th><th>Action</th><th>Student</th><th>Office</th><th>Detail</th></tr></thead>
        <tbody><tr v-for="e in items" :key="e.audit_id">
          <td class="muted nowrap">{{ fmtDateTime(e.created_at) }}</td>
          <td class="mono">{{ e.username || '(unknown)' }}</td>
          <td><span class="chip" :class="tone(e.action)">{{ label(e.action) }}</span></td>
          <td class="mono">{{ e.student_id || '-' }}</td>
          <td>{{ e.office_code ? OFFICE_LABELS[e.office_code] : '-' }}</td>
          <td class="detail">{{ e.detail || '' }}</td>
        </tr></tbody>
      </table></div>
      <Pagination :page="page" :size="SIZE" :total="total" :busy="loading" @page="go" />
    </section>
  </div>
</template>
<script setup>
import { onMounted, ref } from 'vue'
import { CircleAlert, Inbox } from 'lucide-vue-next'
import Pagination from '../components/Pagination.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/index.js'
import { OFFICES, OFFICE_LABELS, STUDENT_ID_RE, fmtDateTime } from '../utils/format.js'

const SIZE = 20
const ACTIONS = ['LOGIN_OK', 'LOGIN_FAILED', 'LOGOUT', 'VIEW_CLEARANCE', 'SIGNOFF', 'HOLD_PLACED', 'ISSUE_SLIP', 'VERIFY_SLIP', 'EXPORT_REPORT']
const LABELS = { LOGIN_OK: 'Signed in', LOGIN_FAILED: 'Failed sign-in', LOGOUT: 'Signed out', VIEW_CLEARANCE: 'Looked up student', SIGNOFF: 'Sign-off', HOLD_PLACED: 'Hold placed',
  ISSUE_SLIP: 'Slip issued', VERIFY_SLIP: 'Slip checked', EXPORT_REPORT: 'Report exported' }
const label = (a) => LABELS[a] || a
const tone = (a) => (['HOLD_PLACED', 'LOGIN_FAILED'].includes(a) ? 'chip-hold' : ['SIGNOFF', 'ISSUE_SLIP'].includes(a) ? 'chip-ok' : ['EXPORT_REPORT'].includes(a) ? 'chip-warn' : '')

const items = ref([]), total = ref(0), page = ref(1), loading = ref(true), error = ref('')
const action = ref(''), office = ref(''), student = ref(''), filterError = ref('')
let applied = { action: '', office_code: '', student_id: '' }

async function load() {
  loading.value = true; error.value = ''
  try { const r = await api.audit({ ...applied, page: page.value, size: SIZE }); items.value = r.items; total.value = r.total } catch (e) { error.value = e.message } finally { loading.value = false }
}
function apply() {
  filterError.value = ''
  if (student.value && !STUDENT_ID_RE.test(student.value)) { filterError.value = 'Student number must look like 2026-12345.'; return }
  applied = { action: action.value, office_code: office.value, student_id: student.value }
  page.value = 1; load()
}
const go = (p) => { page.value = p; load() }
onMounted(load)
</script>
<style scoped>
.wide { max-width: 1160px; }
.filters { display: grid; gap: 12px; padding: 16px; border-bottom: 1px solid var(--line-2); align-items: end; } .full { grid-column: 1 / -1; }
@media (min-width: 800px) { .filters { grid-template-columns: 1.2fr 1.2fr 1fr auto; } }
select.input { appearance: auto; } .nowrap { white-space: nowrap; } .detail { overflow-wrap: anywhere; min-width: 200px; }
</style>
