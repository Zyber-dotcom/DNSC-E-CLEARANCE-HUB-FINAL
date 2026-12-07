<template>
  <div class="ring" :style="{ width: size + 'px', height: size + 'px' }" role="img" :aria-label="`${value} of ${max} offices cleared`">
    <svg :width="size" :height="size" :viewBox="`0 0 ${size} ${size}`">
      <circle class="track" :cx="size / 2" :cy="size / 2" :r="r" fill="none" :stroke-width="stroke" />
      <circle class="bar" :class="{ full: value === max }" :cx="size / 2" :cy="size / 2" :r="r" fill="none" :stroke-width="stroke"
        stroke-linecap="round" :stroke-dasharray="c" :stroke-dashoffset="offset" :transform="`rotate(-90 ${size / 2} ${size / 2})`" />
    </svg>
    <div class="label"><strong>{{ value }}<span>/{{ max }}</span></strong><small>offices cleared</small></div>
  </div>
</template>
<script setup>
import { computed } from 'vue'
const props = defineProps({ value: Number, max: { type: Number, default: 4 }, size: { type: Number, default: 168 }, stroke: { type: Number, default: 13 } })
const r = computed(() => (props.size - props.stroke) / 2)
const c = computed(() => 2 * Math.PI * r.value)
const offset = computed(() => c.value * (1 - (props.max ? props.value / props.max : 0)))
</script>
<style scoped>
.ring { position: relative; display: grid; place-items: center; flex: none; }
.track { stroke: rgba(255, 255, 255, .16); }
.bar { stroke: var(--g-300); transition: stroke-dashoffset 1.1s var(--ease); animation: draw 1.2s var(--ease) both; }
.bar.full { stroke: #fff; }
@keyframes draw { from { stroke-dashoffset: v-bind(c); } }
.label { position: absolute; inset: 0; display: grid; place-content: center; text-align: center; color: #fff; }
.label strong { font: 700 2.6rem/1 var(--font-display); letter-spacing: -.03em; }
.label strong span { font-size: 1.3rem; opacity: .7; }
.label small { font-size: .76rem; opacity: .8; margin-top: 4px; }
</style>
