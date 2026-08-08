<script setup>
defineProps({
  message: { type: String, required: true },
  code: { type: String, default: '' },
})
</script>

<template>
  <div class="error-card">
    <div>{{ message }}</div>
    <div v-if="code" class="code">{{ code }}</div>
  </div>
</template>
