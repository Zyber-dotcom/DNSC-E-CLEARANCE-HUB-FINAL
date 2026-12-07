<template><div class="sk" :style="{ height: h, width: w }" aria-hidden="true"></div></template>
<script setup>
defineProps({ h: { type: String, default: '18px' }, w: { type: String, default: '100%' } })
</script>
<style scoped>
.sk { border-radius: 10px; background: linear-gradient(90deg, var(--line-2) 25%, #f6fbf8 50%, var(--line-2) 75%); background-size: 200% 100%; animation: sh 1.3s linear infinite; }
@keyframes sh { to { background-position: -200% 0; } }
</style>
