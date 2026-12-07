<template>
  <div class="nf"><BrandMark :size="56" /><h1>Page not found</h1><p class="muted">That page does not exist or you do not have access to it.</p>
    <RouterLink to="/" class="btn btn-primary">Back to home</RouterLink></div>
</template>
<script setup>
import { RouterLink } from 'vue-router'
import BrandMark from '../components/BrandMark.vue'
</script>
<style scoped>.nf { min-height: 100dvh; display: grid; place-content: center; justify-items: center; gap: 14px; text-align: center; padding: 24px; }</style>
