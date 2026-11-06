<script setup>
defineProps({
  lines: { type: Number, default: 4 },
  height: { type: String, default: '14px' },
  title: { type: String, default: '正在加载…' },
})
</script>

<template>
  <div class="skeleton" role="status" aria-live="polite">
    <div class="skeleton-head">
      <span class="skeleton-title">{{ title }}</span>
      <span class="skeleton-bar short" />
    </div>
    <div v-for="i in lines" :key="i" class="skeleton-bar" :style="{ height, width: `${92 - i * 7}%` }" />
  </div>
</template>

<style scoped>
.skeleton { background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 18px; display: grid; gap: 10px; }
.skeleton-head { display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px; }
.skeleton-title { font-size: 13px; color: var(--text-faint); }
.skeleton-bar { display: block; height: 14px; border-radius: 6px; background: linear-gradient(90deg, #eef2f1 25%, #f7faf9 50%, #eef2f1 75%); background-size: 200% 100%; animation: shimmer 1.4s infinite; }
.skeleton-bar.short { width: 42px; }
@keyframes shimmer { from { background-position: 200% 0; } to { background-position: -200% 0; } }
</style>
