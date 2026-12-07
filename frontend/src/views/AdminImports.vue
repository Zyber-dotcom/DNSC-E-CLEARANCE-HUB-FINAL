<template>
  <div class="page wide">
    <div class="page-head reveal"><span class="eyebrow">Data integration</span><h1>Imports</h1><p class="muted">Each file from the Library and Accounting, and every record that was refused and why. Pick an import to see only its rejected records.</p></div>

    <div class="stack">
      <section class="card reveal" style="--i:1" id="import-history">
        <div class="head"><h2>Import history</h2>
          <div class="field sel"><label for="f-source" class="sr-only">Source</label>
            <select id="f-source" v-model="source" class="input"><option value="">All sources</option><option value="LIBRARY">Library</option><option value="ACCOUNTING">Accounting</option></select></div></div>
        <SkeletonBlock v-if="loading" h="140px" />
        <EmptyState v-else-if="error" :icon="CircleAlert" title="Could not load imports" :text="error"><button class="btn btn-primary btn-sm" @click="loadRuns">Try again</button></EmptyState>
        <EmptyState v-else-if="!runs.length" :icon="Inbox" title="No imports yet" text="Files appear here after the automation script runs." />
        <div v-else class="table-wrap"><table class="table">
          <thead><tr><th>Batch</th><th>Source</th><th>File</th><th>Records</th><th>Accepted</th><th>Rejected</th><th>Imported</th></tr></thead>
          <tbody><tr v-for="r in runs" :key="r.batch_id" class="click" :class="{ sel: batch === r.batch_id }" tabindex="0" @click="pick(r.batch_id)" @keydown.enter="pick(r.batch_id)">
            <td>#{{ r.batch_id }}</td><td><span class="chip">{{ r.source }}</span></td><td class="mono">{{ r.file_name }}</td><td>{{ r.total_records }}</td><td>{{ r.accepted_count }}</td>
            <td><b :class="{ bad: r.rejected_count }">{{ r.rejected_count }}</b></td><td class="muted">{{ fmtDateTime(r.imported_at) }}</td>
          </tr></tbody>
        </table></div>
        <Pagination :page="runPage" :size="RUNS" :total="runTotal" :busy="loading" @page="(p) => { runPage = p; loadRuns() }" />
      </section>

      <section class="card reveal" style="--i:2" id="reject-log">
        <div class="head"><h2>Rejected records</h2>
          <button v-if="batch" class="chip chip-ok clear" type="button" @click="pick(null)">Batch #{{ batch }}<X :size="14" /></button></div>
        <SkeletonBlock v-if="rLoading" h="160px" />
        <EmptyState v-else-if="!rejects.length" :icon="BadgeCheck" title="Nothing was rejected" text="No refused records match this filter." />
        <ul v-else class="rej">
          <li v-for="r in rejects" :key="r.reject_id">
            <div class="top"><b class="mono">{{ r.row_ref }}</b><span class="muted small">batch #{{ r.batch_id }} · {{ fmtDateTime(r.logged_at) }}</span></div>
            <div class="reasons"><div v-for="(x, i) in splitReasons(r.reason)" :key="i" class="reason"><span v-if="x.code" class="chip chip-hold">{{ x.code }}</span><span>{{ x.text }}</span></div></div>
            <details v-if="r.raw_data"><summary>Raw row</summary><pre class="mono">{{ r.raw_data }}</pre></details>
          </li>
        </ul>
        <Pagination :page="rPage" :size="REJ" :total="rTotal" :busy="rLoading" @page="(p) => { rPage = p; loadRejects() }" />
      </section>
    </div>
  </div>
</template>
<script setup>
import { onMounted, ref, watch } from 'vue'
import { BadgeCheck, CircleAlert, Inbox, X } from 'lucide-vue-next'
import Pagination from '../components/Pagination.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/index.js'
import { fmtDateTime, splitReasons } from '../utils/format.js'

const RUNS = 8, REJ = 10
const runs = ref([]), runTotal = ref(0), runPage = ref(1), source = ref(''), loading = ref(true), error = ref('')
const rejects = ref([]), rTotal = ref(0), rPage = ref(1), batch = ref(null), rLoading = ref(true)

async function loadRuns() {
  loading.value = true; error.value = ''
  try { const r = await api.imports({ source: source.value, page: runPage.value, size: RUNS }); runs.value = r.items; runTotal.value = r.total } catch (e) { error.value = e.message } finally { loading.value = false }
}
async function loadRejects() {
  rLoading.value = true
  try { const r = await api.rejects({ batch_id: batch.value, page: rPage.value, size: REJ }); rejects.value = r.items; rTotal.value = r.total } catch (e) { rejects.value = []; rTotal.value = 0 } finally { rLoading.value = false }
}
function pick(id) { batch.value = batch.value === id ? null : id; rPage.value = 1; loadRejects() }
watch(source, () => { runPage.value = 1; loadRuns() })
onMounted(() => { loadRuns(); loadRejects() })
</script>
<style scoped>
.wide { max-width: 1160px; } .bad { color: var(--hold); } .small { font-size: .82rem; }
.head { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 18px 20px 8px; flex-wrap: wrap; } .sel { min-width: 170px; } select.input { appearance: auto; min-height: 40px; }
tr.click { cursor: pointer; } tr.click:hover, tr.sel { background: var(--g-50); } .clear { border: 0; cursor: pointer; }
.rej { list-style: none; margin: 0; padding: 0 20px 8px; } .rej li { padding: 14px 0; border-top: 1px solid var(--line-2); display: grid; gap: 8px; }
.top { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.reasons { display: grid; gap: 6px; } .reason { display: flex; gap: 10px; align-items: flex-start; font-size: .92rem; color: var(--ink-2); overflow-wrap: anywhere; } .reason .chip { flex: none; }
details summary { cursor: pointer; font-size: .84rem; font-weight: 600; color: var(--g-700); } pre { margin: 8px 0 0; padding: 10px 12px; background: var(--line-2); border-radius: 10px; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
