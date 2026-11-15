<script setup>
import { computed, ref, watch } from 'vue'
import { resolvePlaybackSource } from '../composables/usePlayer.js'

const props = defineProps({
  player: { type: Object, required: true },
  events: { type: Array, default: () => [] },
  melody: { type: Array, default: () => [] },
  tempo: { type: Number, default: 96 },
  variant: { type: String, default: 'chromatic' },
  disabled: { type: Boolean, default: false },
})
const emit = defineEmits(['error'])

const bpm = ref(props.tempo || 96)
watch(() => props.tempo, (value) => {
  if (value) bpm.value = value
})

// Legacy results may ship `events` without `start`; play the melody instead.
const sourceEvents = computed(() => resolvePlaybackSource(props.events, props.melody))

const playing = computed(() => props.player.playing.value)
const samplerLabel = computed(() => {
  const status = props.player.samplerStatus.value
  if (status === 'ready') return '真实采样'
  if (status === 'loading') return '加载采样…'
  if (status === 'unavailable') return '无音频环境'
  return '合成兜底'
})

async function togglePlay() {
  if (props.disabled) return
  if (playing.value) {
    props.player.stop()
    return
  }
  try {
    props.player.setTempo(bpm.value)
    await props.player.playSequence(sourceEvents.value, {
      tempo: bpm.value, variant: props.variant,
    })
  } catch (err) {
    emit('error', { message: err?.message || '播放失败', code: 'ERR_PLAYBACK' })
  }
}

function onTempo(event) {
  bpm.value = Number(event.target.value)
  props.player.setTempo(bpm.value)
}
</script>

<template>
  <div class="playback-bar" data-testid="playback-bar">
    <button class="primary play-btn" type="button" :disabled="disabled" @click="togglePlay">
      <span aria-hidden="true">{{ playing ? '■' : '▶' }}</span>
      {{ playing ? '停止' : '播放整曲' }}
    </button>
    <label class="tempo">
      <span>速度 {{ bpm }}</span>
      <input type="range" min="40" max="180" step="2" :value="bpm" :disabled="disabled"
             aria-label="播放速度" @input="onTempo" />
    </label>
    <label class="check">
      <input type="checkbox" v-model="player.metronome.value" :disabled="disabled" />
      节拍器
    </label>
    <span class="sampler" :data-status="player.samplerStatus.value">{{ samplerLabel }}</span>
    <span class="playback-hint">点击谱面音符可单独试听 · 连音自动合并</span>
  </div>
</template>

<style scoped>
.playback-bar { display: flex; align-items: center; gap: 14px; flex-wrap: wrap; padding: 10px 12px; background: var(--surface-alt); border: 1px solid var(--accent-border); border-radius: 10px; }
.play-btn { display: inline-flex; align-items: center; gap: 7px; }
.tempo { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-soft); min-width: 0; }
.tempo > span { white-space: nowrap; }
.tempo input { width: 110px; accent-color: var(--accent); }
.sampler { font-size: 10.5px; border-radius: 999px; padding: 2px 8px; background: #fff; border: 1px solid var(--border); color: var(--text-faint); }
.sampler[data-status="ready"] { color: #047857; border-color: var(--accent-border); background: var(--accent-pale); }
.sampler[data-status="unavailable"] { color: #b45309; border-color: #fde68a; background: var(--warn-pale); }
.playback-hint { font-size: 11px; color: var(--text-faint); margin-left: auto; }
@media (max-width: 700px) {
  .playback-bar { gap: 10px; }
  .playback-hint { display: none; }
  .tempo { order: 3; flex: 1 0 100%; }
  .tempo input { flex: 1; width: auto; min-width: 80px; }
}
</style>
