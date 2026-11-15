<script setup>
import { computed, ref, watch } from 'vue'
import PageShell from '../components/PageShell.vue'
import SourceCard from '../components/SourceCard.vue'
import LibrarySearch from '../components/LibrarySearch.vue'
import ParamBar from '../components/ParamBar.vue'
import ResultWorkbench from '../components/ResultWorkbench.vue'
import { useOptions } from '../composables/useOptions.js'
import { useSession } from '../composables/useSession.js'

const props = defineProps({ appliedResult: { type: Object, default: null } })
const emit = defineEmits(['consume-applied', 'open-interchange', 'error'])

const { options } = useOptions()
const session = useSession({ options })
const file = ref(null)
const fileName = ref('')

const voices = computed(() => session.result.value?.score?.voices || [])
const voiceHints = computed(() => session.result.value?.voice_hints || [])
const SAMPLE_JIANPU = '1=C 4/4\n1 1 5 5 | 6 6 5- | 4 4 3 3 | 2 2 1-'

watch(() => props.appliedResult, (value) => {
  if (!value) return
  session.adoptResult(value)
  emit('consume-applied')
})

function pickFile(next) {
  file.value = next
  fileName.value = next?.name || ''
  session.importFile(next, 'auto')
}

function runSample() {
  session.importText(SAMPLE_JIANPU, 'jianpu-text')
}

async function convertLibrary(item) {
  const ok = await session.importLibrary(item.id)
  if (!ok) emit('error', session.error.value)
}
</script>

<template>
  <PageShell kicker="Page 01 / MIDI" title="MIDI → 口琴谱"
             subtitle="从内置免费曲库搜索或上传 MIDI / MusicXML / ABC，选曲即转换；结果统一落到标准简谱 + 三种琴型指法。">
    <template #actions>
      <button class="ghost" type="button" @click="emit('open-interchange')">口琴谱互转</button>
    </template>

    <LibrarySearch @convert="convertLibrary" />
    <SourceCard
      title="或上传自己的乐谱"
      subtitle="MIDI 保留速度/拍号/调号；MusicXML 保留声部与延音；ABC 适合手写小谱。"
      accept=".mid,.midi,.musicxml,.xml,.abc"
      accept-label="MIDI / MusicXML / ABC · 拖入即转换"
      :file-name="fileName"
      :busy="session.loading.value"
      submit-label="重新转换"
      :submit-disabled="!file"
      @file="pickFile"
      @submit="file && session.importFile(file, 'auto')"
      @clear="file = null; fileName = ''; session.reset()"
    >
      <template #actions>
        <button class="ghost" type="button" @click="runSample">载入示例：小星星简谱</button>
        <span class="source-tip">也可以直接把曲库下载的 MIDI 拖进来</span>
      </template>
    </SourceCard>

    <ParamBar :options="options" :voices="voices" :voice-hints="voiceHints"
              @change="session.setOptions" />

    <ResultWorkbench
      :session="session"
      empty-title="先选一首曲目或上传 MIDI"
      empty-hint="曲库 A 级可站内一键转换；本地上传支持 MIDI / MusicXML / ABC。"
      @open-interchange="emit('open-interchange')"
      @error="emit('error', $event)"
    >
      <template #empty-actions>
        <button class="ghost" type="button" @click="runSample">载入示例</button>
      </template>
    </ResultWorkbench>
  </PageShell>
</template>

<style scoped>
.source-tip { font-size: 10.5px; color: var(--text-faint); }
</style>
