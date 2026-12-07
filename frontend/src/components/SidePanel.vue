<template>
  <div>
    <div v-if="open" class="backdrop" @click="$emit('close')"></div>
    <aside class="panel card" :class="{ open }" :aria-hidden="!open" aria-label="Student details">
      <div v-if="!open" class="idle"><span class="ico"><component :is="icon" :size="26" aria-hidden="true" /></span><h3>{{ idleTitle }}</h3><p class="muted">{{ idleText }}</p></div>
      <template v-else>
        <div class="grab" aria-hidden="true"></div>
        <button class="closebtn" type="button" aria-label="Close" @click="$emit('close')"><X :size="18" /></button>
        <slot />
      </template>
    </aside>
  </div>
</template>
<script setup>
import { ClipboardList, X } from 'lucide-vue-next'
defineProps({ open: Boolean, idleTitle: { type: String, default: 'Select a student' }, idleText: { type: String, default: 'Their offices will show here.' }, icon: { type: [Object, Function], default: () => ClipboardList } })
defineEmits(['close'])
</script>
<style scoped>
.idle { display: grid; justify-items: center; text-align: center; gap: 8px; padding: 48px 24px; } .ico { width: 56px; height: 56px; border-radius: 18px; background: var(--g-100); color: var(--g-700); display: grid; place-items: center; }
.closebtn { position: absolute; right: 12px; top: 12px; width: 36px; height: 36px; border: 0; border-radius: 12px; background: var(--line-2); display: grid; place-items: center; cursor: pointer; z-index: 2; }
.grab { width: 44px; height: 5px; border-radius: 4px; background: var(--line); margin: 10px auto 0; }
.backdrop { position: fixed; inset: 0; z-index: 40; background: rgba(4, 35, 26, .45); backdrop-filter: blur(2px); animation: fade .2s ease both; } @keyframes fade { from { opacity: 0; } }
/* phone: a sheet that slides up from the bottom */
.panel { position: fixed; z-index: 50; left: 0; right: 0; bottom: 0; max-height: 90dvh; overflow-y: auto; border-radius: 26px 26px 0 0; transform: translateY(105%); transition: transform .35s var(--ease); box-shadow: 0 -20px 50px -20px rgba(4, 35, 26, .4); padding-bottom: env(safe-area-inset-bottom); }
.panel.open { transform: none; } .panel .idle { display: none; }
@media (min-width: 1000px) {
  .backdrop, .grab { display: none !important; }
  .panel { position: sticky; top: 24px; transform: none; max-height: calc(100dvh - 48px); border-radius: var(--radius); box-shadow: var(--shadow-1); padding-bottom: 0; }
  .panel .idle { display: grid; } .closebtn { display: none; }
}
</style>
