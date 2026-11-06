<script setup>
import { computed, ref } from 'vue'
import TopBar from './components/TopBar.vue'
import InterchangeDrawer from './components/InterchangeDrawer.vue'
import MidiPage from './pages/MidiPage.vue'
import ImagePage from './pages/ImagePage.vue'
import AudioPage from './pages/AudioPage.vue'
import { useHashRoute } from './router.js'

const { route, drawer, navigate, openDrawer, closeDrawer } = useHashRoute()
const pages = { midi: MidiPage, image: ImagePage, audio: AudioPage }
const currentPage = computed(() => pages[route.value] || MidiPage)
const appliedResult = ref(null)

function setDrawer(open) {
  if (open) openDrawer()
  else closeDrawer()
}

function consumeApplied() {
  appliedResult.value = null
}
</script>

<template>
  <TopBar :route="route" :drawer-open="drawer" @navigate="navigate" @open-interchange="openDrawer" />
  <main class="app-main">
    <component
      :is="currentPage"
      :key="route"
      :applied-result="appliedResult"
      @consume-applied="consumeApplied"
      @open-interchange="openDrawer"
    />
  </main>
  <InterchangeDrawer :open="drawer" @update:open="setDrawer" @apply="appliedResult = $event" />
</template>
