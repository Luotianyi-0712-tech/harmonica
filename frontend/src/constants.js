/** Shared UI constants (kept out of components so tests can import them). */

export const KEYS = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']

export const TRANSPOSE_OPTIONS = [
  { value: 0, label: '不转调（保持原调）' },
  { value: 2, label: '+2（C→D）' },
  { value: 4, label: '+4（C→E）' },
  { value: 5, label: '+5（C→F）' },
  { value: -2, label: '-2（C→降B）' },
  { value: 7, label: '+7（C→G）' },
]

export const BACKENDS = [
  { value: 'chromatic', label: '半音阶（12 孔 C）' },
  { value: 'diatonic', label: '十孔（里希特）' },
  { value: 'tremolo', label: '复音（双簧片）' },
]

export const BACKEND_LABELS = Object.fromEntries(BACKENDS.map((b) => [b.value, b.label]))

export const TARGET_DEFAULTS = {
  backend: 'chromatic',
  harp_key: 'C',
  position: 1,
  bend_level: 'L2',
  overblow: false,
  transpose_semitones: 0,
}

export const FMT_OPTIONS = [
  { value: 'auto', label: '自动识别' },
  { value: 'midi', label: 'MIDI' },
  { value: 'musicxml', label: 'MusicXML' },
  { value: 'abc', label: 'ABC' },
  { value: 'tab', label: '口琴 tab' },
  { value: 'note-names', label: '音名谱' },
  { value: 'jianpu-text', label: '简谱文本' },
]

export const EXPORT_FORMATS = [
  { value: 'png', label: 'PNG 图片', ext: 'png' },
  { value: 'pdf', label: 'PDF 乐谱', ext: 'pdf' },
  { value: 'svg', label: 'SVG 矢量', ext: 'svg' },
  { value: 'midi', label: 'MIDI 音频', ext: 'mid' },
  { value: 'text', label: '文本 tab', ext: 'txt' },
]

export const APP_VERSION = 'v2-m5'
