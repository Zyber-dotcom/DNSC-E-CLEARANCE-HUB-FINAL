<template>
  <AppShell v-if="showShell"><RouterView v-slot="{ Component, route }"><Transition name="page" mode="out-in"><component :is="Component" :key="route.path" /></Transition></RouterView></AppShell>
  <RouterView v-else />
  <ToastHost />
</template>
<script setup>
import { computed } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import AppShell from './components/AppShell.vue'
import ToastHost from './components/ToastHost.vue'
import { useAuth } from './stores/auth.js'

const auth = useAuth()
const route = useRoute()
const showShell = computed(() => auth.isAuthed && route.name !== 'login' && route.name !== 'notfound')
</script>
<style>
.page-enter-active, .page-leave-active { transition: opacity .18s ease, transform .25s var(--ease); }
.page-enter-from { opacity: 0; transform: translateY(8px); } .page-leave-to { opacity: 0; }
</style>
