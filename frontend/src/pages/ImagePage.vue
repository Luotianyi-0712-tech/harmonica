<script setup>
import { computed, ref, watch } from 'vue'
import PageShell from '../components/PageShell.vue'
import ScoreSitePanel from '../components/ScoreSitePanel.vue'
import MultiImageInput from '../components/MultiImageInput.vue'
import AsyncJobCard from '../components/AsyncJobCard.vue'
import CorrectionEditor from '../components/CorrectionEditor.vue'
import ParamBar from '../components/ParamBar.vue'
import ResultWorkbench from '../components/ResultWorkbench.vue'
import { useOptions } from '../composables/useOptions.js'
import { useSession } from '../composables/useSession.js'
import { useJob } from '../composables/useJob.js'
import { asUploadFile, buildOmrForm, useBatchOmr } from '../composables/useBatchOmr.js'
import { downloadBlob } from '../api.js'

const props = defineProps({ appliedResult: { type: Object, default: null } })
const emit = defineEmits(['consume-applied', 'open-interchange', 'error'])

const { options } = useOptions()
const session = useSession({ options })
const job = useJob()
const batch = useBatchOmr()

// Top-level aliases keep the template reactive without `batch.x.value` noise.
const batchItems = batch.items
const batchResults = batch.results
const batchCurrent = batch.current
const batchRunning = batch.running
const batchDone = batch.done
const batchPercent = batch.percent
const batchTotal = batch.total
const batchFinished = batch.finishedCount

const lastSubmit = ref(null)
const correctionOpen = ref(false)
const activePage = ref(0)
const resultViewId = ref(null)
const sitePickMeta = ref(null)

const STATUS_LABELS = {
  queued: '排队中', running: '识别中', succeeded: '成功', failed: '失败', cancelled: '已取消',
}
const STAGE_LABELS = {
  queued: '排队', preprocess: '预处理', classify: '判定记谱', recognize: '识别',
  normalize: '规范化', render: '简谱渲染', done: '完成', failed: '失败',
  cancelled: '已取消', poll: '轮询',
}

const voices = computed(() => session.result.value?.score?.voices || [])
const voiceHints = computed(() => session.result.value?.voice_hints || [])
const busy = computed(() => job.active.value || batch.running.value || session.loading.value)
const omr = computed(() => session.result.value?.omr || null)
const lowConfidence = computed(() => omr.value?.low_confidence || [])
const omrText = computed(() => omr.value?.jianpu_text || '')
const omrEngine = computed(() => [omr.value?.engine, omr.value?.notation, omr.value?.pages ? `第 ${omr.value?.page || 1}/${omr.value.pages} 页` : ''].filter(Boolean).join(' · '))
const partialNotice = computed(() => {
  const result = session.result.value
  if (!result) return false
  return result.partial === true || !result.score || !Array.isArray(result.events)
})
const retryableCount = computed(
  () => batchItems.value.filter((item) => ['failed', 'cancelled'].includes(item.status)).length,
)
const currentPageName = computed(() => batchResults.value[activePage.value]?.name || '')
const batchPosition = computed(() => {
  if (batchCurrent.value) return batchCurrent.value.index + 1
  if (batchTotal.value && batchDone.value) return batchTotal.value
  return Math.min(batchFinished.value + 1, batchTotal.value || 1)
})

watch(() => props.appliedResult, (value) => {
  if (!value) return
  session.adoptResult(value)
  emit('consume-applied')
})

// Single image keeps the original one-job behaviour (same AsyncJobCard).
watch(() => job.status.value, (status) => {
  if (status === 'succeeded' && job.result.value) {
    session.adoptResult(job.result.value)
    correctionOpen.value = true
  }
})

// First successful page is shown automatically; later pages never steal the
// page the user is already reading.
watch(() => batchResults.value.map((entry) => entry.id).join('|'), () => {
  const list = batchResults.value
  if (!list.length) return
  if (!resultViewId.value) {
    showResultPage(0)
    return
  }
  const position = list.findIndex((entry) => entry.id === resultViewId.value)
  if (position >= 0) {
    activePage.value = position
    if (session.result.value !== list[position].result) session.adoptResult(list[position].result)
    return
  }
  showResultPage(Math.min(activePage.value, list.length - 1))
})

function sizeLabel(bytes) {
  const value = Number(bytes) || 0
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / (1024 * 1024)).toFixed(1)} MB`
}

function statusLabel(item) {
  if (item.partial) return '识别不完整'
  return STATUS_LABELS[item.status] || item.status
}

function stageLabel(item) {
  if (item.status === 'queued') return '等待前面图片完成'
  if (item.status === 'failed') return '识别失败'
  if (item.status === 'cancelled') return '已取消'
  if (item.partial) return '识别不完整'
  if (item.status === 'succeeded') return '识别完成'
  return STAGE_LABELS[item.stage] || '识别中'
}

function percentOf(item) {
  if (item.status === 'succeeded') return 100
  return Math.max(0, Math.min(100, Math.round((Number(item.progress) || 0) * 100)))
}

function resetResultView() {
  session.reset()
  correctionOpen.value = false
  activePage.value = 0
  resultViewId.value = null
  sitePickMeta.value = null
}

function startSingle(file, settings) {
  batch.reset()
  lastSubmit.value = { kind: 'single', file, ...settings }
  job.start('omr', buildOmrForm(file, settings))
}

function startBatch(files, settings) {
  job.reset()
  lastSubmit.value = { kind: 'batch', files, ...settings }
  batch.run(files, settings)
}

function submit(payload) {
  const files = Array.from(payload?.files || []).filter(Boolean)
  if (!files.length) return
  const settings = {
    notation: payload.notation || 'auto',
    engine: payload.engine || 'auto',
    page: Number(payload.page) || 1,
    options,
  }
  resetResultView()
  if (files.length === 1) startSingle(files[0], settings)
  else startBatch(files, settings)
}

/** Programmatic entry used when another panel (ScoreSitePanel `pick-image`)
 *  hands the page one or more already-fetched images: always runs through the
 *  batch queue. Signature: startFiles(files: File[]|Blob[], {notation,
 *  engine, page}) -> boolean. File or Blob both work. */
function startFiles(input, settings = {}) {
  const files = Array.from(input || [])
    .map((file, index) => asUploadFile(file, `在线谱图片 ${index + 1}`))
    .filter(Boolean)
  if (!files.length) return false
  resetResultView()
  startBatch(files, {
    notation: settings.notation || 'auto',
    engine: settings.engine || 'auto',
    page: settings.page || 1,
    options: settings.options || options,
  })
  return true
}

defineExpose({ startFiles })

/** ScoreSitePanel "在线识别": the panel already proxied the origin image, so
 *  feed it straight into the serial OMR queue. Guitar tab (六线谱) is rejected
 *  by the OMR classifier today; keep the origin link as the fallback. */
function onSitePick(payload) {
  const file = payload?.file
  const meta = payload?.meta || {}
  if (!file) return
  if (meta.kind === 'tab' || meta.site_kind === 'jitapu') {
    emit('error', {
      code: 'ERR_OMR_TAB',
      message: '六线谱暂不支持自动识别，请点「去原站」下载，或用「口琴谱互转」导入文本 tab',
    })
    return
  }
  // ``site`` lets the OMR classifier route staff-notation pages (some
  // "简谱" catalogue entries are actually 五线谱) to homr, while dense
  // numbered pages still use the jianpu engine.
  startFiles([file], { notation: meta.kind === 'jianpu' ? 'site' : 'auto' })
  // startFiles() resets the view (and this ref); keep the origin page so the
  // partial-result banner can offer "去原站看清晰图" when OCR is incomplete.
  sitePickMeta.value = meta
}

function retrySingle() {
  const last = lastSubmit.value
  if (!last || last.kind !== 'single') return
  job.start('omr', buildOmrForm(last.file, last))
}

function clearAll() {
  job.reset()
  batch.reset()
  lastSubmit.value = null
  activePage.value = 0
  resultViewId.value = null
  correctionOpen.value = false
  sitePickMeta.value = null
  session.reset()
}

function showResultPage(pageIndex) {
  const entry = batchResults.value[pageIndex]
  if (!entry) return
  activePage.value = pageIndex
  resultViewId.value = entry.id
  session.adoptResult(entry.result)
  correctionOpen.value = false
}

function showItemResult(item) {
  const position = batchResults.value.findIndex((entry) => entry.id === item.id)
  if (position >= 0) showResultPage(position)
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
             subtitle="Ctrl+V 粘贴截图，或拖入 / 多选多张五线谱、简谱照片；按顺序逐张识别，分页查看后再映射到三种琴型。">
    <template #actions>
      <button class="ghost" type="button" @click="emit('open-interchange')">口琴谱互转</button>
    </template>

    <ScoreSitePanel :busy="busy" @pick-image="onSitePick" @error="emit('error', $event)" />
    <MultiImageInput :busy="busy" @submit="submit" @clear="clearAll" />
    <AsyncJobCard v-if="job.kind.value" :job="job" @retry="retrySingle" />

    <section v-if="batchTotal" class="batch-card" data-testid="batch-card"
             :data-state="batchRunning ? 'running' : (batchDone ? 'done' : 'idle')">
      <header class="batch-head">
        <div>
          <span class="batch-kicker">批量图片识别 · 异步串行队列</span>
          <h3 v-if="batchRunning && batchCurrent">
            正在识别第 {{ batchPosition }}/{{ batchTotal }} 张 · {{ batchCurrent.name }}
          </h3>
          <h3 v-else-if="batchDone">
            识别结束 · 成功 {{ batchResults.length }}/{{ batchTotal }} 张
          </h3>
          <h3 v-else>等待开始…</h3>
        </div>
        <div class="batch-actions">
          <span class="batch-count">{{ batchFinished }}/{{ batchTotal }} 已完成</span>
          <button v-if="batchRunning" class="ghost" type="button" @click="batch.cancel()">取消全部</button>
          <button v-if="!batchRunning && retryableCount" class="ghost" type="button"
                  @click="batch.retryFailed()">重试失败项（{{ retryableCount }}）</button>
        </div>
      </header>

      <div class="batch-progress" role="progressbar" :aria-valuenow="batchPercent"
           aria-valuemin="0" aria-valuemax="100">
        <span class="batch-progress-fill" :style="{ width: `${batchPercent}%` }" />
      </div>

      <ol class="batch-list">
        <li v-for="item in batchItems" :key="item.id" class="batch-item"
            :data-status="item.partial ? 'partial' : item.status" data-testid="batch-item">
          <span class="batch-order">{{ item.index + 1 }}</span>
          <div class="batch-item-body">
            <div class="batch-item-head">
              <strong :title="item.name">{{ item.name }}</strong>
              <span class="batch-state" :data-status="item.partial ? 'partial' : item.status">{{ statusLabel(item) }}</span>
              <span class="batch-pct">{{ percentOf(item) }}%</span>
            </div>
            <div class="batch-item-bar">
              <span :style="{ width: `${percentOf(item)}%` }" />
            </div>
            <p v-if="item.error" class="batch-item-error" data-testid="batch-error">
              {{ item.error.code }} · {{ item.error.message }}
            </p>
            <p v-else class="batch-item-msg">
              {{ stageLabel(item) }}<template v-if="item.message"> · {{ item.message }}</template>
              <span class="batch-size">{{ sizeLabel(item.size) }}</span>
            </p>
          </div>
          <div class="batch-item-actions">
            <button v-if="item.status === 'failed' || item.status === 'cancelled'" class="ghost"
                    type="button" :disabled="batchRunning" @click="batch.retry(item.index)">重试</button>
            <button v-else-if="item.status === 'succeeded'" class="ghost" type="button"
                    @click="showItemResult(item)">查看</button>
          </div>
        </li>
      </ol>
    </section>

    <nav v-if="batchResults.length > 1" class="result-pages" data-testid="result-pages"
         aria-label="识别结果分页">
      <span class="result-pages-label">识别结果分页</span>
      <button v-for="(entry, index) in batchResults" :key="entry.id" type="button"
              class="page-chip" :class="{ active: activePage === index }"
              :aria-pressed="activePage === index" :title="entry.name"
              @click="showResultPage(index)">
        <b>第 {{ index + 1 }} 页</b><small>{{ entry.name }}</small>
      </button>
      <span class="result-pages-hint">共 {{ batchResults.length }} 页识别成功 · 逐页查看与导出（暂不自动合并多页）</span>
    </nav>

    <section v-if="partialNotice" class="partial-banner" data-testid="partial-banner">
      <div>
        <strong>识别不完整</strong>
        <p>这张图只识别出部分内容，或无法稳定解析成谱（常见于带歌词、多行排版的简谱）。
          可以在下方「人工校正」里补，或去原站下载更清晰的图后重试。</p>
      </div>
      <a v-if="sitePickMeta?.detail_url" :href="sitePickMeta.detail_url"
         target="_blank" rel="noopener noreferrer">去原站看清晰图</a>
      <a v-else-if="omrText" href="#" @click.prevent="copyOmrText">复制识别文本</a>
    </section>

    <ParamBar :options="options" :voices="voices" :voice-hints="voiceHints"
              @change="session.setOptions" />

    <ResultWorkbench
      :session="session"
      empty-title="粘贴或上传五线谱 / 简谱图片"
      empty-hint="支持 Ctrl+V 粘贴多张截图、拖入多图、文件多选；识别是异步任务，完成后可左图右表校正。"
      @open-interchange="emit('open-interchange')"
      @error="emit('error', $event)"
    >
      <template #after-score>
        <section v-if="omr" class="omr-summary" data-testid="omr-summary">
          <header>
            <strong>识别中间结果</strong>
            <span>{{ omrEngine }}</span>
            <span v-if="batchResults.length > 1 && currentPageName" class="page-chip-static">
              第 {{ activePage + 1 }}/{{ batchResults.length }} 页 · {{ currentPageName }}
            </span>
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
.page-chip-static { background: #fff; border: 1px solid var(--accent-border); border-radius: 999px; padding: 0 8px; }
.omr-actions { display: flex; gap: 6px; margin-top: 6px; flex-wrap: wrap; }
.omr-actions .ghost { padding: 3px 9px; font-size: 10.5px; }
.omr-summary details { margin-top: 6px; color: #065f46; }
.omr-summary pre { max-height: 160px; overflow: auto; background: #fff; border: 1px solid var(--accent-border); border-radius: 6px; padding: 7px; margin-top: 4px; font-size: 10.5px; color: var(--text-soft); }

.partial-banner { display: flex; align-items: center; justify-content: space-between; gap: 12px; border: 1px solid #fde68a; border-radius: 12px; background: var(--warn-pale); padding: 10px 14px; }
.partial-banner strong { font-size: 12.5px; color: #92400e; }
.partial-banner p { font-size: 11px; color: #92400e; margin: 2px 0 0; line-height: 1.5; }
.partial-banner a { flex: none; font-size: 11.5px; color: var(--accent-strong); text-decoration: underline; }
.batch-card { border: 1px solid var(--border); border-radius: 12px; background: var(--surface); padding: 14px 16px; display: grid; gap: 9px; }
.batch-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; flex-wrap: wrap; }
.batch-kicker { font-size: 10px; letter-spacing: .12em; text-transform: uppercase; color: var(--accent-strong); font-weight: 700; }
.batch-head h3 { font-size: 14px; margin: 2px 0 0; color: var(--text); overflow-wrap: anywhere; }
.batch-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.batch-count { font-size: 10.5px; color: var(--text-faint); }
.batch-actions .ghost { padding: 4px 10px; font-size: 11.5px; }
.batch-progress { height: 7px; border-radius: 999px; background: #eef2f1; overflow: hidden; }
.batch-progress-fill { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, #10b981, #0d9488); transition: width .3s; }
.batch-list { list-style: none; display: grid; gap: 7px; margin: 0; padding: 0; }
.batch-item { display: flex; align-items: center; gap: 10px; border: 1px solid var(--border); border-radius: 10px; padding: 7px 10px; background: #fcfefd; }
.batch-item[data-status="running"] { border-color: var(--accent-border); background: var(--accent-pale); }
.batch-item[data-status="failed"] { border-color: #fecaca; background: var(--danger-pale); }
.batch-item[data-status="partial"] { border-color: #fde68a; background: var(--warn-pale); }
.batch-item[data-status="cancelled"] { opacity: .75; }
.batch-order { flex: none; width: 22px; height: 22px; border-radius: 7px; display: grid; place-items: center; font-size: 11px; font-weight: 700; color: var(--accent-strong); background: #fff; border: 1px solid var(--accent-border); }
.batch-item-body { flex: 1; min-width: 0; display: grid; gap: 3px; }
.batch-item-head { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; }
.batch-item-head strong { font-size: 12.5px; color: var(--text); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; max-width: 46ch; }
.batch-state { font-size: 10px; border-radius: 999px; padding: 1px 7px; border: 1px solid var(--border); color: var(--text-faint); background: #fff; }
.batch-state[data-status="running"] { color: var(--accent-strong); border-color: var(--accent-border); background: #fff; }
.batch-state[data-status="succeeded"] { color: #047857; border-color: var(--accent-border); background: var(--accent-pale); }
.batch-state[data-status="partial"] { color: #92400e; border-color: #fde68a; background: var(--warn-pale); }
.batch-state[data-status="failed"] { color: #991b1b; border-color: #fecaca; background: #fff; }
.batch-pct { margin-left: auto; font-size: 10.5px; color: var(--text-faint); }
.batch-item-bar { height: 5px; border-radius: 999px; background: #eef2f1; overflow: hidden; }
.batch-item-bar span { display: block; height: 100%; border-radius: inherit; background: #34d399; transition: width .3s; }
.batch-item[data-status="failed"] .batch-item-bar span { background: #f87171; }
.batch-item-msg { font-size: 10.5px; color: var(--text-faint); display: flex; gap: 8px; flex-wrap: wrap; }
.batch-size { color: var(--text-faint); }
.batch-item-error { font-size: 10.5px; color: #991b1b; }
.batch-item-actions { flex: none; display: flex; gap: 4px; }
.batch-item-actions .ghost { padding: 3px 9px; font-size: 10.5px; }

.result-pages { display: flex; align-items: center; gap: 7px; flex-wrap: wrap; border: 1px solid var(--border); border-radius: 12px; background: var(--surface); padding: 9px 12px; }
.result-pages-label { font-size: 11px; font-weight: 700; color: var(--text-soft); margin-right: 2px; }
.page-chip { display: inline-flex; flex-direction: column; align-items: flex-start; gap: 0; border: 1px solid var(--border); background: #fff; border-radius: 9px; padding: 4px 10px; font-family: inherit; cursor: pointer; text-align: left; }
.page-chip b { font-size: 11.5px; color: var(--text-soft); font-weight: 700; }
.page-chip small { font-size: 9.5px; color: var(--text-faint); max-width: 22ch; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.page-chip:hover { border-color: var(--accent); }
.page-chip.active { border-color: var(--accent-strong); background: var(--accent-pale); }
.page-chip.active b { color: var(--accent-strong); }
.result-pages-hint { margin-left: auto; font-size: 10.5px; color: var(--text-faint); }
@media (max-width: 700px) {
  .batch-item-head strong { max-width: 100%; }
  .result-pages-hint { margin-left: 0; }
}
</style>
