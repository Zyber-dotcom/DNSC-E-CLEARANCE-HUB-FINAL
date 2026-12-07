<template>
  <section v-if="d && compact" class="card dlc" :class="badge.tone" aria-label="Clearance deadline">
    <span class="when"><Clock :size="16" aria-hidden="true" />Deadline <b>{{ fmtDay(d.deadline_date, { weekday: 'short', month: 'short', day: 'numeric' }) }}</b></span>
    <span class="pill" role="status">{{ badge.text }}</span>
    <MiniCalendar :date="d.deadline_date" class="mini-cal" />
  </section>

  <section v-else-if="d" class="card dl" :class="badge.tone" aria-labelledby="dl-title">
    <div class="row between wrap">
      <div><span class="eyebrow" id="dl-title">{{ d.label }} deadline</span><h3 class="date">{{ fmtDay(d.deadline_date, { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric' }) }}</h3></div>
      <span class="pill" role="status"><Clock :size="15" aria-hidden="true" />{{ badge.text }}</span>
    </div>

    <div class="calendar">
      <MonthCalendar :deadlineDate="d.deadline_date || ''" :startDate="d.start_date || ''" :holidays="d.holidays || d.skipped_holidays || []" />
    </div>

    <p v-if="d.warnings?.length" class="warn small" role="note">{{ d.warnings.join(' ') }}</p>
  </section>

  <section v-else class="card dl" :class="badge.tone" aria-label="Deadline not available">
    <div class="row between wrap">
      <div><span class="eyebrow">Deadline</span><h3 class="date">Loading...</h3></div>
    </div>
  </section>
</template>

<script setup>
import { computed } from 'vue'
import { Clock } from 'lucide-vue-next'
import { deadlineBadge, fmtDay } from '../utils/format.js'
import MonthCalendar from './MonthCalendar.vue'
import MiniCalendar from './MiniCalendar.vue'

const props = defineProps({ d: { type: Object, default: null }, compact: Boolean })
const badge = computed(() => deadlineBadge(props.d))
</script>

<style scoped>
.dlc { padding: 10px 16px; display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.when { display: inline-flex; align-items: center; gap: 8px; font-size: .92rem; color: var(--ink-2); }
.when svg { color: var(--g-600); }

.dlc .pill { display: inline-flex; padding: 5px 12px; border-radius: 999px; font-weight: 700; font-size: .82rem; background: var(--g-100); color: var(--g-800); }
.dlc.warn .pill { background: var(--warn-bg); color: var(--warn); }
.dlc.hold .pill { background: var(--hold-bg); color: var(--hold-ink); }
.dlc.unknown .pill { background: var(--line-2); color: var(--ink-2); }

.dl { padding: 18px 20px; display: grid; gap: 8px; }
.date { font-size: 1.2rem; margin-top: 4px; }
.small { font-size: .86rem; }

.pill { display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px; border-radius: 999px; font-weight: 700; font-size: .85rem; background: var(--g-100); color: var(--g-800); }
.warn .pill, .dl.warn .pill { background: var(--warn-bg); color: var(--warn); }
.dl.hold .pill { background: var(--hold-bg); color: var(--hold-ink); }
.dl.unknown .pill { background: var(--line-2); color: var(--ink-2); }

.calendar { margin-top: 10px; }

.mini-cal { display: inline-flex; align-items: center; gap: 4px; font-size: 0.85rem; color: var(--g-600); }
.mini-cal .dot { width: 6px; height: 6px; background: var(--hold-bg); border-radius: 50%; }
.mini-cal .num { color: var(--hold); font-weight: 600; }
</style>