<template>
  <div class="page">
    <template v-if="loading"><SkeletonBlock h="260px" /><div class="gap"></div><SkeletonBlock h="380px" /></template>

    <EmptyState v-else-if="error" :icon="CircleAlert" title="Could not load your clearance" :text="error">
      <button class="btn btn-primary" @click="load"><RefreshCw :size="16" />Try again</button>
    </EmptyState>

    <div v-else class="stack">
      <section class="hero reveal" :class="{ full: c.overall_status === 'CLEARED' }">
        <ProgressRing :value="done" :max="c.offices.length" />
        <div class="copy">
          <span class="eyebrow">Hello, {{ firstName(c.name) }}</span>
          <h1 id="overall-message">{{ c.overall_status === 'CLEARED' ? "You're fully cleared." : headline }}</h1>
          <p>{{ displayName(c.name) }} · {{ c.program_code }} · Year {{ c.year_level }} · <span class="mono">{{ c.student_id }}</span></p>
          <div class="row wrap">
            <span v-if="deadline" class="due"><CalendarClock :size="16" />Deadline {{ fmtDay(deadline.deadline_date, { month: 'short', day: 'numeric' }) }}<b>{{ badge.text }}</b></span>
            <RouterLink v-if="c.overall_status === 'CLEARED'" to="/slip" class="btn btn-light"><QrCode :size="17" />Get my slip</RouterLink>
          </div>
        </div>
      </section>

      <p v-if="c.registrar_status !== 'ENROLLED'" class="card card-pad info reveal"><Info :size="18" aria-hidden="true" />Registrar status: <b>{{ registrarText }}</b>. Your clearance below is based on the three office records.</p>

      <DeadlineCard :d="deadline" class="reveal" style="--i:1" />

      <section class="card card-pad reveal" style="--i:2">
        <div class="row between"><h2>Office checklist</h2>
          <button class="btn btn-ghost btn-sm" :disabled="refreshing" @click="load(true)"><RefreshCw :size="15" :class="{ spin: refreshing }" />Refresh</button></div>
        <ol class="steps"><OfficeStep v-for="(o, i) in c.offices" :key="o.office_code" :office="o" :index="i" /></ol>
      </section>

      <section v-if="c.holds.length" class="card card-pad next reveal" style="--i:3">
        <h2>What to do next</h2>
        <ol class="todo"><li v-for="h in c.holds" :key="h.office_code"><b>{{ h.office_name }}:</b> {{ OFFICE_NEXT_STEP[h.office_code] }}</li></ol>
        <p v-if="upcoming.length" class="closed"><Clock :size="17" aria-hidden="true" /><span>Offices may be closed on {{ upcoming }}. Settle your holds before then.</span></p>
        <p class="muted small">Office records are updated when the offices send their files. A fix can take a day to show here.</p>
      </section>
    </div>
  </div>
</template>
<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { CalendarClock, CircleAlert, Clock, Info, QrCode, RefreshCw } from 'lucide-vue-next'
import ProgressRing from '../components/ProgressRing.vue'
import OfficeStep from '../components/OfficeStep.vue'
import DeadlineCard from '../components/DeadlineCard.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/index.js'
import { useAuth } from '../stores/auth.js'
import { OFFICE_NEXT_STEP, countCleared, deadlineBadge, displayName, firstName, fmtDay, plural } from '../utils/format.js'

const auth = useAuth()
const c = ref(null), deadline = ref(null)
const loading = ref(true), refreshing = ref(false), error = ref('')
const done = computed(() => countCleared(c.value?.offices))
const badge = computed(() => deadlineBadge(deadline.value))
const headline = computed(() => { const n = c.value.offices.length - done.value; return `${plural(n, 'office')} still need${n === 1 ? 's' : ''} your attention.` })
const registrarText = computed(() => ({ LOA: 'On leave of absence (LOA)' })[c.value.registrar_status] || c.value.registrar_status)
// Holidays that fall after today: the deadline card lists the ones it skipped.
const upcoming = computed(() => (deadline.value?.skipped_holidays || []).filter((h) => h.date >= deadline.value.today)
  .map((h) => `${fmtDay(h.date, { weekday: 'short', month: 'short', day: 'numeric' })} (${h.name})`).join(' and '))

async function load(soft = false) {
  error.value = ''
  soft === true ? (refreshing.value = true) : (loading.value = true)
  try {
    const [clearance, dl] = await Promise.all([api.clearance(auth.studentId), api.deadline().catch(() => null)]) // no deadline card if the calendar is down
    c.value = clearance; deadline.value = dl
  } catch (e) { error.value = e.message } finally { loading.value = false; refreshing.value = false }
}
onMounted(load)
</script>
<style scoped>
.gap { height: 16px; }
.hero { display: grid; justify-items: center; gap: 22px; padding: 30px 24px; border-radius: 28px; color: #fff; text-align: center;
  background: radial-gradient(80% 90% at 100% 0%, rgba(76, 199, 144, .35), transparent 60%), linear-gradient(155deg, var(--g-700), var(--g-950)); box-shadow: var(--shadow-2); }
.hero.full { background: radial-gradient(80% 90% at 100% 0%, rgba(138, 223, 183, .5), transparent 60%), linear-gradient(155deg, var(--g-600), var(--g-900)); }
.copy { display: grid; gap: 10px; justify-items: center; } .copy h1 { color: #fff; max-width: 18ch; } .copy p { color: rgba(255, 255, 255, .8); overflow-wrap: anywhere; } .copy .eyebrow { color: var(--g-300); }
.copy .row { justify-content: center; margin-top: 6px; }
.due { display: inline-flex; align-items: center; gap: 8px; padding: 8px 14px; border-radius: 999px; background: rgba(255, 255, 255, .13); font-weight: 600; font-size: .88rem; flex-wrap: wrap; justify-content: center; }
.due b { padding-left: 8px; border-left: 1px solid rgba(255, 255, 255, .3); font-weight: 700; color: var(--g-200); }
.btn-light { background: #fff; color: var(--g-800); } .btn-light:hover { background: var(--g-50); }
.info { display: flex; gap: 12px; align-items: center; background: var(--warn-bg); border-color: #f2d7a0; color: var(--warn); } .info svg { flex: none; }
.steps { list-style: none; margin: 22px 0 0; padding: 0; }
.next { display: grid; gap: 12px; } .todo { margin: 0; padding-left: 20px; display: grid; gap: 8px; color: var(--ink-2); }
.closed { display: flex; gap: 10px; align-items: flex-start; padding: 10px 12px; border-radius: 13px; background: var(--warn-bg); color: #7a4503; font-size: .9rem; font-weight: 600; } .closed svg { flex: none; margin-top: 2px; }
.small { font-size: .84rem; }
.spin { animation: spin .8s linear infinite; }
@media (min-width: 760px) { .hero { grid-template-columns: auto 1fr; justify-items: start; text-align: left; padding: 38px 44px; gap: 44px; } .copy { justify-items: start; } .copy .row { justify-content: flex-start; } .due { justify-content: flex-start; } }
</style>
