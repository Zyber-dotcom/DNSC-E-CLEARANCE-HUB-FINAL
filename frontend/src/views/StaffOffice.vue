<template>
  <div class="page wide">
    <div class="page-head reveal">
      <span class="eyebrow">Office queue</span>
      <h1 id="office-title">{{ officeName }}</h1>
      <p class="muted">Students on hold at your office. You see the reason for your own office only; other offices keep their details private.</p>
    </div>

    <DeadlineCard :d="deadline" class="reveal deadline" style="--i:1" />

    <div class="layout">
      <div class="stack">
        <section class="card card-pad reveal" style="--i:2">
          <h3>Look up any student</h3>
          <form class="lookup" id="lookup-form" @submit.prevent="lookupStudent" novalidate>
            <div class="field grow"><label for="lookup-id" class="sr-only">Student number</label>
              <input id="lookup-id" v-model.trim="lookupId" class="input mono" placeholder="2026-12345" maxlength="10" inputmode="numeric" autocomplete="off" :aria-invalid="!!lookupError" /></div>
            <button class="btn btn-soft" type="submit" :disabled="looking"><span v-if="looking" class="spinner"></span><Search v-else :size="17" />Look up</button>
          </form>
          <p v-if="lookupError" class="error-text" role="alert">{{ lookupError }}</p>
        </section>

        <section class="list card reveal" style="--i:3">
          <div class="tools">
            <div class="row between wrap"><h3>On hold at {{ officeName }}</h3><span class="chip chip-hold">{{ total }} on hold</span></div>
            <label class="search"><Search :size="18" aria-hidden="true" /><span class="sr-only">Search the list</span>
              <input v-model.trim="q" class="input" placeholder="Search this list by name or number" maxlength="40" /></label>
          </div>

          <div v-if="loading" class="rows"><div v-for="n in 6" :key="n" class="rowsk"><SkeletonBlock h="42px" w="42px" /><SkeletonBlock h="40px" /></div></div>
          <EmptyState v-else-if="error" :icon="CircleAlert" title="Could not load the queue" :text="error"><button class="btn btn-primary btn-sm" @click="loadHolds">Try again</button></EmptyState>
          <EmptyState v-else-if="!total" :icon="BadgeCheck" title="No holds at your office" text="Every student is clear here. New holds will show up after the next import or when you place one." />
          <EmptyState v-else-if="!filtered.length" :icon="Search" title="No one matches" text="Try a different name or number." />
          <ul v-else class="rows" id="holds-table">
            <li v-for="r in pageRows" :key="r.student_id">
              <button type="button" class="item" :class="{ sel: detail?.student_id === r.student_id }" @click="openStudent(r.student_id)">
                <span class="avatar hold">{{ initials(r.name) }}</span>
                <span class="who"><b>{{ displayName(r.name) }}</b><small class="muted"><span class="mono">{{ r.student_id }}</span> · {{ r.program_code }} Y{{ r.year_level }}</small>
                  <small class="reason">{{ myReason(r) }}</small></span>
                <ChevronRight :size="18" class="muted" aria-hidden="true" />
              </button>
            </li>
          </ul>
          <Pagination v-if="!loading && filtered.length" :page="page" :size="PAGE" :total="filtered.length" @page="page = $event" />
        </section>
      </div>

      <SidePanel :open="!!detail" idle-title="Select a student" idle-text="Pick someone from the list, or look up a student number." @close="detail = null">
        <SkeletonBlock v-if="opening" h="260px" />
        <StudentPanel v-else-if="detail" :clearance="detail" :office="office" can-act @changed="changed" />
      </SidePanel>
    </div>
  </div>
</template>
<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { BadgeCheck, ChevronRight, CircleAlert, Search } from 'lucide-vue-next'
import DeadlineCard from '../components/DeadlineCard.vue'
import SidePanel from '../components/SidePanel.vue'
import StudentPanel from '../components/StudentPanel.vue'
import Pagination from '../components/Pagination.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/index.js'
import { useAuth } from '../stores/auth.js'
import { useToast } from '../stores/toast.js'
import { OFFICE_LABELS, STUDENT_ID_RE, displayName, initials } from '../utils/format.js'

const PAGE = 15
const auth = useAuth(), toast = useToast()
const office = auth.office
const officeName = OFFICE_LABELS[office]
const rows = ref([]), deadline = ref(null)
const q = ref(''), page = ref(1), loading = ref(true), error = ref('')
const detail = ref(null), opening = ref(false)
const lookupId = ref(''), lookupError = ref(''), looking = ref(false)

const total = computed(() => rows.value.length)
const filtered = computed(() => {
  const t = q.value.toLowerCase()
  return t ? rows.value.filter((r) => `${r.name} ${r.student_id}`.toLowerCase().includes(t)) : rows.value
})
const pageRows = computed(() => filtered.value.slice((page.value - 1) * PAGE, page.value * PAGE))
watch(q, () => { page.value = 1 })
const myReason = (r) => r.holds.find((h) => h.office_code === office)?.reason || 'On hold'

// The API lists up to 50 per page, so read every page, then search and page here.
async function loadHolds() {
  error.value = ''
  loading.value = rows.value.length === 0
  try {
    const all = []
    for (let p = 1; p <= 20; p++) {
      const res = await api.clearanceList({ hold_office: office, page: p, size: 50 })
      all.push(...res.items)
      if (all.length >= res.total || res.items.length === 0) break
    }
    rows.value = all
    if (page.value > Math.max(1, Math.ceil(all.length / PAGE))) page.value = 1
  } catch (e) { error.value = e.message } finally { loading.value = false }
}

async function openStudent(sid) {
  opening.value = true; detail.value = { student_id: sid, offices: [] }
  try { detail.value = await api.clearance(sid) } catch (e) { toast.fail(e.message); detail.value = null } finally { opening.value = false }
}
async function lookupStudent() {
  lookupError.value = ''
  if (!STUDENT_ID_RE.test(lookupId.value)) { lookupError.value = 'Type a student number like 2026-12345.'; return }
  looking.value = true
  try { detail.value = await api.clearance(lookupId.value) } catch (e) { lookupError.value = e.message } finally { looking.value = false }
}
function changed(updated) { detail.value = updated; loadHolds() }

onMounted(async () => { loadHolds(); deadline.value = await api.deadline().catch(() => null) })
</script>
<style scoped>
.wide { max-width: 1240px; } .deadline { margin-bottom: 18px; }
.layout { display: grid; gap: 18px; align-items: start; }
.lookup { display: flex; gap: 10px; align-items: flex-end; margin-top: 12px; } .grow { flex: 1; }
.list { overflow: hidden; }
.tools { display: grid; gap: 12px; padding: 16px; border-bottom: 1px solid var(--line-2); }
.search { position: relative; display: block; } .search svg { position: absolute; left: 14px; top: 15px; color: var(--muted); } .search .input { padding-left: 42px; }
.rows { list-style: none; margin: 0; padding: 6px; display: grid; gap: 2px; }
.rowsk { display: grid; grid-template-columns: 42px 1fr; gap: 12px; padding: 8px; }
.item { width: 100%; display: flex; align-items: center; gap: 12px; padding: 10px; border: 0; background: transparent; border-radius: 14px; cursor: pointer; text-align: left; transition: background .15s; }
.item:hover { background: var(--g-50); } .item.sel { background: var(--g-100); }
.who { flex: 1; min-width: 0; display: grid; } .who b { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .who small { font-size: .8rem; } .who .reason { color: var(--hold-ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.avatar { width: 42px; height: 42px; flex: none; border-radius: 14px; display: grid; place-items: center; font-weight: 700; font-size: .85rem; } .avatar.hold { background: var(--hold-bg); color: var(--hold-ink); }
@media (min-width: 1000px) { .layout { grid-template-columns: minmax(0, 1fr) 420px; } }
</style>
