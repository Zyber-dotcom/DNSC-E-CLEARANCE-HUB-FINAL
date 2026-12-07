import { createApp } from 'vue'
import { createPinia } from 'pinia'
import '@fontsource/bricolage-grotesque/600.css'
import '@fontsource/bricolage-grotesque/700.css'
import '@fontsource/public-sans/400.css'
import '@fontsource/public-sans/600.css'
import '@fontsource/public-sans/700.css'
import './assets/main.css'
import App from './App.vue'
import router from './router/index.js'
import { useAuth } from './stores/auth.js'
import { useToast } from './stores/toast.js'
import { setUnauthorizedHandler } from './api/http.js'

const app = createApp(App)
const pinia = createPinia()
app.use(pinia).use(router)

// An expired or revoked session anywhere sends the person back to sign in.
setUnauthorizedHandler((message) => {
  const auth = useAuth()
  if (!auth.session) return
  auth.clear()
  useToast().fail(message || 'Your session ended. Please sign in again.')
  router.replace({ name: 'login' })
})

app.mount('#app')
