<template>
  <div class="page wide">
    <div class="page-head reveal"><span class="eyebrow">Administrator</span><h1>All students</h1><p class="muted">Open a student to see every office. This view is read only.</p></div>
    <div class="layout">
      <section class="card reveal" style="--i:1" id="admin-table">
        <div class="tools">
          <div class="field"><label for="f-status">Status</label>
            <select id="f-status" v-model="status" class="input"><option value="">All students</option><option value="HOLD">On hold</option><option value="CLEARED">Cleared</option></select></div>
          <div class="field"><label for="f-office">Hold at</label>
            <select id="f-office" v-model="holdOffice" class="input"><option value="">Any office</option><option v-for="o in OFFICES" :key="o" :value="o">{{ OFFICE_LABELS[o] }}</option></select></div>
        </div>
        <div v-if="loading" class="pad"><SkeletonBlock h="300px" /></div>
        <EmptyState v-else-if="error" :icon="CircleAlert" title="Could not load students" :text="error"><button class="btn btn-primary btn-sm" @click="load">Try again</button></EmptyState>
        <EmptyState v-else-if="!items.length" :icon="Search" title="No students match" text="Change the filters to see more." />
        <div v-else class="table-wrap"><table class="table">
          <thead><tr><th>Student</th><th>Program</th><th>Status</th><th>Holds at</th></tr></thead>
          <tbody><tr v-for="r in items" :key="r.student_id" class="click" tabindex="0" :class="{ sel: detail?.student_id === r.student_id }" @click="open(r.student_id)" @keydown.enter="open(r.student_id)">
            <td><b>{{ displayName(r.name) }}</b><div class="mono muted">{{ r.student_id }}</div></td>
            <td>{{ r.program_code }} · Y{{ r.year_level }}</td>
            <td><StatusBadge :status="r.overall_status" /></td>
            <td><span v-if="!r.holds.length" class="muted">-</span><span v-for="h in r.holds" :key="h.office_code" class="chip chip-hold tag">{{ h.office_name }}</span></td>
          </tr></tbody>
        </table></div>
        <Pagination :page="page" :size="SIZE" :total="total" :busy="loading" @page="go" />
      </section>

      <SidePanel :open="!!detail" idle-title="Select a student" idle-text="Click a row to see every office." @close="detail = null">
        <SkeletonBlock v-if="opening" h="260px" />
        <StudentPanel v-else-if="detail" :clearance="detail" />
      </SidePanel>
    </div>
  </div>
</template>
<script setup>
import { onMounted, ref, watch } from 'vue'
import { CircleAlert, Search } from 'lucide-vue-next'
import StatusBadge from '../components/StatusBadge.vue'
import SidePanel from '../components/SidePanel.vue'
import StudentPanel from '../components/StudentPanel.vue'
import Pagination from '../components/Pagination.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/index.js'
import { useToast } from '../stores/toast.js'
import { OFFICES, OFFICE_LABELS, displayName } from '../utils/format.js'

const SIZE = 15
const toast = useToast()
const items = ref([]), total = ref(0), page = ref(1), status = ref(''), holdOffice = ref('')
const loading = ref(true), error = ref(''), detail = ref(null), opening = ref(false)

async function load() {
  loading.value = true; error.value = ''
  try { const r = await api.clearanceList({ status: status.value, hold_office: holdOffice.value, page: page.value, size: SIZE }); items.value = r.items; total.value = r.total }
  catch (e) { error.value = e.message } finally { loading.value = false }
}
const go = (p) => { page.value = p; load() }
watch([status, holdOffice], () => { page.value = 1; detail.value = null; load() })
async function open(sid) {
  opening.value = true; detail.value = { student_id: sid, offices: [] }
  try { detail.value = await api.clearance(sid) } catch (e) { toast.fail(e.message); detail.value = null } finally { opening.value = false }
}
onMounted(load)
</script>
<style scoped>
.wide { max-width: 1240px; } .layout { display: grid; gap: 18px; align-items: start; } @media (min-width: 1000px) { .layout { grid-template-columns: minmax(0, 1fr) 420px; } }
.tools { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; padding: 16px; border-bottom: 1px solid var(--line-2); } .pad { padding: 16px; }
select.input { appearance: auto; }
tr.click { cursor: pointer; } tr.click:hover, tr.sel { background: var(--g-50); } .tag { margin: 0 6px 4px 0; }
</style>
