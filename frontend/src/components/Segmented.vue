<template>
  <div class="seg" role="tablist">
    <button v-for="o in options" :key="o.value" type="button" role="tab" :aria-selected="modelValue === o.value"
      :class="{ on: modelValue === o.value }" @click="$emit('update:modelValue', o.value)">{{ o.label }}</button>
  </div>
</template>
<script setup>
defineProps({ modelValue: [String, Number], options: { type: Array, required: true } })
defineEmits(['update:modelValue'])
</script>
<style scoped>
.seg { display: inline-flex; padding: 4px; gap: 2px; background: var(--line-2); border-radius: 999px; }
button { border: 0; background: transparent; padding: 8px 16px; border-radius: 999px; font-weight: 600; font-size: .88rem; color: var(--muted); cursor: pointer; transition: all .2s var(--ease); min-height: 36px; }
button.on { background: #fff; color: var(--g-800); box-shadow: var(--shadow-1); }
</style>
