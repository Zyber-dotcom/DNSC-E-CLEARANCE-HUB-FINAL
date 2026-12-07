<template>
  <div class="stat card" :class="tone">
    <span class="eyebrow">{{ label }}</span>
    <strong>{{ value }}</strong>
    <small v-if="sub">{{ sub }}</small>
    <slot />
  </div>
</template>
<script setup>
defineProps({ label: String, value: [String, Number], sub: String, tone: { type: String, default: '' } })
</script>
<style scoped>
.stat { padding: 18px 20px; display: grid; gap: 6px; align-content: start; animation: rise .5s var(--ease) both; animation-delay: calc(var(--i, 0) * 70ms); }
.stat strong { font: 700 2.1rem/1 var(--font-display); letter-spacing: -.03em; color: var(--g-900); }
.stat small { color: var(--muted); font-size: .84rem; }
.dark { background: linear-gradient(150deg, var(--g-800), var(--g-950)); border-color: transparent; }
.dark .eyebrow { color: var(--g-300); } .dark strong { color: #fff; } .dark small { color: rgba(255, 255, 255, .72); }
.hold strong { color: var(--hold); }
</style>
