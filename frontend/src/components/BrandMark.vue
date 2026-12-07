<template>
  <img :src="logo" alt="DNSC seal" :width="size" :height="Math.round(size * 0.91)" :class="['seal', { glow }]" />
</template>
<script setup>
import logo from '../assets/dnsc-logo.png'
defineProps({ size: { type: Number, default: 40 }, glow: Boolean })
</script>
<style scoped>
.seal { object-fit: contain; flex: none; }
.glow { filter: drop-shadow(0 0 1px #fff) drop-shadow(0 0 1px #fff); } /* a thin white edge so the dark seal shows on dark green */
</style>
