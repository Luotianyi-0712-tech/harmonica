<script setup>
import CorrectionEditor from './CorrectionEditor.vue'

defineProps({
  result: { type: Object, default: null },
  busy: { type: Boolean, default: false },
})
const emit = defineEmits(['apply', 'cancel'])
</script>

<template>
  <CorrectionEditor :result="result" mode="melody" :busy="busy"
                    @apply="emit('apply', $event)" @cancel="emit('cancel')" />
</template>
