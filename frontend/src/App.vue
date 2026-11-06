<script setup>
import { computed } from 'vue'
import { NAV_ITEMS, useHashRoute, navigate } from './router.js'
import ConvertPage from './pages/ConvertPage.vue'
import HarpTabsPage from './pages/HarpTabsPage.vue'
import AudioPage from './pages/AudioPage.vue'
import OMRPage from './pages/OMRPage.vue'

const route = useHashRoute()
const page = computed(() => route.value)

const pages = { convert: ConvertPage, 'harp-tabs': HarpTabsPage, audio: AudioPage, omr: OMRPage }
</script>

<template>
  <header class="topbar">
    <span class="mark"></span>
    <span class="brand">口琴谱转换引擎</span>
    <button v-for="item in NAV_ITEMS" :key="item.key"
            class="nav-btn" :class="{ active: page === item.key }"
            @click="navigate(item.key)">{{ item.label }}</button>
    <span class="spacer"></span>
    <a href="../website/index.html" target="_blank">工程文档</a>
  </header>
  <main>
    <component :is="pages[page]" />
  </main>
</template>
