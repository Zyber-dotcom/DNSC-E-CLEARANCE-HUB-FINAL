<template>
  <article class="ticket">
    <header>
      <div class="brand"><BrandMark :size="40" /><div><strong>DNSC e-Clearance</strong><small>Official digital clearance slip</small></div></div>
      <span class="chip chip-ok"><BadgeCheck :size="14" /> Cleared</span>
    </header>
    <div class="person">
      <span class="eyebrow">Student</span>
      <h2>{{ displayName(slip.name) }}</h2>
      <p class="muted">{{ slip.program_code }} · Year {{ slip.year_level }} · <span class="mono">{{ maskId(slip.student_id) }}</span></p>
    </div>
    <div class="perf" aria-hidden="true"><i class="notch l"></i><i class="notch r"></i><span></span></div>
    <div class="qr">
      <img v-if="qrSrc" :src="qrSrc" alt="QR code. Office staff scan it to verify this clearance slip." width="200" height="200" />
      <SkeletonBlock v-else h="200px" w="200px" />
      <div class="code">
        <span class="eyebrow">Verification code</span>
        <button type="button" class="mono big no-print" :aria-label="`Copy code ${slip.short_code}`" @click="copy(slip.short_code, 'Code copied')">{{ slip.short_code }}<Copy :size="15" /></button>
        <span class="mono big only-print">{{ slip.short_code }}</span>
      </div>
    </div>
    <footer>
      <div><span class="eyebrow">Issued</span><p>{{ fmtDateTime(slip.issued_at) }}</p></div>
      <div><span class="eyebrow">Valid until</span><p>{{ fmtDateTime(slip.expires_at) }}</p></div>
    </footer>
  </article>
</template>
<script setup>
import { ref, watchEffect } from 'vue'
import { BadgeCheck, Copy } from 'lucide-vue-next'
import BrandMark from './BrandMark.vue'
import SkeletonBlock from './SkeletonBlock.vue'
import { displayName, fmtDateTime, maskId } from '../utils/format.js'
import { useToast } from '../stores/toast.js'

const props = defineProps({ slip: { type: Object, required: true } })
const toast = useToast()
const qrSrc = ref('')

// The Hub sends a ready-made SVG QR code (app/qr.py). It is shown as an <img> data URI, so the SVG can never run code.
watchEffect(async () => {
  const s = props.slip
  if (s.qr_svg) { qrSrc.value = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(s.qr_svg); return }
  const QRCode = (await import('qrcode')).default // demo mode only
  qrSrc.value = await QRCode.toDataURL(s.token, { margin: 1, width: 400, errorCorrectionLevel: 'M', color: { dark: '#073b2a', light: '#ffffff' } })
})
async function copy(text, done) {
  try { await navigator.clipboard.writeText(text); toast.ok(done) } catch { toast.fail('Could not copy. Select the text and copy it by hand.') }
}
defineExpose({ copy })
</script>
<style scoped>
.ticket { --notch: 14px; position: relative; max-width: 380px; margin: 0 auto; background: #fff; border-radius: 26px; border: 1px solid var(--line); box-shadow: var(--shadow-2); overflow: hidden; animation: rise .6s var(--ease) both; }
.ticket::before { content: ''; display: block; height: 8px; background: linear-gradient(90deg, var(--g-500), var(--g-800)); }
header { display: flex; justify-content: space-between; align-items: center; padding: 16px 20px 6px; gap: 10px; }
.brand { display: flex; align-items: center; gap: 10px; } .brand div { display: grid; line-height: 1.15; } .brand strong { font: 700 .98rem var(--font-display); } .brand small { color: var(--muted); font-size: .74rem; }
.person { padding: 12px 22px 20px; display: grid; gap: 4px; } .person h2 { font-size: 1.5rem; overflow-wrap: anywhere; }
.perf { position: relative; height: 0; } .perf span { position: absolute; left: 24px; right: 24px; border-top: 2px dashed var(--line); top: 0; }
.notch { position: absolute; top: calc(var(--notch) / -1); width: calc(var(--notch) * 2); height: calc(var(--notch) * 2); border-radius: 50%; background: var(--bg); border: 1px solid var(--line); }
.notch.l { left: calc(var(--notch) / -1); } .notch.r { right: calc(var(--notch) / -1); }
.qr { display: grid; justify-items: center; gap: 14px; padding: 28px 22px 18px; }
.qr img { border-radius: 16px; border: 1px solid var(--line-2); padding: 8px; background: #fff; }
.code { display: grid; justify-items: center; gap: 4px; }
.big { border: 0; background: var(--g-50); color: var(--g-900); padding: 9px 16px; border-radius: 12px; letter-spacing: .12em; font-weight: 700; font-size: 1.05rem; display: inline-flex; gap: 10px; align-items: center; cursor: pointer; }
.only-print { display: none; }
footer { display: flex; justify-content: space-between; gap: 12px; padding: 14px 22px 22px; background: var(--g-50); } footer p { font-weight: 600; font-size: .88rem; }
</style>
