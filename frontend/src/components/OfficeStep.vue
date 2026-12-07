<template>
  <li class="step" :class="office.status === 'CLEARED' ? 'ok' : 'hold'" :style="{ '--i': index }">
    <span class="node"><component :is="icon" :size="20" aria-hidden="true" /></span>
    <div class="body">
      <div class="top">
        <div>
          <h3>{{ office.office_name }}</h3>
          <p class="muted small">{{ OFFICE_HINTS[office.office_code] }}</p>
        </div>
        <StatusBadge :status="office.status" />
      </div>
      <p class="reason" :class="{ strong: office.status === 'HOLD' }">{{ office.status === 'CLEARED' ? 'Nothing owed to this office.' : office.reason || 'On hold.' }}</p>
      <p class="muted small">{{ updated }}</p>
    </div>
  </li>
</template>
<script setup>
import { computed } from 'vue'
import { BookOpen, Wallet, Users } from 'lucide-vue-next'
import StatusBadge from './StatusBadge.vue'
import { OFFICE_HINTS, fmtDateTime } from '../utils/format.js'

const props = defineProps({ office: { type: Object, required: true }, index: { type: Number, default: 0 } })
const icon = computed(() => ({ LIBRARY: BookOpen, ACCOUNTING: Wallet, STUDENT_AFFAIRS: Users })[props.office.office_code] || BookOpen)
// Same wording as the Hub's own pages (view.js).
const updated = computed(() => {
  const o = props.office
  if (!o.has_record) return 'No record on file yet'
  return `${o.source === 'MANUAL' ? 'Updated by office staff' : "Imported from the office's records"} - ${fmtDateTime(o.updated_at)}`
})
</script>
<style scoped>
.step { position: relative; display: flex; gap: 16px; padding: 0 0 22px; list-style: none; animation: rise .55s var(--ease) both; animation-delay: calc(var(--i) * 80ms + 200ms); }
.step:last-child { padding-bottom: 0; }
.step:not(:last-child)::before { content: ''; position: absolute; left: 21px; top: 46px; bottom: 2px; width: 2px; background: var(--line); border-radius: 2px; }
.node { flex: none; width: 44px; height: 44px; border-radius: 14px; display: grid; place-items: center; }
.ok .node { background: var(--g-100); color: var(--g-700); }
.hold .node { background: var(--hold-bg); color: var(--hold); }
.body { flex: 1; min-width: 0; display: grid; gap: 6px; padding-top: 2px; }
.top { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
.small { font-size: .84rem; }
.reason { color: var(--ink-2); overflow-wrap: anywhere; }
.reason.strong { color: var(--hold-ink); font-weight: 600; background: var(--hold-bg); padding: 10px 14px; border-radius: 12px; }
</style>
