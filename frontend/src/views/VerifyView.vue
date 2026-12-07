<template>
  <div class="page narrow">
    <div class="page-head reveal"><span class="eyebrow">Office counter</span><h1>Verify a clearance slip</h1><p class="muted">Scan the QR code on the student's slip, or paste the slip token. The Hub checks the signature, the expiry and the live clearance status.</p></div>

    <form class="card card-pad stack reveal" style="--i:1" id="verify-slip-form" @submit.prevent="check(input)">
      <div class="field"><label for="verify-slip-token">Slip token</label>
        <textarea id="verify-slip-token" v-model.trim="input" class="input mono token" rows="3" placeholder="Paste the token, or scan the QR code" spellcheck="false" autocomplete="off" maxlength="600" :aria-invalid="!!localError"></textarea>
        <span v-if="localError" class="error-text" role="alert">{{ localError }}</span>
        <span v-else class="hint">The short code (DNSC-XXXX-XXXX) is only for matching. Verify with the QR code or the token.</span></div>
      <div class="row wrap">
        <button class="btn btn-primary" type="submit" :disabled="busy || !input"><span v-if="busy" class="spinner"></span><BadgeCheck v-else :size="18" />Verify</button>
        <div v-if="canUseCamera" class="btn-group">
          <button type="button" class="btn btn-soft" @click="scanning ? stopScan() : startScan()"><Camera :size="18" />{{ scanning ? 'Stop camera' : 'Scan with camera' }}</button>
        </div>
        <div v-else class="btn-group">
          <button type="button" class="btn btn-soft" @click="showFilePicker"><Upload :size="18" />Attach file</button>
        </div>
      </div>
      <div v-show="scanning" class="cam"><video ref="video" playsinline muted></video><span class="frame"></span></div>
      <input type="file" ref="fileInput" accept="image/*" style="display: none;" @change="handleFileSelect" />
      <p v-if="scanError" class="error-text" role="alert">{{ scanError }}</p>
    </form>

    <section v-if="result" class="result card reveal" :class="tone" role="status" aria-live="polite">
      <span class="big"><component :is="result.valid ? ShieldCheck : ShieldAlert" :size="34" /></span>
      <h2>{{ headline }}</h2>
      <p>{{ result.message }}</p>
      <dl v-if="result.student_id">
        <div><dt>Student</dt><dd>{{ displayName(result.name) }}</dd></div>
        <div><dt>Number</dt><dd class="mono">{{ result.student_id }}</dd></div>
        <div><dt>Program</dt><dd>{{ result.program_code }} Year {{ result.year_level }}</dd></div>
        <div><dt>Code on the slip</dt><dd class="mono">{{ result.short_code }}</dd></div>
        <div><dt>Issued</dt><dd>{{ fmtDateTime(result.issued_at) }}</dd></div>
        <div><dt>Valid until</dt><dd>{{ fmtDateTime(result.expires_at) }}</dd></div>
      </dl>
      <ul v-if="result.student_id" class="offs">
        <li v-for="o in result.offices" :key="o.office_code">
          <span>{{ o.office_name }}</span>
          <StatusBadge :status="o.status" />
        </li>
      </ul>
    </section>
  </div>
</template>
<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { BadgeCheck, Camera, ShieldAlert, ShieldCheck, Upload } from 'lucide-vue-next'
import StatusBadge from '../components/StatusBadge.vue'
import { api } from '../api/index.js'
import { displayName, fmtDateTime } from '../utils/format.js'

const TOKEN_RE = /^[A-Za-z0-9_-]{20,400}\.[0-9a-f]{64}$/ // the same shape the Hub accepts (app/slip.py)
const input = ref(''), busy = ref(false), result = ref(null), localError = ref('')
const scanning = ref(false), scanError = ref(''), video = ref(null)
const fileInput = ref(null)
let stream, raf
// Check for BarcodeDetector (may not be available in all browsers like Firefox, Safari)
const hasBarcodeDetector = typeof window !== 'undefined' && 'BarcodeDetector' in window && typeof window.BarcodeDetector === 'function'
// Can use camera on HTTPS or localhost with getUserMedia
const canUseCamera = hasBarcodeDetector && !!navigator.mediaDevices?.getUserMedia
const canScan = canUseCamera // deprecated, use canUseCamera

async function decodeFromImage(bitmap) {
  // Try BarcodeDetector first
  if (hasBarcodeDetector) {
    try {
      const detector = new window.BarcodeDetector({ formats: ['qr_code'] })
      const codes = await detector.detect(bitmap)
      if (codes.length) return codes[0].rawValue
    } catch {
      // Fall through to jsQR fallback
    }
  }
  // Fallback to jsQR
  try {
    const jsQR = (await import('jsqr')).default
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d')
    // Get image dimensions
    const width = bitmap.width || (bitmap.data?.width) || 0
    const height = bitmap.height || (bitmap.data?.height) || 0
    canvas.width = width
    canvas.height = height
    // Draw the bitmap to canvas
    if (bitmap instanceof ImageBitmap) {
      ctx.drawImage(bitmap, 0, 0, width, height)
    } else if (bitmap.data) {
      // Canvas ImageBitmap
      ctx.drawImage(bitmap, 0, 0)
    }
    const imageData = ctx.getImageData(0, 0, width, height)
    const code = jsQR(imageData.data, width, height)
    return code ? code.data : null
  } catch {
    return null
  }
}

const headline = computed(() => {
  const r = result.value
  if (r.status === 'VALID') return 'Genuine and cleared'
  if (r.status === 'REVOKED_HOLD') return 'No longer valid'
  if (r.code === 'SLIP_EXPIRED') return 'Slip expired'
  return 'Not a genuine slip'
})
const tone = computed(() => (result.value.valid ? 'good' : result.value.status === 'REVOKED_HOLD' || result.value.code === 'SLIP_EXPIRED' ? 'warn' : 'bad'))

async function check(raw) {
  localError.value = ''
  const token = (raw || '').trim()
  if (!TOKEN_RE.test(token)) { localError.value = 'That does not look like a slip token. Scan the QR code or paste the whole token.'; result.value = null; return }
  busy.value = true; result.value = null
  try { result.value = await api.verifySlip(token) }
  catch (e) { result.value = { valid: false, code: e.code, message: e.message } } finally { busy.value = false }
}

async function startScan() {
  scanError.value = ''
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'environment' } })
    scanning.value = true
    video.value.srcObject = stream
    await video.value.play()
    const tick = async () => {
      if (!scanning.value) return
      try {
        // Use BarcodeDetector if available
        if (hasBarcodeDetector) {
          const detector = new window.BarcodeDetector({ formats: ['qr_code'] })
          const codes = await detector.detect(video.value)
          if (codes.length) { input.value = codes[0].rawValue; stopScan(); check(input.value); return }
        } else {
          // Fallback: capture frame and decode with jsQR
          const canvas = document.createElement('canvas')
          canvas.width = video.value.videoWidth
          canvas.height = video.value.videoHeight
          const ctx = canvas.getContext('2d')
          ctx.drawImage(video.value, 0, 0, canvas.width, canvas.height)
          canvas.toBlob(async (blob) => {
            if (!blob) return
            const bitmap = await createImageBitmap(blob)
            const token = await decodeFromImage(bitmap)
            if (token) { input.value = token; stopScan(); check(token); return }
            // Retry next frame
            if (scanning.value) raf = requestAnimationFrame(tick)
          }, 'image/jpeg', 0.8)
          return
        }
      } catch { /* this frame failed; try the next one */ }
      raf = requestAnimationFrame(tick)
    }
    tick()
  } catch (e) {
    scanError.value = 'The camera is not available. Allow camera access (the site needs HTTPS) or paste the token or attach a file instead.'
    scanning.value = false
  }
}

function stopScan() {
  scanning.value = false
  cancelAnimationFrame(raf)
  stream?.getTracks().forEach((t) => t.stop())
  stream = null
}

function showFilePicker() {
  scanError.value = ''
  fileInput.value?.click()
}

async function handleFileSelect(event) {
  const file = event.target.files?.[0]
  if (!file) return

  // Check file size (limit to 10 MB)
  if (file.size > 10 * 1024 * 1024) {
    scanError.value = 'File is too large. Maximum size is 10 MB.'
    fileInput.value = ''
    return
  }

  // Check file type
  const imageTypes = ['image/png', 'image/jpeg', 'image/webp', 'image/gif']
  if (!imageTypes.includes(file.type)) {
    scanError.value = 'Please select an image file (PNG, JPEG, or WebP).'
    fileInput.value = ''
    return
  }

  try {
    // Create bitmap from the image file
    const bitmap = await createImageBitmap(file)
    const token = await decodeFromImage(bitmap)
    if (!token) {
      scanError.value = 'No QR code found in this image. Try taking a photo with good lighting, ensuring the QR code fills most of the frame, and the image is not blurry or skewed.'
      fileInput.value = ''
      return
    }
    input.value = token
    await check(token)
  } catch (e) {
    scanError.value = 'Could not read the image file. Please try again with a clearer photo or use the token method.'
  } finally {
    fileInput.value = ''
  }
}

onBeforeUnmount(stopScan)
</script>
<style scoped>
.narrow { max-width: 600px; } .token { word-break: break-all; }
.cam { position: relative; border-radius: 18px; overflow: hidden; background: #000; aspect-ratio: 4/3; } .cam video { width: 100%; height: 100%; object-fit: cover; }
.frame { position: absolute; inset: 18%; border: 3px solid rgba(255, 255, 255, .85); border-radius: 22px; box-shadow: 0 0 0 999px rgba(0, 0, 0, .35); }
.result { margin-top: 18px; padding: 28px 24px; display: grid; justify-items: center; text-align: center; gap: 8px; }
.big { width: 68px; height: 68px; border-radius: 22px; display: grid; place-items: center; margin-bottom: 4px; }
.good { background: linear-gradient(160deg, var(--g-50), #fff); border-color: var(--g-300); } .good .big { background: var(--g-500); color: #fff; } .good h2 { color: var(--g-800); }
.warn { background: var(--warn-bg); border-color: #f2d7a0; } .warn .big { background: var(--warn); color: #fff; }
.bad { background: var(--hold-bg); border-color: #f4c7c3; } .bad .big { background: var(--hold); color: #fff; } .bad h2 { color: var(--hold-ink); }
dl { display: grid; gap: 8px; width: 100%; margin: 12px 0 0; text-align: left; padding: 14px 16px; background: rgba(255, 255, 255, .7); border-radius: 16px; }
dl div { display: flex; justify-content: space-between; gap: 12px; } dt { color: var(--muted); font-size: .86rem; } dd { margin: 0; font-weight: 600; text-align: right; overflow-wrap: anywhere; }
.offs { list-style: none; margin: 8px 0 0; padding: 0; width: 100%; display: grid; gap: 6px; } .offs li { display: flex; justify-content: space-between; align-items: center; padding: 8px 14px; border-radius: 12px; background: rgba(255, 255, 255, .7); font-size: .9rem; font-weight: 600; }
</style>