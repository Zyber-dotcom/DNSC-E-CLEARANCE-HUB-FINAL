<template>
  <div class="detail">
    <div>
      <span class="eyebrow">Student</span>
      <h2>{{ displayName(clearance.name) }}</h2>
      <p class="muted"><span class="mono">{{ clearance.student_id }}</span> · {{ clearance.program_code }} · Year {{ clearance.year_level }}</p>
      <div class="row top-gap"><StatusBadge :status="clearance.overall_status" lg /><small class="muted">overall</small></div>
      <p v-if="clearance.registrar_status !== 'ENROLLED'" class="note"><Info :size="15" aria-hidden="true" />Registrar status: {{ registrarText }}</p>
    </div>

    <ul class="offs">
      <li v-for="o in clearance.offices" :key="o.office_code" :class="{ mine: o.office_code === office }">
        <div class="row between"><b>{{ o.office_name }}</b><StatusBadge :status="o.status" /></div>
        <p class="muted">{{ o.status === 'CLEARED' ? 'Nothing owed to this office.' : o.reason }}</p>
      </li>
    </ul>

    <p v-if="!canAct" class="note readonly"><Eye :size="15" aria-hidden="true" />Read only. Only office staff can sign off or place a hold.</p>

    <form v-else class="act" @submit.prevent>
      <template v-if="!pending">
        <div class="field">
          <label for="why">Reason <span class="muted">(needed for a hold, up to 200 characters)</span></label>
          <textarea id="why" v-model="reason" class="input" maxlength="200" :placeholder="placeholder" :aria-invalid="!!error"></textarea>
          <span v-if="error" class="error-text" role="alert">{{ error }}</span>
          <span v-else class="hint">{{ reason.length }}/200. This reason is shown to the student.</span>
        </div>
        <div class="btns">
          <button type="button" class="btn btn-primary" :disabled="mineCleared" :title="mineCleared ? 'Already cleared at your office' : ''" @click="ask('CLEARED')"><Check :size="17" :stroke-width="3" />Sign off</button>
          <button type="button" class="btn btn-danger" @click="ask('HOLD')"><TriangleAlert :size="17" />Place hold</button>
        </div>
      </template>
      <div v-else class="confirm" role="alertdialog" aria-labelledby="cf-title">
        <h3 id="cf-title">{{ pending === 'CLEARED' ? 'Sign off this student?' : 'Place a hold?' }}</h3>
        <p>{{ pending === 'CLEARED' ? `${displayName(clearance.name)} will be marked CLEARED at ${officeName}.` : `${displayName(clearance.name)} will be put ON HOLD at ${officeName}.` }}</p>
        <p v-if="pending === 'HOLD'" class="quote">"{{ cleaned }}"</p>
        <div class="btns">
          <button type="button" class="btn btn-ghost" :disabled="busy" @click="pending = ''">Cancel</button>
          <button type="button" class="btn" :class="pending === 'CLEARED' ? 'btn-primary' : 'btn-danger'" :disabled="busy" @click="confirm"><span v-if="busy" class="spinner"></span>{{ pending === 'CLEARED' ? 'Confirm sign-off' : 'Confirm hold' }}</button>
        </div>
      </div>
    </form>
  </div>
</template>
<script setup>
import { computed, ref, watch } from 'vue'
import { Check, Eye, Info, TriangleAlert } from 'lucide-vue-next'
import StatusBadge from './StatusBadge.vue'
import { api } from '../api/index.js'
import { useToast } from '../stores/toast.js'
import { OFFICE_LABELS, displayName } from '../utils/format.js'

const props = defineProps({ clearance: { type: Object, required: true }, office: { type: String, default: null }, canAct: Boolean })
const emit = defineEmits(['changed'])
const toast = useToast()
const reason = ref(''), error = ref(''), pending = ref(''), busy = ref(false)

const officeName = computed(() => OFFICE_LABELS[props.office] || props.office)
const mineCleared = computed(() => props.clearance.offices.find((o) => o.office_code === props.office)?.status === 'CLEARED')
const cleaned = computed(() => reason.value.split(/\s+/).filter(Boolean).join(' ')) // the API trims and collapses spaces the same way
const registrarText = computed(() => ({ LOA: 'On leave of absence (LOA)' })[props.clearance.registrar_status] || props.clearance.registrar_status)
const placeholder = computed(() => ({ LIBRARY: 'e.g. Unreturned book: Soil Science', ACCOUNTING: 'e.g. Check bounced, see the Cashier', STUDENT_AFFAIRS: 'e.g. Projector not returned' })[props.office] || 'Reason')

watch(() => props.clearance.student_id, () => { reason.value = ''; error.value = ''; pending.value = '' })

function ask(status) {
  error.value = ''
  if (status === 'HOLD') {
    if (!cleaned.value) { error.value = 'Write a short reason so the student knows what to fix.'; return }
    if (cleaned.value.length > 200) { error.value = 'The reason must be 200 characters or fewer.'; return }
    if (/[\u0000-\u001f\u007f]/.test(cleaned.value)) { error.value = 'The reason contains characters that cannot be printed.'; return }
  }
  pending.value = status
}
async function confirm() {
  busy.value = true
  try {
    const updated = await api.decide({ sid: props.clearance.student_id, office: props.office, status: pending.value, reason: cleaned.value })
    toast.ok(pending.value === 'CLEARED' ? 'Signed off' : 'Hold placed')
    reason.value = ''
    pending.value = ''
    emit('changed', updated)
  } catch (e) { toast.fail(e.message); pending.value = '' } finally { busy.value = false }
}
</script>
<style scoped>
.detail { display: grid; gap: 18px; padding: 22px; } h2 { overflow-wrap: anywhere; }
.top-gap { margin-top: 10px; }
.offs { list-style: none; margin: 0; padding: 0; display: grid; gap: 8px; }
.offs li { padding: 12px 14px; border-radius: 14px; background: var(--line-2); display: grid; gap: 4px; font-size: .9rem; overflow-wrap: anywhere; } .offs li.mine { background: var(--g-50); box-shadow: inset 0 0 0 1.5px var(--g-400); }
.note { display: flex; gap: 8px; align-items: flex-start; margin-top: 10px; padding: 9px 12px; border-radius: 12px; background: var(--warn-bg); color: var(--warn); font-size: .84rem; font-weight: 600; }
.note.readonly { background: var(--line-2); color: var(--ink-2); margin: 0; }
.btns { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-top: 12px; }
.confirm { display: grid; gap: 10px; padding: 16px; border-radius: 16px; background: var(--g-50); border: 1px solid var(--g-200); } .confirm .btns { margin-top: 4px; }
.quote { padding: 10px 12px; background: #fff; border-radius: 12px; font-style: italic; overflow-wrap: anywhere; }
</style>
