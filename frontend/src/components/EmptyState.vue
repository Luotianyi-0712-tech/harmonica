<script setup>
defineProps({
  title: { type: String, default: '还没有结果' },
  hint: { type: String, default: '' },
  tone: { type: String, default: 'neutral' },
})
</script>

<template>
  <div class="empty-state" :data-tone="tone">
    <div class="empty-mark" aria-hidden="true">
      <svg viewBox="0 0 48 48" width="44" height="44" fill="none">
        <rect x="6" y="14" width="36" height="20" rx="6" stroke="currentColor" stroke-width="2" />
        <path d="M12 20h24M12 26h24" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
        <circle cx="18" cy="23" r="2.4" fill="currentColor" />
        <circle cx="30" cy="23" r="2.4" fill="currentColor" />
      </svg>
    </div>
    <h3>{{ title }}</h3>
    <p v-if="hint">{{ hint }}</p>
    <div class="empty-actions"><slot /></div>
  </div>
</template>

<style scoped>
.empty-state { text-align: center; padding: 36px 20px; color: var(--text-faint); border: 1px dashed var(--border); border-radius: 12px; background: var(--surface); }
.empty-mark { color: var(--accent-strong); opacity: .55; margin-bottom: 6px; }
h3 { font-size: 16px; color: var(--text-soft); margin-bottom: 4px; }
p { font-size: 13px; max-width: 520px; margin: 0 auto 12px; line-height: 1.7; }
.empty-actions { display: flex; justify-content: center; gap: 8px; flex-wrap: wrap; }
</style>
