<template>
  <div class="page narrow">
    <div class="page-head reveal"><span class="eyebrow">Administrator</span><h1>Clearance deadline</h1><p class="muted">Edit the clearance period. Changes take effect immediately.</p></div>

    <div v-if="loading" class="pad"><SkeletonBlock h="200px" /></div>
    <EmptyState v-else-if="error" :icon="CircleAlert" title="Could not load the deadline" :text="error"><button class="btn btn-primary" @click="load">Try again</button></EmptyState>

    <form v-else class="card card-pad reveal stack" @submit.prevent="save">
      <div class="field">
        <label for="dl-label">Label</label>
        <input id="dl-label" v-model="form.label" type="text" class="input" maxlength="80" />
        <span class="hint">The name shown on the deadline card (e.g., "Clearance period").</span>
      </div>

      <div class="row">
        <div class="field">
          <label for="dl-start">Start date</label>
          <input id="dl-start" v-model="form.start_date" type="date" class="input mono" />
          <span class="hint">First working day after this date.</span>
        </div>
        <div class="field">
          <label for="dl-deadline">Deadline date</label>
          <input id="dl-deadline" v-model="form.deadline_date" type="date" class="input mono" :min="form.start_date" />
          <span class="hint">Last day students can complete clearance.</span>
        </div>
      </div>

      <div v-if="saveError" class="error-text" role="alert">{{ saveError }}</div>

      <button type="submit" :disabled="saving || !canSave"><span v-if="saving" class="spinner"></span>Save changes</button>
    </form>
  </div>
</template>
<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { CircleAlert } from 'lucide-vue-next'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/index.js'
import { useToast } from '../stores/toast.js'

const toast = useToast()
const loading = ref(true), error = ref(''), saving = ref(false), saveError = ref('')

const form = ref({ label: '', start_date: '', deadline_date: '' })

async function load() {
  loading.value = true; error.value = ''
  try {
    const d = await api.deadline()
    form.value.label = d.label || ''
    form.value.start_date = d.start_date || ''
    form.value.deadline_date = d.deadline_date || ''
  }
  catch (e) { error.value = e.message }
  finally { loading.value = false }
}

const canSave = computed(() => {
  const label = form.value.label?.trim()
  const start_date = form.value.start_date
  const deadline_date = form.value.deadline_date
  return label && label.length > 0 && start_date && deadline_date && deadline_date > start_date
})

async function save() {
  saving.value = true; saveError.value = ''
  try {
    // Send label only if it has content, let backend use default otherwise
    const label = form.value.label?.trim() || undefined
    const r = await api.deadlineUpdate({
      label: label,
      start_date: form.value.start_date,
      deadline_date: form.value.deadline_date
    })
    toast.ok('Deadline settings updated')
    await load()  // Refresh the form with updated data
  }
  catch (e) {
    console.error('Save error:', e)  // Debug logging
    if (e.code === 'FORBIDDEN') {
      saveError.value = 'You do not have permission to update the deadline.'
    } else if (e.code === 'INVALID_PARAMETER') {
      saveError.value = e.message || 'Please check the deadline values.'
    } else if (e.code === 'NETWORK') {
      saveError.value = 'Cannot reach the server. Check your connection.'
    } else {
      saveError.value = e.message || 'Could not save the deadline settings. Please try again.'
    }
  }
  finally { saving.value = false }
}

onMounted(load)
</script>
<style scoped>
.field { display: grid; gap: 6px }
.field label { font-weight: 500 }
.field input { max-width: 280px }
.field .hint { font-size: .82rem; color: var(--muted) }
.row { display: grid; gap: 18px; grid-template-columns: 1fr 1fr }
.error-text { color: var(--hold); font-weight: 500 }
</style>