<template>
  <div class="toasts" aria-live="polite">
    <TransitionGroup name="t">
      <div v-for="t in toast.items" :key="t.id" class="toast" :class="t.kind" role="status">
        <Check v-if="t.kind === 'ok'" :size="18" :stroke-width="3" aria-hidden="true" />
        <TriangleAlert v-else :size="18" aria-hidden="true" />
        <span>{{ t.message }}</span>
        <button type="button" aria-label="Dismiss" @click="toast.dismiss(t.id)"><X :size="16" /></button>
      </div>
    </TransitionGroup>
  </div>
</template>
<script setup>
import { Check, TriangleAlert, X } from 'lucide-vue-next'
import { useToast } from '../stores/toast.js'
const toast = useToast()
</script>
<style scoped>
.toasts { position: fixed; z-index: 100; left: 0; right: 0; bottom: calc(86px + env(safe-area-inset-bottom)); display: grid; gap: 8px; justify-items: center; padding: 0 16px; pointer-events: none; }
.toast { pointer-events: auto; display: flex; align-items: center; gap: 10px; max-width: 460px; width: fit-content; padding: 12px 14px 12px 16px; border-radius: 16px; background: var(--g-950); color: #fff; box-shadow: var(--shadow-2); font-weight: 600; font-size: .92rem; }
.toast.fail { background: #7d1d16; }
.toast button { border: 0; background: rgba(255, 255, 255, .14); color: #fff; width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; cursor: pointer; }
.t-enter-active, .t-leave-active { transition: all .35s var(--ease); }
.t-enter-from, .t-leave-to { opacity: 0; transform: translateY(14px) scale(.96); }
@media (min-width: 900px) { .toasts { bottom: 28px; } }
</style>
