<script setup>
import { computed, ref, watch } from 'vue'
import PageShell from '../components/PageShell.vue'
import SourceImagePanel from '../components/SourceImagePanel.vue'
import AsyncJobCard from '../components/AsyncJobCard.vue'
import CorrectionEditor from '../components/CorrectionEditor.vue'
import ParamBar from '../components/ParamBar.vue'
import ResultWorkbench from '../components/ResultWorkbench.vue'
import { useOptions } from '../composables/useOptions.js'
import { useSession } from '../composables/useSession.js'
import { useJob } from '../composables/useJob.js'
import { downloadBlob } from '../api.js'

const props = defineProps({ appliedResult: { type: Object, default: null } })
const emit = defineEmits(['consume-applied', 'open-interchange', 'error'])

const { options } = useOptions()
const session = useSession({ options })
const job = useJob()
const lastForm = ref(null)
const correctionOpen = ref(false)

const voices = computed(() => session.result.value?.score?.voices || [])
const busy = computed(() => job.active.value || session.loading.value)
const omr = computed(() => session.result.value?.omr || null)
const lowConfidence = computed(() => omr.value?.low_confidence || [])
const omrText = computed(() => omr.value?.jianpu_text || '')
const omrEngine = computed(() => [omr.value?.engine, omr.value?.notation, omr.value?.pages ? `第 ${omr.value?.page || 1}/${omr.value.pages} 页` : ''].filter(Boolean).join(' · '))

watch(() => props.appliedResult, (value) => {
  if (!value) return
  session.adoptResult(value)
  emit('consume-applied')
})

watch(() => job.status.value, (status) => {
  if (status === 'succeeded' && job.result.value) {
    session.adoptResult(job.result.value)
    correctionOpen.value = true
  }
})

function submit(form) {
  lastForm.value = form
  session.reset()
  correctionOpen.value = false
  job.start('omr', form)
}

function retry() {
  if (lastForm.value) job.start('omr', lastForm.value)
}

function downloadMusicXml() {
  if (!omr.value?.musicxml) return
  const stem = (session.result.value?.input?.name || 'score').replace(/\.[^.]+$/, '')
  downloadBlob(new Blob([omr.value.musicxml], { type: 'application/vnd.recordare.musicxml+xml' }), `${stem}.musicxml`)
}

async function copyOmrText() {
  try { await navigator.clipboard.writeText(omrText.value) } catch (_) { /* clipboard may be unavailable */ }
}

async function applyCorrections(patch) {
  await session.applyCorrections(patch)
  correctionOpen.value = false
}
</script>

<template>
  <PageShell kicker="Page 02 / IMAGE" title="图片 → 口琴谱"
             subtitle="五线谱或简谱照片 / PDF 自动识别，先得到可编辑中间谱，人工校正后再映射到三种琴型。">
    <template #actions>
      <button class="ghost" type="button" @click="emit('open-interchange')">口琴谱互转</button>
    </template>

    <SourceImagePanel :busy="busy" :options="options" @submit="submit" @clear="job.reset(); session.reset()" />
    <AsyncJobCard v-if="job.kind.value" :job="job" @retry="retry" />

    <ParamBar :options="options" :voices="voices" @change="session.setOptions" />


    <ResultWorkbench
      :session="session"
      empty-title="上传一张五线谱或简谱图片"
      empty-hint="支持 JPG/PNG/PDF；识别是异步任务，完成后可左图右表校正。"
      @open-interchange="emit('open-interchange')"
      @error="emit('error', $event)"
    >
      <template #after-score>
        <section v-if="omr" class="omr-summary" data-testid="omr-summary">
          <header>
            <strong>识别中间结果</strong>
            <span>{{ omrEngine }}</span>
            <span v-if="lowConfidence.length" class="low-chip">低置信 {{ lowConfidence.length }} 处</span>
          </header>
          <div class="omr-actions">
            <button v-if="omr.musicxml" class="ghost" type="button" @click="downloadMusicXml">下载 MusicXML</button>
            <button v-if="omrText" class="ghost" type="button" @click="copyOmrText">复制简谱文本</button>
          </div>
          <details v-if="omrText">
            <summary>查看识别简谱文本（可直接校对）</summary>
            <pre>{{ omrText }}</pre>
          </details>
        </section>
        <CorrectionEditor v-if="correctionOpen && session.result.value" :result="session.result.value"
                      :busy="session.loading.value" @apply="applyCorrections"
                      @cancel="correctionOpen = false" />
        <button v-else-if="session.result.value" class="ghost correction-toggle"
                type="button" @click="correctionOpen = true">打开人工校正</button>
      </template>
    </ResultWorkbench>
  </PageShell>
</template>

<style scoped>
.correction-toggle { justify-self: start; }
.omr-summary { border: 1px solid var(--accent-border); background: var(--accent-pale); border-radius: 10px; padding: 9px 12px; font-size: 11.5px; color: #065f46; }
.omr-summary header { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.omr-summary header span { color: #047857; font-size: 11px; }
.low-chip { color: #92400e !important; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 999px; padding: 0 7px; }
.omr-actions { display: flex; gap: 6px; margin-top: 6px; flex-wrap: wrap; }
.omr-actions .ghost { padding: 3px 9px; font-size: 10.5px; }
.omr-summary details { margin-top: 6px; color: #065f46; }
.omr-summary pre { max-height: 160px; overflow: auto; background: #fff; border: 1px solid var(--accent-border); border-radius: 6px; padding: 7px; margin-top: 4px; font-size: 10.5px; color: var(--text-soft); }
</style>
