<script setup>
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import SourceCard from './SourceCard.vue'
import ParamBar from './ParamBar.vue'
import ResultWorkbench from './ResultWorkbench.vue'
import { FMT_OPTIONS } from '../constants.js'
import { useOptions } from '../composables/useOptions.js'
import { useSession } from '../composables/useSession.js'

const props = defineProps({
  open: { type: Boolean, default: false },
  api: { type: Object, default: null },
  initialText: { type: String, default: '' },
})
const emit = defineEmits(['update:open', 'apply', 'error'])

const { options } = useOptions()
const session = useSession({ api: props.api || undefined, options })
const text = ref(props.initialText || '')
const fmt = ref('auto')
const sourceHarp = ref('chromatic')
const confirmApply = ref(false)
const submitError = ref(null)

const canSubmit = computed(() => text.value.trim().length > 0 && session.status.value !== 'loading')

function close() {
  confirmApply.value = false
  emit('update:open', false)
}

function onKeydown(event) {
  if (event.key === 'Escape' && props.open) close()
}

watch(() => props.open, (open) => {
  confirmApply.value = false
  if (open && typeof window !== 'undefined') window.addEventListener('keydown', onKeydown)
  else if (typeof window !== 'undefined') window.removeEventListener('keydown', onKeydown)
}, { immediate: true })
onBeforeUnmount(() => {
  if (typeof window !== 'undefined') window.removeEventListener('keydown', onKeydown)
})

async function submit() {
  if (!canSubmit.value) return
  submitError.value = null
  const ok = await session.interchangeText({
    text: text.value, fmt: fmt.value,
    source: { harp: sourceHarp.value },
  })
  if (!ok && session.error.value) submitError.value = session.error.value
}

function askApply() {
  if (!session.result.value) return
  confirmApply.value = true
}

function applyNow() {
  if (!session.result.value) return
  emit('apply', session.result.value)
  confirmApply.value = false
  close()
}

function onParamChange(patch) {
  session.setOptions(patch)
}
</script>

<template>
  <Transition name="drawer">
    <div v-if="open" class="drawer-root">
      <div class="drawer-backdrop" @click="close" />
      <aside class="drawer-panel" role="dialog" aria-modal="true" aria-label="口琴谱互转"
             data-testid="interchange-drawer">
        <header class="drawer-head">
          <div>
            <span class="drawer-kicker">Shared tool</span>
            <h2>口琴谱互转</h2>
            <p>tab / 音名 / 简谱文本 → 三种琴型；不用离开当前页面。</p>
          </div>
          <button class="icon-btn" type="button" aria-label="关闭" @click="close">✕</button>
        </header>

        <div class="drawer-body">
          <SourceCard
            v-model:text="text"
            title="粘贴要互转的内容"
            subtitle="支持旧 tab、音名谱、数字谱文本；带 #harp v2 头可保留调号/拍号/琴型。"
            mode="text"
            :rows="7"
            placeholder="例如：4B 5D 6B | 4B～～ 5D"
            submit-label="转换"
            :busy="session.loading.value"
            :submit-disabled="!canSubmit"
            @submit="submit"
            @clear="text = ''"
          >
            <template #extra>
              <label class="field drawer-field">
                <span>输入格式</span>
                <select v-model="fmt">
                  <option v-for="item in FMT_OPTIONS.filter((x) => x.value !== 'midi' && x.value !== 'musicxml' && x.value !== 'abc')"
                          :key="item.value" :value="item.value">{{ item.label }}</option>
                </select>
              </label>
              <label class="field drawer-field">
                <span>源琴型</span>
                <select v-model="sourceHarp">
                  <option value="chromatic">半音阶</option>
                  <option value="diatonic">十孔</option>
                  <option value="tremolo">复音</option>
                </select>
              </label>
            </template>
            <template #actions>
              <span v-if="sourceHarp === 'diatonic'" class="drawer-hint">十孔文本按 C 调第 1 把位解释</span>
            </template>
          </SourceCard>

          <p v-if="submitError" class="drawer-error">{{ submitError.message }}</p>

          <ParamBar :options="options" compact @change="onParamChange" />

          <div v-if="session.result.value?.fidelity" class="fidelity-box" data-testid="drawer-fidelity">
            <strong>保真报告</strong>
            <span>{{ session.result.value.fidelity.rhythm_exact ? '节奏保真' : '节奏有损' }}</span>
            <span>{{ session.result.value.fidelity.pitch_exact ? '音高保真' : '音高有损' }}</span>
            <span>{{ session.result.value.fidelity.key_preserved ? '调号保留' : '调号改变' }}</span>
            <p v-if="session.result.value.fidelity.lost?.length">
              {{ session.result.value.fidelity.lost.join('；') }}
            </p>
          </div>

          <ResultWorkbench
            :session="session"
            empty-title="粘贴一段口琴谱文本"
            empty-hint="提交后会在这里显示简谱、基准/目标指法与保真报告；可一键应用到当前页面。"
            @open-interchange="close"
            @error="emit('error', $event)"
          />
        </div>

        <footer class="drawer-foot">
          <span class="drawer-foot-note">应用到当前结果会覆盖工作台中的谱面（需确认）</span>
          <div v-if="!confirmApply">
            <button class="ghost" type="button" @click="close">关闭</button>
            <button class="primary" type="button" :disabled="!session.result.value" @click="askApply">
              应用到当前结果
            </button>
          </div>
          <div v-else class="confirm-row">
            <span>确定覆盖当前工作台？</span>
            <button class="ghost" type="button" @click="confirmApply = false">取消</button>
            <button class="primary" type="button" data-testid="drawer-apply-confirm" @click="applyNow">确认覆盖</button>
          </div>
        </footer>
      </aside>
    </div>
  </Transition>
</template>

<style scoped>
.drawer-root { position: fixed; inset: 0; z-index: 80; display: flex; justify-content: flex-end; }
.drawer-backdrop { position: absolute; inset: 0; background: rgba(6, 24, 18, .38); backdrop-filter: blur(2px); }
.drawer-panel { position: relative; width: min(760px, 94vw); height: 100%; display: flex; flex-direction: column; background: var(--bg); box-shadow: -20px 0 50px rgba(0,0,0,.18); animation: slide-in .22s ease-out; }
@keyframes slide-in { from { transform: translateX(34px); opacity: .6; } to { transform: translateX(0); opacity: 1; } }
.drawer-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; padding: 18px 20px 12px; background: #fff; border-bottom: 1px solid var(--border); }
.drawer-kicker { font-size: 10px; letter-spacing: .14em; text-transform: uppercase; color: var(--accent-strong); font-weight: 700; }
.drawer-head h2 { font-size: 19px; color: #063b2c; margin: 1px 0 2px; }
.drawer-head p { font-size: 12px; color: var(--text-faint); }
.icon-btn { width: 34px; height: 34px; border-radius: 8px; border: 1px solid var(--border); background: #fff; cursor: pointer; color: var(--text-soft); font-size: 15px; }
.icon-btn:hover { background: var(--accent-pale); color: var(--accent-strong); }
.drawer-body { flex: 1; overflow-y: auto; padding: 14px 18px 24px; display: grid; gap: 12px; align-content: start; }
.drawer-field { min-width: 140px; }
.drawer-hint { font-size: 11px; color: var(--text-faint); }
.drawer-error { color: var(--danger); font-size: 12px; }
.fidelity-box { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: baseline; padding: 9px 12px; border-radius: 9px; background: var(--accent-pale); border: 1px solid var(--accent-border); font-size: 11.5px; color: #065f46; }
.fidelity-box strong { color: #064e3b; }
.fidelity-box p { flex-basis: 100%; color: #92400e; font-size: 11px; }
.drawer-foot { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 10px 20px; border-top: 1px solid var(--border); background: #fff; flex-wrap: wrap; }
.drawer-foot-note { font-size: 11px; color: var(--text-faint); }
.drawer-foot > div { display: flex; align-items: center; gap: 8px; }
.confirm-row span { font-size: 12px; color: var(--text-soft); }
.drawer-enter-active, .drawer-leave-active { transition: opacity .18s; }
.drawer-enter-from, .drawer-leave-to { opacity: 0; }
@media (max-width: 700px) {
  .drawer-panel { width: 100%; }
  .drawer-body { padding: 12px 12px 20px; }
  .drawer-foot { padding: 8px 12px calc(8px + env(safe-area-inset-bottom)); }
  .drawer-foot-note { display: none; }
}
</style>
