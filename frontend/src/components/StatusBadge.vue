<template>
  <span class="badge" :class="[status === 'CLEARED' ? 'ok' : 'hold', { lg }]">
    <Check v-if="status === 'CLEARED'" :size="lg ? 16 : 13" :stroke-width="3" aria-hidden="true" />
    <TriangleAlert v-else :size="lg ? 16 : 13" :stroke-width="2.6" aria-hidden="true" />
    {{ statusLabel(status) }}
  </span>
</template>
<script setup>
import { Check, TriangleAlert } from 'lucide-vue-next'
import { statusLabel } from '../utils/format.js'
defineProps({ status: { type: String, required: true }, lg: Boolean })
</script>
<style scoped>
.badge { display: inline-flex; align-items: center; gap: 5px; padding: 4px 11px 4px 9px; border-radius: 999px; font-weight: 700; font-size: .78rem; white-space: nowrap; }
.badge.lg { padding: 7px 16px 7px 13px; font-size: .95rem; }
.ok { background: var(--g-100); color: var(--g-800); }
.hold { background: var(--hold-bg); color: var(--hold-ink); }
</style>
