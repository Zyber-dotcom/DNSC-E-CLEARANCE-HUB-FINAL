<template>
  <div class="page narrow">
    <div class="page-head reveal"><span class="eyebrow">Registrar report</span><h1>Clearance report</h1><p class="muted">Download every student's clearance status. Choose the format and who to include.</p></div>

    <div class="stack" id="registrar-report-card">
      <section class="card card-pad reveal" style="--i:1">
        <h3>Format</h3>
        <div class="formats" role="radiogroup" aria-label="Report format">
          <button v-for="f in formats" :key="f.value" type="button" role="radio" :aria-checked="format === f.value" class="fmt" :class="{ on: format === f.value }" :id="`report-download-${f.value}`" @click="format = f.value">
            <component :is="f.icon" :size="22" /><b>{{ f.label }}</b><small>{{ f.hint }}</small>
          </button>
        </div>
      </section>

      <section class="card card-pad reveal" style="--i:2">
        <div class="field"><label for="report-status">Include</label>
          <select id="report-status" v-model="status" class="input"><option value="">Every student</option><option value="HOLD">Only students on hold</option><option value="CLEARED">Only cleared students</option></select></div>
      </section>

      <section class="card card-pad reveal" style="--i:3">
        <div class="row between">
          <div><h3>Mask student numbers</h3><p class="muted small">Masked numbers look like <span class="mono">2026-***45</span>. Names stay in the file.</p></div>
          <button type="button" id="report-masked" class="switch" role="switch" :aria-checked="masked" aria-label="Mask student numbers" :class="{ on: masked }" @click="masked = !masked"><i></i></button>
        </div>
        <p v-if="!masked" class="warn" role="note"><TriangleAlert :size="17" />Full student numbers are personal data (RA 10173). Do not post this file. The download is recorded in the audit log.</p>
      </section>

      <section class="card card-pad reveal" style="--i:4">
        <h3>What is in the file</h3>
        <p class="muted small">student_id, name, program_code, year_level, registrar_status, overall_status, library_status, accounting_status, student_affairs_status, hold_count, hold_offices</p>
      </section>

      <button class="btn btn-primary btn-block big" :disabled="busy" @click="download"><span v-if="busy" class="spinner"></span><Download v-else :size="19" />{{ busy ? 'Preparing report' : `Download ${format.toUpperCase()}` }}</button>
    </div>
  </div>
</template>
<script setup>
import { ref } from 'vue'
import { Download, FileJson, FileSpreadsheet, FileCode2, TriangleAlert } from 'lucide-vue-next'
import { api } from '../api/index.js'
import { useToast } from '../stores/toast.js'
import { downloadBlob } from '../utils/format.js'

const toast = useToast()
const formats = [
  { value: 'csv', label: 'CSV', hint: 'Opens in Excel', icon: FileSpreadsheet },
  { value: 'json', label: 'JSON', hint: 'For other systems', icon: FileJson },
  { value: 'xml', label: 'XML', hint: 'For office systems', icon: FileCode2 },
]
const format = ref('csv'), status = ref(''), masked = ref(true), busy = ref(false)

async function download() {
  busy.value = true
  try {
    const { blob, filename } = await api.report({ format: format.value, status: status.value, masked: String(masked.value) })
    downloadBlob(blob, filename)
    toast.ok('Report downloaded')
  } catch (e) { toast.fail(e.message) } finally { busy.value = false }
}
</script>
<style scoped>
.narrow { max-width: 640px; } .small { font-size: .86rem; margin-top: 4px; }
.formats { display: grid; grid-template-columns: repeat(3, 1fr); gap: 10px; margin-top: 14px; }
.fmt { display: grid; justify-items: start; gap: 3px; padding: 14px; border-radius: 16px; border: 1.5px solid var(--line); background: #fff; cursor: pointer; text-align: left; transition: all .2s var(--ease); color: var(--ink-2); }
.fmt small { color: var(--muted); font-size: .76rem; } .fmt svg { color: var(--g-600); margin-bottom: 6px; }
.fmt:hover { border-color: var(--g-400); } .fmt.on { border-color: var(--g-600); background: var(--g-50); box-shadow: 0 0 0 3px rgba(31, 169, 113, .14); }
select.input { appearance: auto; }
.switch { flex: none; width: 54px; height: 32px; border-radius: 999px; border: 0; background: var(--line); position: relative; cursor: pointer; transition: background .2s; }
.switch i { position: absolute; left: 3px; top: 3px; width: 26px; height: 26px; border-radius: 50%; background: #fff; box-shadow: var(--shadow-1); transition: transform .25s var(--ease); }
.switch.on { background: var(--g-600); } .switch.on i { transform: translateX(22px); }
.warn { display: flex; gap: 10px; margin-top: 14px; padding: 12px 14px; background: var(--warn-bg); color: var(--warn); border-radius: 14px; font-size: .88rem; font-weight: 600; }
.big { min-height: 54px; font-size: 1rem; }
@media (max-width: 420px) { .formats { grid-template-columns: 1fr; } }
</style>
