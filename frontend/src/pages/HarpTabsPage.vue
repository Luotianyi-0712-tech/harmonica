<script setup>
import { ref, watch } from 'vue'
import { apiConvertTab, apiMidiTab } from '../api.js'
import ErrorCard from '../components/ErrorCard.vue'
import SheetView from '../sheet/SheetView.vue'
import ReviewPanel from '../review/ReviewPanel.vue'
import { useSheetResult } from '../composables/useSheetResult.js'
import { KEYS, TRANSPOSE_OPTIONS } from '../constants.js'

const text = ref('1b 2d 3d-2 4b | 5d 6b 7d 8b')
const fmt = ref('auto')

const options = ref({
  backend: 'chromatic',
  bend_level: 'L2',
  overblow: false,
  transpose_semitones: 0,
  apply_key_adaptation: '',
  suggest_adaptation: false,
})

function payload(opts) {
  return { text: text.value, fmt: fmt.value, options: opts }
}

const rs = useSheetResult({
  convert: (opts) => apiConvertTab(payload(opts)),
  midi: (opts) => apiMidiTab(payload(opts)),
})

let debounceTimer = null
watch([text, fmt, options], () => {
  if (!text.value.trim()) return
  clearTimeout(debounceTimer)
  debounceTimer = setTimeout(() => rs.run({ ...options.value }), 300)
}, { deep: true })

async function run() {
  if (!text.value.trim()) return
  await rs.run({ ...options.value })
}
</script>

<template>
  <div class="card">
    <h2>口琴谱互转</h2>
    <p style="font-size:13px;color:var(--text-soft);margin-bottom:10px">
      粘贴一种口琴的 tab（如 <code>1b 2d 3d-2</code>、<code>4B 7D 3d-2</code>）或音名谱
      （如 <code>C4 D4 E4</code>），转换成其他琴型与调性。修改参数后自动重算。
    </p>
    <textarea v-model="text" rows="4" spellcheck="false"
              style="width:100%;font-family:ui-monospace,Consolas,monospace;font-size:13.5px"
              placeholder="1b 2d 3d-2 4b | 5d 6b 7d 8b"></textarea>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;margin-top:12px">
      <label class="field">输入格式
        <select v-model="fmt">
          <option value="auto">自动识别</option>
          <option value="ten-hole">十孔 tab</option>
          <option value="chromatic">半音阶 tab</option>
          <option value="note-names">音名谱</option>
        </select>
      </label>
      <label class="field">目标琴
        <select v-model="options.backend">
          <option value="chromatic">半音阶（12 孔 C）</option>
          <option value="diatonic">十孔（里希特）</option>
          <option value="tremolo">复音（双簧片）</option>
        </select>
      </label>
      <label class="field" v-if="options.backend === 'diatonic'">弯音等级
        <select v-model="options.bend_level">
          <option value="L2">L2 扩展标准弯音（默认）</option>
          <option value="L1">L1 官方保底弯音</option>
        </select>
      </label>
      <label class="check" v-if="options.backend === 'diatonic'">
        <input type="checkbox" v-model="options.overblow"> 启用超吹（L3）
      </label>
      <button class="primary" @click="run">解析并转换</button>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:flex-end;margin-top:14px;
                padding-top:14px;border-top:1px solid var(--border)">
      <span style="font-size:13px;color:var(--text-faint)">两种独立操作（音高平移 ≠ 换琴照吹）：</span>
      <label class="field">转调（音高平移 + 重写调号）
        <select v-model="options.transpose_semitones">
          <option v-for="t in TRANSPOSE_OPTIONS" :key="t.value" :value="t.value">{{ t.label }}</option>
        </select>
      </label>
      <label class="field" v-if="options.backend === 'diatonic'">换琴/换把位（音高不变，仅换指法）
        <select v-model="options.apply_key_adaptation">
          <option value="">不换琴（C 琴第 1 把位）</option>
          <option v-for="k in KEYS" :key="k" :value="k">{{ k }} 调琴照吹</option>
        </select>
      </label>
      <label class="check" v-if="options.backend === 'diatonic'">
        <input type="checkbox" v-model="options.suggest_adaptation"> 显示换琴/把位建议
      </label>
    </div>
  </div>

  <ErrorCard v-if="rs.error.value" :message="rs.error.value.message" :code="rs.error.value.code" />

  <div v-if="rs.loading.value" class="loading">转换中…</div>

  <div v-else-if="rs.result.value && rs.sheet.value" class="card">
    <div style="display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:10px">
      <h2 style="margin:0;flex:1">{{ rs.result.value.key_label }} · {{ rs.result.value.harp_note }}</h2>
      <button class="ghost" @click="rs.copyText" :disabled="!rs.confirmed.value">复制文本 tab</button>
      <button class="ghost" @click="rs.exportPng" :disabled="!rs.confirmed.value">下载 PNG</button>
      <button class="ghost" @click="rs.exportMidi" :disabled="!rs.confirmed.value">下载 MIDI</button>
    </div>
    <div style="display:flex;flex-wrap:wrap;gap:14px;align-items:center;margin-bottom:12px;
                padding:10px 12px;background:var(--surface-alt);border-radius:var(--radius)">
      <button class="primary" @click="rs.playAll(options.backend)">
        {{ rs.player.playing.value ? '停止' : '播放整曲' }}
      </button>
      <label class="field" style="flex-direction:row;align-items:center;gap:8px;font-size:13px">
        速度
        <input type="range" min="40" max="180" step="4" v-model.number="rs.player.tempo.value"
               style="width:120px">
        <span style="color:var(--text-faint)">{{ rs.player.tempo.value }}</span>
      </label>
      <label class="check">
        <input type="checkbox" v-model="rs.player.metronome.value"> 节拍器
      </label>
    </div>
    <SheetView :sheet="rs.sheet.value" :playing-index="rs.player.currentIndex.value"
               @note-click="(c) => rs.onNoteClick(c, options.backend)" />
    <div v-if="rs.result.value.warnings.length" style="margin-top:12px;font-size:13px;color:var(--warn)">
      <div v-for="(w, i) in rs.result.value.warnings" :key="i">警告：{{ w }}</div>
    </div>
    <div v-if="rs.result.value.suggestions.length" style="margin-top:8px;font-size:13px;color:var(--accent-strong)">
      <div v-for="(s, i) in rs.result.value.suggestions" :key="i">建议：{{ s }}</div>
    </div>
  </div>

  <div v-else class="empty-state">粘贴 tab 或音名谱，选择目标琴型与调性，点击「解析并转换」</div>

  <ReviewPanel v-if="rs.result.value && rs.reviewItems.value.length"
               :items="rs.reviewItems.value" :confirmed="rs.confirmed.value" :pending="rs.pending.value"
               @accept="rs.reviewAction('accept', $event)"
               @reject="rs.reviewAction('reject', $event)"
               @replace="rs.reviewAction('replace', $event[0], $event[1])"
               @locate="rs.locate" />
</template>
