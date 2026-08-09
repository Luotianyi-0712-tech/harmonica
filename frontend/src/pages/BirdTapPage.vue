<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'

const rows = [
  { id: 'rise', label: '咕↑', note: '上滑叫', color: 'amber', file: '/pigeon/pigeon_rise.wav' },
  { id: 'flat', label: '咕-', note: '平稳叫', color: 'sky', file: '/pigeon/pigeon_flat.wav' },
  { id: 'fall', label: '咕↓', note: '下滑叫', color: 'violet', file: '/pigeon/pigeon_fall.wav' },
]
const tiers = [
  { label: '低', note: 'A4', rate: 0.84 },
  { label: '中低', note: 'C5', rate: 0.94 },
  { label: '中高', note: 'D5', rate: 1.06 },
  { label: '高', note: 'E5', rate: 1.19 },
]

const audioEnabled = ref(true)
const musicEnabled = ref(true)
const bpm = ref(112)
const lastHit = ref(null)
const hitCount = ref(0)
const status = ref('点击任意格子开始')
const audioContext = ref(null)
const musicTimer = ref(null)
const nextBeat = ref(0)
const beat = ref(0)
const activeVoices = new Set()

const grid = computed(() => rows.flatMap((row) => tiers.map((tier, column) => ({ row, tier, column }))))

function ensureAudio() {
  if (!audioContext.value) {
    audioContext.value = new AudioContext()
    nextBeat.value = audioContext.value.currentTime + 0.04
  }
  if (audioContext.value.state === 'suspended') audioContext.value.resume()
  if (musicEnabled.value && !musicTimer.value) startMusic()
}

function playCell(row, tier, column) {
  ensureAudio()
  const key = `${row.id}-${column}`
  if (activeVoices.has(key)) return
  activeVoices.add(key)
  lastHit.value = key
  hitCount.value += 1
  status.value = `${row.label} · ${tier.note} · ${tier.label}档`

  if (audioEnabled.value) {
    const voice = new Audio(row.file)
    voice.preload = 'auto'
    voice.volume = 0.86
    voice.playbackRate = tier.rate
    voice.currentTime = 0
    voice.addEventListener('ended', () => activeVoices.delete(key), { once: true })
    voice.play().catch(() => {
      status.value = '浏览器阻止了声音，请再次点击格子'
      activeVoices.delete(key)
    })
  } else {
    window.setTimeout(() => activeVoices.delete(key), 180)
  }
  window.setTimeout(() => {
    if (lastHit.value === key) lastHit.value = null
  }, 240)
}

function onPointerDown(cell, event) {
  event.currentTarget.setPointerCapture?.(event.pointerId)
  playCell(cell.row, cell.tier, cell.column)
}

function onPointerEnter(cell, event) {
  if (event.buttons) playCell(cell.row, cell.tier, cell.column)
}

function tone(context, frequency, when, duration, type = 'sine', gainValue = 0.045) {
  const oscillator = context.createOscillator()
  const gain = context.createGain()
  oscillator.type = type
  oscillator.frequency.setValueAtTime(frequency, when)
  gain.gain.setValueAtTime(0.0001, when)
  gain.gain.exponentialRampToValueAtTime(gainValue, when + 0.012)
  gain.gain.exponentialRampToValueAtTime(0.0001, when + duration)
  oscillator.connect(gain).connect(context.destination)
  oscillator.start(when)
  oscillator.stop(when + duration + 0.02)
}

function scheduleBeat() {
  const context = audioContext.value
  if (!context || !musicEnabled.value) return
  const beatDuration = 60 / bpm.value
  const step = beat.value % 16
  const chords = [[261.63, 329.63, 392], [196, 246.94, 293.66], [220, 261.63, 329.63], [174.61, 220, 261.63]]
  const chord = chords[Math.floor(step / 4)]
  chord.forEach((frequency) => tone(context, frequency, nextBeat.value, beatDuration * 0.82, 'triangle', 0.028))
  if (step % 4 === 0) tone(context, 92, nextBeat.value, 0.12, 'sine', 0.09)
  else if (step % 2 === 0) tone(context, 175, nextBeat.value, 0.06, 'square', 0.018)
  beat.value += 1
  nextBeat.value += beatDuration
}

function startMusic() {
  if (musicTimer.value) return
  scheduleBeat()
  musicTimer.value = window.setInterval(() => {
    while (nextBeat.value < audioContext.value.currentTime + 0.18) scheduleBeat()
  }, 70)
}

function stopMusic() {
  if (musicTimer.value) window.clearInterval(musicTimer.value)
  musicTimer.value = null
}

function toggleMusic() {
  musicEnabled.value = !musicEnabled.value
  if (musicEnabled.value) {
    ensureAudio()
    startMusic()
  } else stopMusic()
}

function resetCounter() {
  hitCount.value = 0
  status.value = '计数已清零，继续探索'
}

onBeforeUnmount(() => {
  stopMusic()
  audioContext.value?.close()
})
</script>

<template>
  <div class="bird-game">
    <section class="game-hero">
      <div>
        <div class="eyebrow"><span class="live-dot"></span> PIGEON / TAP LAB</div>
        <h1>咕咕咕，怎么点都成歌。</h1>
        <p>三个真实斑鸠叫声，四档安全音高。点击、拖动，或者用手指划过网格，声音会自动落在节拍上。</p>
      </div>
      <div class="hero-stamp"><strong>{{ hitCount }}</strong><span>次鸣叫</span></div>
    </section>

    <section class="game-panel">
      <div class="panel-head">
        <div><span class="section-kicker">PLAYGROUND</span><h2>斑鸠声音网格</h2></div>
        <div class="status-pill"><span class="pulse"></span>{{ status }}</div>
      </div>
      <div class="grid-wrap">
        <div class="tier-axis"><span></span><span v-for="tier in tiers" :key="tier.note">{{ tier.note }}</span></div>
        <div class="bird-grid">
          <button v-for="cell in grid" :key="`${cell.row.id}-${cell.column}`"
                  class="bird-cell" :class="[`tone-${cell.row.color}`, { hit: lastHit === `${cell.row.id}-${cell.column}` }]"
                  @pointerdown="onPointerDown(cell, $event)" @pointerenter="onPointerEnter(cell, $event)">
            <span class="cell-glyph">{{ cell.row.label }}</span>
            <span class="cell-caption">{{ cell.row.note }} · {{ cell.tier.label }}</span>
            <span class="ripple"></span>
          </button>
        </div>
        <div class="row-labels"><div v-for="row in rows" :key="row.id"><b>{{ row.label }}</b><small>{{ row.note }}</small></div></div>
      </div>
      <div class="hint-row"><span>按住并滑动</span><i>会连续触发</i><span>每格 = 声音走势 × 目标音高</span></div>
    </section>

    <section class="control-strip">
      <label class="toggle"><input type="checkbox" :checked="audioEnabled" @change="audioEnabled = !audioEnabled"><span></span> 鸟声</label>
      <label class="toggle"><input type="checkbox" :checked="musicEnabled" @change="toggleMusic"><span></span> 节拍背景</label>
      <label class="tempo">速度 <input v-model.number="bpm" type="range" min="72" max="148"><b>{{ bpm }} BPM</b></label>
      <button class="reset" @click="resetCounter">清零计数</button>
    </section>

    <section class="how-it-works">
      <div><span class="section-kicker">THE RECIPE</span><h2>为什么这里容易好听</h2></div>
      <div class="recipe"><div><strong>01</strong><b>自然走势</b><p>保留咕↑、咕-、咕↓，不把鸟叫压平。</p></div><div><strong>02</strong><b>五声音高</b><p>A4 到 E5 的四个档位，避免刺耳的半音堆叠。</p></div><div><strong>03</strong><b>节拍托底</b><p>112 BPM 的和弦循环，让随手点击也有落点。</p></div></div>
    </section>
  </div>
</template>
