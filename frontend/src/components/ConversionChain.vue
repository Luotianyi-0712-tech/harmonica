<script setup>
import { computed } from 'vue'
import { BACKEND_LABELS } from '../constants.js'

const KIND_LABELS = { midi: 'MIDI', musicxml: 'MusicXML', abc: 'ABC', library: '曲库', image: '图片', audio: '音频', text: '文本', file: '文件', mock: '演示' }

const props = defineProps({
  result: { type: Object, default: null },
  status: { type: String, default: 'idle' },
})

const steps = computed(() => {
  const r = props.result
  const score = r?.score
  const notes = r?.melody?.length || 0
  const reviewCount = r?.reviews?.length || 0
  const fidelity = r?.fidelity || {}
  return [
    {
      key: 'input', label: '输入', done: Boolean(r),
      meta: r?.input?.kind ? `${KIND_LABELS[r.input.kind] || r.input.kind}${r.input.name ? ` · ${r.input.name}` : ''}` : '等待选择来源',
    },
    {
      key: 'score', label: '规范化谱', done: Boolean(score),
      meta: score ? `${score.meter} · ${score.measures?.length || 0} 小节 · ${score.voices?.length || 0} 声部` : '拍号/小节/休止',
    },
    {
      key: 'melody', label: '旋律', done: notes > 0,
      meta: notes ? `${notes} 个音${reviewCount ? ` · ${reviewCount} 项复核` : ''}` : '单一旋律源',
    },
    {
      key: 'baseline', label: 'C 半音阶基准', done: notes > 0,
      meta: notes ? `固定映射 · ${fidelity.octave_shifts || 0} 处八度折叠` : '不改发声音高',
    },
    {
      key: 'target', label: '目标琴', done: Boolean(r?.target),
      meta: r?.target ? `${BACKEND_LABELS[r.target.backend] || r.target.backend} · ${r.target.harp_key} 调` : '半音阶 / 十孔 / 复音',
    },
  ]
})

const activeIndex = computed(() => {
  if (props.status === 'error') return -1
  const first = steps.value.findIndex((s) => !s.done)
  return first === -1 ? steps.value.length - 1 : first
})
</script>

<template>
  <ol class="chain" aria-label="转换链路">
    <li
      v-for="(step, i) in steps"
      :key="step.key"
      class="chain-step"
      :class="{ done: step.done, active: i === activeIndex }"
    >
      <span class="chain-dot" aria-hidden="true">
        <span v-if="step.done">✓</span><span v-else>{{ i + 1 }}</span>
      </span>
      <span class="chain-copy">
        <strong>{{ step.label }}</strong>
        <small>{{ step.meta }}</small>
      </span>
      <span v-if="i < steps.length - 1" class="chain-line" aria-hidden="true"></span>
    </li>
  </ol>
</template>

<style scoped>
.chain { display: flex; list-style: none; padding: 10px 12px; margin: 0 0 14px; background: var(--surface-alt); border: 1px solid var(--accent-border); border-radius: 10px; overflow-x: auto; scrollbar-width: thin; }
.chain-step { position: relative; display: flex; align-items: center; gap: 8px; flex: 1 0 auto; min-width: 128px; padding-right: 18px; }
.chain-dot { width: 24px; height: 24px; border-radius: 50%; display: grid; place-items: center; font-size: 11px; font-weight: 700; background: #fff; border: 1px solid var(--border); color: var(--text-faint); flex: none; }
.done .chain-dot { background: var(--accent); border-color: var(--accent); color: #fff; }
.active:not(.done) .chain-dot { border-color: var(--accent); color: var(--accent-strong); box-shadow: 0 0 0 3px rgba(16, 185, 129, .14); }
.chain-copy { display: grid; gap: 1px; min-width: 0; }
.chain-copy strong { font-size: 12px; color: var(--text-soft); white-space: nowrap; }
.chain-copy small { font-size: 10.5px; color: var(--text-faint); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 190px; }
.chain-line { position: absolute; right: 4px; top: 50%; width: 12px; height: 1px; background: var(--border); }
@media (max-width: 700px) {
  .chain { padding: 8px 10px; }
  .chain-step { min-width: 108px; padding-right: 12px; }
  .chain-copy small { max-width: 116px; }
}
</style>
