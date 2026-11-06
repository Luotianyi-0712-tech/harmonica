<script setup>
import { ref } from 'vue'
import { EXPORT_FORMATS } from '../constants.js'
import { downloadBlob as defaultDownload, exportResult as defaultExport } from '../api.js'

const props = defineProps({
  result: { type: Object, default: null },
  canExport: { type: Boolean, default: true },
  reason: { type: String, default: '' },
  options: { type: Object, default: () => ({}) },
  exporter: { type: Function, default: null },
  downloader: { type: Function, default: null },
})
const emit = defineEmits(['exported', 'error'])

const open = ref(false)
const busy = ref('')
const toast = ref('')
const error = ref(null)

function toggle() {
  if (!props.canExport) return
  open.value = !open.value
}

async function run(format) {
  if (!props.canExport || busy.value) return
  busy.value = format
  error.value = null
  open.value = false
  try {
    const exporter = props.exporter || defaultExport
    const downloader = props.downloader || defaultDownload
    const output = await exporter({
      result_id: props.result?.result_id,
      result: props.result,
      score: props.result?.score,
      format,
      options: props.options,
    })
    if (!output || !output.blob) throw new Error('导出结果为空')
    downloader(output.blob, output.filename || `harp-tab.${format}`)
    toast.value = `已导出 ${EXPORT_FORMATS.find((f) => f.value === format)?.label || format}`
    emit('exported', { format, filename: output.filename })
    setTimeout(() => { toast.value = '' }, 2400)
  } catch (err) {
    error.value = { code: err?.code || 'ERR_EXPORT', message: err?.message || '导出失败' }
    emit('error', error.value)
  } finally {
    busy.value = ''
  }
}
</script>

<template>
  <div class="export-menu" data-testid="export-menu">
    <button class="primary export-btn" type="button" :disabled="!canExport"
            data-testid="export-toggle" @click="toggle">
      导出 <span aria-hidden="true">▾</span>
      <span v-if="busy" class="spinner" aria-hidden="true"></span>
    </button>
    <div v-if="open" class="export-pop" role="menu">
      <button v-for="format in EXPORT_FORMATS" :key="format.value" type="button"
              role="menuitem" :disabled="Boolean(busy)" @click="run(format.value)">
        <span>{{ format.label }}</span>
        <code>.{{ format.ext }}</code>
      </button>
    </div>
    <p v-if="!canExport && reason" class="export-gate">{{ reason }}</p>
    <p v-if="toast" class="export-toast">{{ toast }}</p>
    <p v-if="error" class="export-error">{{ error.message }}</p>
  </div>
</template>

<style scoped>
.export-menu { position: relative; display: inline-flex; flex-direction: column; align-items: flex-end; gap: 3px; }
.export-btn { display: inline-flex; align-items: center; gap: 6px; }
.spinner { width: 10px; height: 10px; border: 2px solid rgba(255,255,255,.4); border-top-color: #fff; border-radius: 50%; animation: spin .8s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.export-pop { position: absolute; right: 0; top: calc(100% + 6px); z-index: 30; min-width: 180px; display: grid; padding: 5px; background: var(--surface); border: 1px solid var(--border); border-radius: 10px; box-shadow: 0 12px 30px rgba(0,0,0,.12); }
.export-pop button { display: flex; justify-content: space-between; gap: 12px; padding: 8px 10px; border: none; background: none; border-radius: 6px; font-family: inherit; font-size: 13px; color: var(--text-soft); cursor: pointer; text-align: left; }
.export-pop button:hover { background: var(--accent-pale); color: var(--accent-strong); }
.export-pop code { font-size: 10px; color: var(--text-faint); }
.export-gate, .export-error { font-size: 10.5px; color: #b45309; max-width: 220px; text-align: right; }
.export-error { color: var(--danger); }
.export-toast { font-size: 10.5px; color: var(--accent-strong); }
@media (max-width: 700px) {
  .export-menu { align-items: stretch; }
  .export-pop { position: fixed; left: 14px; right: 14px; bottom: 70px; top: auto; }
  .export-gate, .export-error { text-align: left; max-width: none; }
}
</style>
