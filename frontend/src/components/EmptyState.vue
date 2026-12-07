<template>
  <div class="empty">
    <span class="ico"><component :is="icon" :size="26" aria-hidden="true" /></span>
    <h3>{{ title }}</h3>
    <p class="muted">{{ text }}</p>
    <slot />
  </div>
</template>
<script setup>
import { Inbox } from 'lucide-vue-next'
defineProps({ title: String, text: String, icon: { type: [Object, Function], default: () => Inbox } })
</script>
<style scoped>
.empty { display: grid; justify-items: center; text-align: center; gap: 8px; padding: 44px 20px; }
.ico { width: 56px; height: 56px; border-radius: 18px; background: var(--g-100); color: var(--g-700); display: grid; place-items: center; margin-bottom: 6px; }
.empty p { max-width: 38ch; }
</style>
