<template>
  <div class="login">
    <section class="hero">
      <div class="brand"><BrandMark :size="72" glow /><div><strong>DNSC e-Clearance</strong><small>Davao del Norte State College</small></div></div>
      <div class="pitch">
        <h1>One status.<br />Every office.</h1>
        <p>Skip the paper form and the long lines. Check your clearance from your phone and show a signed slip that office staff can verify in seconds.</p>
        <ul class="floaters" aria-hidden="true">
          <li><span class="dot ok"></span>Library<b>Cleared</b></li>
          <li><span class="dot hold"></span>Accounting<b>On hold</b></li>
          <li><span class="dot ok"></span>Student Affairs<b>Cleared</b></li>
        </ul>
      </div>
      <small class="foot">IT312 Integrative Programming · Synthetic demo data only</small>
    </section>

    <section class="panel">
      <form class="form reveal" id="login-form" @submit.prevent="submit" novalidate>
        <BrandMark class="mobile-logo" :size="64" />
        <div><h2>Welcome back</h2><p class="muted">Sign in with your username and password.</p></div>
        <div class="field">
          <label for="username">Username</label>
          <input id="username" name="username" v-model.trim="username" class="input" autocomplete="username" autocapitalize="none" spellcheck="false" inputmode="text"
            placeholder="e.g. navarro.mark" maxlength="30" required :aria-invalid="!!error" />
        </div>
        <div class="field">
          <label for="password">Password</label>
          <div class="pw">
            <input id="password" name="password" v-model="password" :type="show ? 'text' : 'password'" class="input" autocomplete="current-password" placeholder="Your password" maxlength="200" required :aria-invalid="!!error" />
            <button type="button" class="eye" :aria-label="show ? 'Hide password' : 'Show password'" @click="show = !show"><component :is="show ? EyeOff : Eye" :size="18" /></button>
          </div>
        </div>
        <p v-if="error" class="error-text" role="alert">{{ error }}</p>
        <button class="btn btn-primary btn-block" type="submit" :disabled="busy || !username || !password"><span v-if="busy" class="spinner"></span>{{ busy ? 'Signing in' : 'Sign in' }}</button>
        <p class="help muted">Cannot sign in? Ask your office or the system administrator for help.</p>

        <div v-if="USE_MOCK" class="demo">
          <p class="eyebrow">Demo mode: tap a role, then sign in with any password</p>
          <div class="chips">
            <button v-for="d in demos" :key="d.u" type="button" class="chip" @click="pick(d.u)"><component :is="d.icon" :size="14" />{{ d.label }}</button>
          </div>
        </div>
      </form>
    </section>
  </div>
</template>
<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Eye, EyeOff, UserRound, BookOpen, Wallet, ShieldCheck, Users } from 'lucide-vue-next'
import BrandMark from '../components/BrandMark.vue'
import { useAuth } from '../stores/auth.js'
import { USE_MOCK } from '../api/index.js'

const auth = useAuth(), router = useRouter(), route = useRoute()
const username = ref(''), password = ref(''), show = ref(false), busy = ref(false), error = ref('')
const demos = [
  { u: 'navarro.mark', label: 'Student (cleared)', icon: ShieldCheck },
  { u: 'santos.rhea', label: 'Student (2 holds)', icon: UserRound },
  { u: 'staff_library', label: 'Library', icon: BookOpen },
  { u: 'staff_accounting', label: 'Accounting', icon: Wallet },
  { u: 'staff_affairs', label: 'Student Affairs', icon: Users },
  { u: 'admin1', label: 'Admin', icon: ShieldCheck },
]
function pick(u) { username.value = u; password.value = 'demo'; error.value = '' }

async function submit() {
  error.value = ''
  busy.value = true
  try {
    await auth.login(username.value, password.value)
    const next = typeof route.query.next === 'string' && route.query.next.startsWith('/') && !route.query.next.startsWith('//') ? route.query.next : auth.homePath
    router.replace(next)
  } catch (e) { error.value = e.message } finally { busy.value = false }
}
</script>
<style scoped>
.login { min-height: 100dvh; display: grid; }
.hero { display: none; }
.panel { display: grid; align-content: center; justify-items: center; gap: 22px; padding: 28px 20px; background: radial-gradient(90% 40% at 50% 0%, var(--g-100), transparent 70%), var(--bg); }
.form { width: 100%; max-width: 420px; display: grid; gap: 18px; padding: 28px; background: #fff; border: 1px solid var(--line); border-radius: 26px; box-shadow: var(--shadow-2); }
.mobile-logo { margin-bottom: -4px; }
.pw { position: relative; } .pw .input { padding-right: 48px; }
.eye { position: absolute; right: 6px; top: 6px; width: 36px; height: 36px; border: 0; background: transparent; color: var(--muted); border-radius: 10px; cursor: pointer; display: grid; place-items: center; }
.help { font-size: .86rem; text-align: center; }
.demo { display: grid; gap: 10px; padding-top: 16px; border-top: 1px dashed var(--line); }
.chips { display: flex; flex-wrap: wrap; gap: 6px; }
.chips .chip { border: 1px solid var(--line); background: #fff; cursor: pointer; padding: 6px 11px; transition: all .15s; } .chips .chip:hover { border-color: var(--g-400); background: var(--g-50); color: var(--g-800); }
@media (min-width: 960px) {
  .login { grid-template-columns: 1.05fr 1fr; }
  .mobile-logo { display: none; }
  .hero { display: flex; flex-direction: column; justify-content: space-between; padding: 44px 56px; color: #fff; position: relative; overflow: hidden;
    background: radial-gradient(70% 60% at 85% 10%, rgba(76, 199, 144, .38), transparent 60%), radial-gradient(60% 50% at 0% 100%, rgba(31, 169, 113, .3), transparent 60%), linear-gradient(160deg, var(--g-800), var(--g-950)); }
  .hero::after { content: ''; position: absolute; width: 520px; height: 520px; right: -200px; bottom: -220px; border-radius: 50%; border: 70px solid rgba(255, 255, 255, .05); }
  .brand { display: flex; align-items: center; gap: 14px; } .brand div { display: grid; line-height: 1.15; } .brand small { color: var(--g-300); font-size: .8rem; }
  .pitch { display: grid; gap: 20px; max-width: 470px; z-index: 1; } .pitch h1 { color: #fff; font-size: clamp(2.8rem, 4.4vw, 4.2rem); }
  .pitch p { color: rgba(255, 255, 255, .8); font-size: 1.08rem; }
  .floaters { list-style: none; padding: 0; margin: 10px 0 0; display: grid; gap: 10px; max-width: 320px; }
  .floaters li { display: flex; align-items: center; gap: 12px; padding: 12px 16px; border-radius: 16px; background: rgba(255, 255, 255, .1); backdrop-filter: blur(10px); border: 1px solid rgba(255, 255, 255, .14); font-weight: 600; animation: rise .7s var(--ease) both; }
  .floaters li:nth-child(2) { margin-left: 28px; animation-delay: .12s; } .floaters li:nth-child(3) { margin-left: 8px; animation-delay: .24s; }
  .floaters b { margin-left: auto; font-size: .78rem; opacity: .85; }
  .dot { width: 10px; height: 10px; border-radius: 50%; } .dot.ok { background: var(--g-300); } .dot.hold { background: #ff8a80; }
  .foot { color: rgba(255, 255, 255, .55); z-index: 1; }
}
</style>
