<script setup>
defineProps({
  kicker: { type: String, default: '' },
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
})
</script>

<template>
  <section class="page-shell">
    <header class="page-head">
      <div class="page-heading">
        <span v-if="kicker" class="kicker">{{ kicker }}</span>
        <h1>{{ title }}</h1>
        <p v-if="subtitle">{{ subtitle }}</p>
      </div>
      <div class="page-head-actions"><slot name="actions" /></div>
    </header>
    <div class="page-grid">
      <div class="page-main"><slot /></div>
      <aside v-if="$slots.aside" class="page-aside"><slot name="aside" /></aside>
    </div>
  </section>
</template>

<style scoped>
.page-shell { max-width: 1180px; margin: 0 auto; padding: 26px 20px 96px; }
.page-head { display: flex; align-items: flex-end; justify-content: space-between; gap: 16px; margin-bottom: 20px; }
.page-heading { display: grid; gap: 3px; }
.kicker { font-size: 11px; letter-spacing: .16em; text-transform: uppercase; color: var(--accent-strong); font-weight: 700; }
h1 { font-size: clamp(22px, 3.4vw, 30px); line-height: 1.25; letter-spacing: -.01em; color: #063b2c; }
p { color: var(--text-soft); font-size: 13.5px; max-width: 720px; line-height: 1.65; }
.page-head-actions { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.page-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.page-grid:has(.page-aside) { grid-template-columns: minmax(0, 1fr) 280px; }
.page-main { min-width: 0; display: grid; gap: 16px; align-content: start; }
.page-aside { display: grid; gap: 14px; align-content: start; }
@media (max-width: 900px) {
  .page-grid:has(.page-aside) { grid-template-columns: minmax(0, 1fr); }
  .page-head { align-items: flex-start; flex-direction: column; }
}
@media (max-width: 700px) {
  .page-shell { padding: 18px 14px 96px; }
}
</style>
