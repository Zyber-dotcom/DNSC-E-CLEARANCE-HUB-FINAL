<template>
  <div class="page narrow">
    <div class="page-head reveal no-print"><span class="eyebrow">Clearance slip</span><h1>Show it at any office</h1><p class="muted">Your slip is signed by the Hub, so office staff can scan it and know it is genuine.</p></div>

    <SkeletonBlock v-if="loading" h="420px" />
    <EmptyState v-else-if="error" :icon="CircleAlert" title="Something went wrong" :text="error"><button class="btn btn-primary" @click="load"><RefreshCw :size="16" />Try again</button></EmptyState>

    <EmptyState v-else-if="status !== 'CLEARED'" :icon="Lock" title="Your slip is locked"
      :text="`${plural(holdCount, 'office')} ${holdCount === 1 ? 'is' : 'are'} still on hold. Clear ${holdCount === 1 ? 'it' : 'them'} to unlock your slip.`">
      <RouterLink to="/" class="btn btn-soft"><ShieldCheck :size="17" />See what is holding</RouterLink>
    </EmptyState>

    <template v-else>
      <SlipTicket v-if="slip" ref="ticket" :slip="slip" />
      <div v-else class="card card-pad ready reveal">
        <QrCode :size="30" /><h2>You are cleared</h2>
        <p class="muted">Generate your signed slip. It stays valid for 24 hours, and a new hold cancels it.</p>
        <button class="btn btn-primary" :disabled="issuing" @click="issue"><span v-if="issuing" class="spinner"></span>{{ issuing ? 'Signing slip' : 'Generate my slip' }}</button>
      </div>
      <div v-if="slip" class="actions no-print">
        <button class="btn btn-soft" @click="copyToken"><Copy :size="16" />Copy token</button>
        <button class="btn btn-ghost" @click="print"><Printer :size="16" />Print slip</button>
      </div>
      <p v-if="slip" class="muted center hint-line no-print"><Smartphone :size="15" />Open this page before you go to the office. It stays on screen even if the signal drops.</p>
    </template>
  </div>
</template>
<script setup>
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { CircleAlert, Copy, Lock, Printer, QrCode, RefreshCw, ShieldCheck, Smartphone } from 'lucide-vue-next'
import SlipTicket from '../components/SlipTicket.vue'
import SkeletonBlock from '../components/SkeletonBlock.vue'
import EmptyState from '../components/EmptyState.vue'
import { api } from '../api/index.js'
import { useAuth } from '../stores/auth.js'
import { useToast } from '../stores/toast.js'
import { plural } from '../utils/format.js'

const auth = useAuth(), toast = useToast()
const status = ref(''), holdCount = ref(0), slip = ref(null), ticket = ref(null)
const loading = ref(true), issuing = ref(false), error = ref('')

async function load() {
  loading.value = true; error.value = ''
  try { const c = await api.clearance(auth.studentId); status.value = c.overall_status; holdCount.value = c.holds.length } catch (e) { error.value = e.message } finally { loading.value = false }
}
// Each request makes a new slip and is written to the audit log, so it only happens when the student asks.
async function issue() {
  issuing.value = true
  try { slip.value = await api.slip(auth.studentId); toast.ok('Slip signed') }
  catch (e) { toast.fail(e.message); if (e.code === 'NOT_CLEARED') load() } finally { issuing.value = false }
}
const copyToken = () => ticket.value?.copy(slip.value.token, 'Token copied')
const print = () => window.print()
onMounted(load)
</script>
<style scoped>
.narrow { max-width: 560px; }
.ready { display: grid; justify-items: center; text-align: center; gap: 12px; padding: 36px 24px; } .ready > svg { color: var(--g-600); }
.actions { display: flex; gap: 10px; justify-content: center; margin-top: 16px; flex-wrap: wrap; }
.center { text-align: center; } .hint-line { display: flex; gap: 8px; justify-content: center; align-items: center; margin-top: 14px; font-size: .85rem; }
</style>
