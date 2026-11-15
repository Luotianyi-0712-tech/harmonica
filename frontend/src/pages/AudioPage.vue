<script setup>
import { computed, ref, watch } from 'vue'
import PageShell from '../components/PageShell.vue'
import SourceAudioPanel from '../components/SourceAudioPanel.vue'
import AsyncJobCard from '../components/AsyncJobCard.vue'
import AudioMelodyEditor from '../components/AudioMelodyEditor.vue'
import ParamBar from '../components/ParamBar.vue'
import ResultWorkbench from '../components/ResultWorkbench.vue'
import { useOptions } from '../composables/useOptions.js'
import { useSession } from '../composables/useSession.js'
import { useJob } from '../composables/useJob.js'

const props = defineProps({ appliedResult: { type: Object, default: null } })
const emit = defineEmits(['consume-applied', 'open-interchange', 'error'])

const { options } = useOptions()
const session = useSession({ options })
const job = useJob()
const lastForm = ref(null)
const correctionOpen = ref(false)

const voices = computed(() => session.result.value?.score?.voices || [])
const voiceHints = computed(() => session.result.value?.voice_hints || [])
const busy = computed(() => job.active.value || session.loading.value)
const polyphonic = computed(() => {
  const r = session.result.value
  return Boolean(r?.score?.source?.polyphonic_suspected || r?.score?.source?.polyphonic
    || r?.fidelity?.lost?.some((x) => /复音|poly/i.test(x)))
})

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
  job.start('audio', form)
}

function retry() {
  if (lastForm.value) job.start('audio', lastForm.value)
}

async function applyCorrections(patch) {
  await session.applyCorrections(patch)
  correctionOpen.value = false
}
</script>

<template>
  <PageShell kicker="Page 03 / AUDIO" title="音频 → 口琴谱"
             subtitle="哼唱、口哨或单乐器录一段主旋律，转写、量化、调性检测后进入同一工作台。">
    <template #actions>
      <button class="ghost" type="button" @click="emit('open-interchange')">口琴谱互转</button>
    </template>

    <SourceAudioPanel :busy="busy" :options="options" @submit="submit" @clear="job.reset(); session.reset()" />
    <AsyncJobCard v-if="job.kind.value" :job="job" @retry="retry" />
    <p v-if="polyphonic" class="poly-hint">检测到复音输入：只保留主旋律，低置信音已标出；请人工校正后再导出。</p>

    <ParamBar :options="options" :voices="voices" :voice-hints="voiceHints"
              @change="session.setOptions" />


    <ResultWorkbench
      :session="session"
      empty-title="上传或录一段主旋律"
      empty-hint="L1 只处理 8–60 秒单声部；复音/整首伴奏请先自行分离主旋律。"
      @open-interchange="emit('open-interchange')"
      @error="emit('error', $event)"
    >
      <template #after-score>
        <AudioMelodyEditor v-if="correctionOpen && session.result.value" :result="session.result.value"
                      :busy="session.loading.value" @apply="applyCorrections"
                      @cancel="correctionOpen = false" />
        <button v-else-if="session.result.value" class="ghost correction-toggle"
                type="button" @click="correctionOpen = true">打开旋律校正</button>
      </template>
    </ResultWorkbench>
  </PageShell>
</template>

<style scoped>
.correction-toggle { justify-self: start; }
.poly-hint { font-size: 11.5px; color: #92400e; background: var(--warn-pale); border: 1px solid #fde68a; border-radius: 8px; padding: 7px 10px; }
</style>
