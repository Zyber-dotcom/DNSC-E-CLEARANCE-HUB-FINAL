<template>
  <span class="mini-cal" role="img" :aria-label="`Deadline calendar, ${date}`">
    <Calendar :size="16" />
    <span class="dot"></span>
    <span class="num">{{ day }}</span>
  </span>
</template>

<script setup>
import { computed } from 'vue'
import { Calendar } from 'lucide-vue-next'

const props = defineProps({
  date: { type: String, required: true }, // ISO date string like '2026-12-09'
})

const day = computed(() => {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(props.date || '')
  return m ? parseInt(m[3], 10) : ''
})
</script>

<style scoped>
.mini-cal {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 0.85rem;
  color: var(--g-600);
  margin-left: 8px;
}

.mini-cal .dot {
  width: 6px;
  height: 6px;
  background: var(--hold-bg);
  border-radius: 50%;
}

.mini-cal .num {
  color: var(--hold);
  font-weight: 600;
}
</style>