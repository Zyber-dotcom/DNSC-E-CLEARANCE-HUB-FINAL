import { defineStore } from 'pinia'

let id = 0
export const useToast = defineStore('toast', {
  state: () => ({ items: [] }),
  actions: {
    push(message, kind = 'ok', ms = 4200) {
      const t = { id: ++id, message, kind }
      this.items.push(t)
      setTimeout(() => this.dismiss(t.id), ms)
    },
    ok(m) { this.push(m, 'ok') },
    fail(m) { this.push(m, 'fail', 6000) },
    dismiss(i) { this.items = this.items.filter((t) => t.id !== i) },
  },
})
