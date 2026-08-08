/** Shared result-area logic for the two conversion pages (pure-ish composable). */
import { computed, ref } from 'vue'
import { downloadBlob } from '../api.js'
import { buildSheet, svgString, svgToPng, tabText } from '../sheet/layout.js'
import {
  allConfirmed, buildReviewItems, pendingCount, reviewReducer, unresolvedMarkers,
} from '../review/store.js'
import { usePlayer } from '../synth/usePlayer.js'

export function useSheetResult({ convert, midi }) {
  // convert(optsSnapshot) -> Promise<result>   midi(optsSnapshot) -> Promise<blob>
  const result = ref(null)
  const sheet = ref(null)
  const reviewItems = ref([])
  const loading = ref(false)
  const error = ref(null)
  const busy = ref('')
  const selectedNote = ref(null)
  const lastOpts = ref(null)
  const player = usePlayer()

  const confirmed = computed(() => allConfirmed(reviewItems.value))
  const pending = computed(() => pendingCount(reviewItems.value))

  async function run(optsSnapshot) {
    loading.value = true
    error.value = null
    selectedNote.value = null
    player.stop()
    lastOpts.value = optsSnapshot
    try {
      result.value = await convert(optsSnapshot)
      sheet.value = buildSheet(result.value)
      reviewItems.value = buildReviewItems(result.value)
    } catch (e) {
      result.value = null
      sheet.value = null
      reviewItems.value = []
      error.value = { message: e.message, code: e.code || '' }
    } finally {
      loading.value = false
    }
  }

  function timbreVariant(backend) {
    return backend === 'diatonic' ? 'ten-hole' : 'chromatic'
  }

  function playAll(backend) {
    if (player.playing.value) {
      player.stop()
      return
    }
    player.playSequence(result.value.melody, timbreVariant(backend))
  }

  function onNoteClick(cell, backend) {
    selectedNote.value = cell
    if (cell.midi != null) player.playNote(cell.midi, timbreVariant(backend))
  }

  function reviewAction(type, id, midi) {
    reviewItems.value = reviewReducer(reviewItems.value, { type, id, midi })
  }

  function locate(measure) {
    const cell = sheet.value?.cells.find((c) => c.measure === measure)
    if (cell) selectedNote.value = cell
  }

  async function copyText() {
    const markers = unresolvedMarkers(reviewItems.value, result.value)
    await navigator.clipboard.writeText([tabText(result.value), ...markers].join('\n'))
    busy.value = '已复制文本 tab'
  }

  async function exportPng() {
    const blob = await svgToPng(svgString(sheet.value))
    downloadBlob(blob, 'harp-tab.png')
    busy.value = '已下载 PNG'
  }

  async function exportMidi() {
    const blob = await midi(lastOpts.value)
    downloadBlob(blob, 'harp-tab.mid')
    busy.value = '已下载 MIDI'
  }

  return {
    result, sheet, reviewItems, loading, error, busy, selectedNote, player,
    confirmed, pending, run, playAll, onNoteClick, reviewAction, locate,
    copyText, exportPng, exportMidi,
  }
}
