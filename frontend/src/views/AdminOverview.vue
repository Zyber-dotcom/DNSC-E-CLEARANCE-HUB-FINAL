<template>
  <div class="page wide">
    <div class="page-head reveal"><span class="eyebrow">Administrator</span><h1>Clearance overview</h1><p class="muted">Read-only oversight. Only office staff can sign students off or place holds.</p></div>

    <div v-if="loading" class="grid4"><SkeletonBlock v-for="n in 4" :key="n" h="120px" /></div>
    <EmptyState v-else-if="error" :icon="CircleAlert" title="Could not load the overview" :text="error"><button class="btn btn-primary" @click="load">Try again</button></EmptyState>

    <div v-else class="stack" id="admin-summary">
      <div class="grid4">
        <StatCard style="--i:0" tone="dark" label="Fully cleared" :value="`${pct(s.cleared, s.students)}%`" :sub="`${s.cleared} of ${s.students} students`" />
        <StatCard style="--i:1" label="Students" :value="s.students" sub="On the Registrar masterlist" />
        <StatCard style="--i:2" tone="hold" label="With a hold" :value="s.hold" sub="At least one office" />
        <StatCard style="--i:3" label="Deadline" :value="d ? fmtDay(d.deadline_date, { month: 'short', day: 'numeric' }) : '-'" :sub="d ? badge.text : 'Calendar unavailable'" />
      </div>

      <DeadlineCard :d="d" class="reveal" style="--i:4" />

      <section class="card card-pad reveal" style="--i:5">
        <div class="row between"><h2>Holds by office</h2><span class="legend"><i class="ok"></i>Cleared <i class="hold"></i>On hold</span></div>
        <ul class="bars">
          <li v-for="o in OFFICES" :key="o">
            <div class="row between"><b>{{ OFFICE_LABELS[o] }}</b><span class="muted small">{{ s.holds_by_office[o] }} on hold</span></div>
            <div class="bar" role="img" :aria-label="`${OFFICE_LABELS[o]}: ${s.students - s.holds_by_office[o]} cleared, ${s.holds_by_office[o]} on hold`">
              <span class="c" :style="{ width: pct(s.students - s.holds_by_office[o], s.students) + '%' }"></span>
              <span class="h" :style="{ width: pct(s.holds_by_office[o], s.students) + '%' }"></span>
            </div>
          </li>
        </ul>
        <p class="muted small">A student can be on hold at more than one office, so the office counts can add up to more than the students on hold.</p>
      </section>

      <div class="links reveal" style="--i:6">
        <RouterLink class="card card-pad go" to="/admin/students"><Users :size="22" /><div><b>All students</b><span class="muted small">Filter and open any student</span></div><ChevronRight :size="18" /></RouterLink>
        <RouterLink class="card card-pad go" to="/admin/deadlines"><Calendar :size="22" /><div><b>Deadlines</b><span class="muted small">Edit clearance period dates</span></div><ChevronRight :size="18" /></RouterLink>
        <RouterLink class="card card-pad go" to="/admin/imports"><FileInput :size="22" /><div><b>Imports</b><span class="muted small">Files and rejected records</span></div><ChevronRight :size="18" /></RouterLink>
        <RouterLink class="card card-pad go" to="/admin/audit"><History :size="22" /><div><b>Audit log</b><span class="muted small">Who did what, and when</span></div><ChevronRight :size="18" /></RouterLink>
        <RouterLink class="card card-pad go" to="/admin/reports"><FileDown :size="22" /><div><b>Reports</b><span class="muted small">CSV, JSON or XML</span></div><ChevronRight :size="18" /></RouterLink>
      </div>
    </div>
  </div>
</template>
<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { Calendar, ChevronRight, CircleAlert, FileDown, FileInput, History, Users } from 'lucide-vue-next'
import StatCard from '../components/StatCard.vue'
import DeadlineCard from '../components/DeadlineCard.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/index.js'
import { OFFICES, OFFICE_LABELS, deadlineBadge, fmtDay, pct } from '../utils/format.js'

const s = ref(null), d = ref(null), loading = ref(true), error = ref('')
const badge = computed(() => deadlineBadge(d.value))
async function load() {
  loading.value = true; error.value = ''
  try { [s.value, d.value] = await Promise.all([api.summary(), api.deadline().catch(() => null)]) } catch (e) { error.value = e.message } finally { loading.value = false }
}
onMounted(load)
</script>
<style scoped>
.wide { max-width: 1160px; } .grid4 { display: grid; gap: 14px; grid-template-columns: repeat(2, 1fr); } @media (min-width: 900px) { .grid4 { grid-template-columns: repeat(4, 1fr); } }
.legend { display: inline-flex; align-items: center; gap: 8px; font-size: .82rem; color: var(--muted); } .legend i { width: 10px; height: 10px; border-radius: 50%; display: inline-block; } .legend i.ok { background: var(--g-500); } .legend i.hold { background: var(--hold); margin-left: 8px; }
.bars { list-style: none; margin: 18px 0 14px; padding: 0; display: grid; gap: 20px; } .bars li { display: grid; gap: 8px; } .small { font-size: .84rem; }
.bar { display: flex; height: 14px; border-radius: 999px; overflow: hidden; background: var(--line-2); gap: 2px; }
.bar .c { background: linear-gradient(90deg, var(--g-600), var(--g-400)); transition: width .9s var(--ease); } .bar .h { background: var(--hold); transition: width .9s var(--ease); }
.links { display: grid; gap: 12px; } @media (min-width: 700px) { .links { grid-template-columns: repeat(2, 1fr); } }
.go { display: flex; align-items: center; gap: 14px; text-decoration: none; color: var(--ink); transition: all .2s var(--ease); } .go:hover { border-color: var(--g-400); transform: translateY(-2px); } .go div { flex: 1; display: grid; } .go svg:first-child { color: var(--g-600); }
</style>
