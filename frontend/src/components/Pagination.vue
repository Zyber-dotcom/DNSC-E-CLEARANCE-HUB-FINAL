<template>
  <nav v-if="total > size" class="pg" aria-label="Pages">
    <button class="btn btn-ghost btn-sm" type="button" :disabled="page <= 1 || busy" @click="$emit('page', page - 1)"><ChevronLeft :size="16" />Previous</button>
    <span class="muted small">{{ from }}-{{ to }} of {{ total }}</span>
    <button class="btn btn-ghost btn-sm" type="button" :disabled="to >= total || busy" @click="$emit('page', page + 1)">Next<ChevronRight :size="16" /></button>
  </nav>
</template>
<script setup>
import { computed } from 'vue'
import { ChevronLeft, ChevronRight } from 'lucide-vue-next'
const props = defineProps({ page: Number, size: Number, total: Number, busy: Boolean })
defineEmits(['page'])
const from = computed(() => (props.total ? (props.page - 1) * props.size + 1 : 0))
const to = computed(() => Math.min(props.page * props.size, props.total))
</script>
<style scoped>.pg { display: flex; justify-content: space-between; align-items: center; gap: 10px; padding: 12px 16px; border-top: 1px solid var(--line-2); } .small { font-size: .84rem; }</style>
