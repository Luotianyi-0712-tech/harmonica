<script setup>
import { ref } from 'vue'

const dragging = ref(false)

function onDrop(e) {
  e.preventDefault()
  dragging.value = false
}
</script>

<template>
  <div class="card">
    <h2>音频 → 口琴谱</h2>
    <div style="display:flex;align-items:center;gap:10px;margin-bottom:14px">
      <span class="badge" style="display:inline-block;font-size:11px;font-weight:600;
            color:#065f46;background:var(--accent-pale);border:1px solid var(--accent-border);
            padding:3px 10px;border-radius:999px">功能规划中</span>
      <span style="font-size:13px;color:var(--text-soft)">音频转录模块开发完成后接入，界面已预留</span>
    </div>
    <div
      @dragover.prevent="dragging = true"
      @dragleave="dragging = false"
      @drop="onDrop"
      style="border:2px dashed var(--accent-border);border-radius:var(--radius);
             padding:48px 20px;text-align:center;background:var(--surface-alt);
             opacity:0.75">
      <div style="font-size:15px;color:var(--text-soft)">将音频文件拖到此处，或点击选择文件</div>
      <div style="font-size:12.5px;color:var(--text-faint);margin-top:8px">
        支持 mp3 / wav / flac（复音转录为研究级难题，本栏目将在引擎输入层就绪后开放）
      </div>
      <div style="margin-top:16px">
        <input type="file" accept=".mp3,.wav,.flac,.ogg,.m4a" disabled>
      </div>
    </div>
  </div>
</template>
