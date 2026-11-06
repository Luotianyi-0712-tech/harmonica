<script setup>
import { BACKENDS, KEYS, TRANSPOSE_OPTIONS } from '../constants.js'

const props = defineProps({
  options: { type: Object, required: true },
  compact: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
  voices: { type: Array, default: () => [] },
})
const emit = defineEmits(['change'])

function set(key, value) {
  if (props.disabled) return
  emit('change', { [key]: value })
}

function onNumber(key, event) {
  set(key, Number(event.target.value) || 0)
}
</script>

<template>
  <section class="card param-bar" :class="{ compact }" aria-label="转换参数">
    <div class="param-title">
      <h2>目标琴型</h2>
      <span class="param-note">C 半音阶只作固定基准，不会把全曲移调</span>
    </div>
    <div class="param-grid">
      <label class="field">
        <span>目标琴</span>
        <select :value="options.backend" data-testid="param-backend"
                :disabled="disabled" @change="set('backend', $event.target.value)">
          <option v-for="b in BACKENDS" :key="b.value" :value="b.value">{{ b.label }}</option>
        </select>
      </label>

      <template v-if="options.backend !== 'chromatic'">
        <label class="field">
          <span>琴调（换琴照吹）</span>
          <select :value="options.harp_key" :disabled="disabled"
                  @change="set('harp_key', $event.target.value)">
            <option v-for="k in KEYS" :key="k" :value="k">{{ k }} 调琴</option>
          </select>
        </label>
        <label class="field">
          <span>把位</span>
          <select :value="options.position" :disabled="disabled"
                  @change="set('position', Number($event.target.value))">
            <option :value="1">第 1 把位</option>
            <option :value="2">第 2 把位</option>
          </select>
        </label>
      </template>

      <template v-if="options.backend === 'diatonic'">
        <label class="field">
          <span>弯音等级</span>
          <select :value="options.bend_level" :disabled="disabled"
                  @change="set('bend_level', $event.target.value)">
            <option value="L1">L1 官方保底</option>
            <option value="L2">L2 扩展标准</option>
          </select>
        </label>
        <label class="check param-check">
          <input type="checkbox" :checked="options.overblow" :disabled="disabled"
                 @change="set('overblow', $event.target.checked)" />
          启用超吹（L3）
        </label>
      </template>

      <label class="field">
        <span>转调（改发声音高）</span>
        <select :value="options.transpose_semitones" data-testid="param-transpose"
                :disabled="disabled" @change="onNumber('transpose_semitones', $event)">
          <option v-for="t in TRANSPOSE_OPTIONS" :key="t.value" :value="t.value">{{ t.label }}</option>
        </select>
      </label>

      <label v-if="voices.length > 1" class="field">
        <span>旋律声部</span>
        <select :value="options.chosen_voice ?? -1" :disabled="disabled"
                @change="set('chosen_voice', Number($event.target.value))">
          <option :value="-1">自动（推荐）</option>
          <option v-for="(v, i) in voices" :key="i" :value="i">{{ v.name || `声部 ${i + 1}` }}</option>
        </select>
      </label>
    </div>
  </section>
</template>

<style scoped>
.param-bar { padding: 14px 18px; }
.param-title { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; margin-bottom: 10px; flex-wrap: wrap; }
.param-title h2 { font-size: 14px; margin: 0; color: #064e3b; }
.param-note { font-size: 11.5px; color: var(--text-faint); }
.param-grid { display: flex; align-items: flex-end; gap: 14px; flex-wrap: wrap; }
.param-check { padding-bottom: 7px; }
.compact .param-grid { gap: 10px; }
@media (max-width: 700px) {
  .param-bar { padding: 12px 14px; }
  .param-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .param-grid > * { min-width: 0; }
  .param-title { margin-bottom: 8px; }
  .param-note { display: none; }
}
</style>
