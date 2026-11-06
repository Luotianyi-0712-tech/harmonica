<script setup>
import { computed } from 'vue'

const props = defineProps({
  job: { type: Object, required: true },
})
const emit = defineEmits(['retry'])

const status = computed(() => props.job.status.value)
const kind = computed(() => props.job.kind.value)
const stage = computed(() => props.job.stage.value)
const message = computed(() => props.job.message.value)
const progress = computed(() => Math.round((props.job.progress.value || 0) * 100))
const partial = computed(() => props.job.partial.value)
const error = computed(() => props.job.error.value)
const active = computed(() => props.job.active.value)

const STAGES = {
  omr: [['preprocess', '预处理'], ['classify', '判定记谱'], ['recognize', '识别'], ['normalize', '规范化'], ['render', '简谱渲染']],
  audio: [['decode', '解码'], ['transcribe', '旋律提取'], ['quantize', '量化'], ['key', '调性'], ['score', '生成 Score']],
}
const stages = computed(() => STAGES[kind.value] || STAGES.omr)
const stageIndex = computed(() => stages.value.findIndex(([key]) => key === stage.value))
const done = computed(() => ['succeeded', 'failed', 'cancelled'].includes(status.value))
const succeeded = computed(() => status.value === 'succeeded')

function cancel() {
  props.job.cancel()
}
</script>

<template>
  <section v-if="kind" class="job-card" data-testid="async-job" :data-status="status">
    <header class="job-head">
      <div>
        <span class="job-kicker">{{ kind === 'omr' ? '图片识别' : '音频转写' }} · 异步作业</span>
        <h3>
          {{ succeeded ? '识别完成' : status === 'failed' ? '识别失败' : status === 'cancelled' ? '已取消' : (message || '处理中…') }}
        </h3>
      </div>
      <div class="job-actions">
        <span v-if="props.job.job.value?.mock" class="job-mock">演示作业</span>
        <button v-if="active" class="ghost" type="button" @click="cancel">取消</button>
        <button v-if="status === 'failed' || status === 'cancelled'" class="ghost" type="button"
                @click="emit('retry')">重试</button>
      </div>
    </header>

    <div class="job-progress" role="progressbar" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100">
      <span class="job-progress-fill" :style="{ width: `${progress}%` }" />
    </div>
    <div class="job-meta">
      <span>{{ progress }}%</span>
      <span v-if="message">{{ message }}</span>
      <span v-if="partial" class="partial">部分结果可先用</span>
    </div>

    <ol class="job-stages">
      <li v-for="([key, label], i) in stages" :key="key"
          :class="{ done: stageIndex > i || succeeded, active: stageIndex === i }">
        <i aria-hidden="true"></i>{{ label }}
      </li>
    </ol>

    <details v-if="error" class="job-error" open>
      <summary>{{ error.code || '识别失败' }}</summary>
      <p>{{ error.message }}</p>
      <p v-if="error.detail" class="detail">{{ error.detail }}</p>
    </details>

    <p v-if="succeeded" class="job-success">
      结果已送入下方工作台。可继续在“人工校正”里改音高/时值，或直接切换目标琴型。
    </p>
  </section>
</template>

<style scoped>
.job-card { border: 1px solid var(--border); border-radius: 12px; background: var(--surface); padding: 14px 16px; display: grid; gap: 9px; }
.job-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }
.job-kicker { font-size: 10px; letter-spacing: .12em; text-transform: uppercase; color: var(--accent-strong); font-weight: 700; }
.job-head h3 { font-size: 14px; margin: 2px 0 0; color: var(--text); }
.job-actions { display: flex; align-items: center; gap: 6px; }
.job-mock { font-size: 10px; color: #92400e; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 999px; padding: 1px 7px; }
.job-progress { height: 7px; border-radius: 999px; background: #eef2f1; overflow: hidden; }
.job-progress-fill { display: block; height: 100%; border-radius: inherit; background: linear-gradient(90deg, #10b981, #0d9488); transition: width .3s; }
.job-meta { display: flex; gap: 10px; flex-wrap: wrap; font-size: 11px; color: var(--text-faint); }
.partial { color: #b45309; }
.job-stages { display: flex; flex-wrap: wrap; gap: 4px 12px; list-style: none; font-size: 11px; color: var(--text-faint); }
.job-stages li { display: flex; align-items: center; gap: 4px; }
.job-stages i { width: 7px; height: 7px; border-radius: 50%; background: var(--border); }
.job-stages li.active { color: var(--accent-strong); font-weight: 700; }
.job-stages li.active i { background: var(--accent); }
.job-stages li.done i { background: var(--accent-border); }
.job-error { font-size: 11.5px; background: var(--danger-pale); border: 1px solid #fecaca; border-radius: 8px; padding: 6px 9px; color: #991b1b; }
.job-error p { margin-top: 3px; }
.job-error .detail { opacity: .75; }
.job-success { font-size: 11.5px; color: #047857; background: var(--accent-pale); border-radius: 8px; padding: 6px 9px; }
</style>
