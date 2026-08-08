<script setup>
defineProps({
  items: { type: Array, required: true },
  confirmed: { type: Boolean, required: true },
  pending: { type: Number, required: true },
})
const emit = defineEmits(['accept', 'reject', 'replace', 'locate'])

function label(midi) {
  const pcs = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
  return `${pcs[((midi % 12) + 12) % 12]}${Math.floor(midi / 12) - 1}`
}
</script>

<template>
  <div class="card">
    <h2>复核面板
      <span v-if="pending" style="font-size:13px;color:var(--warn);font-weight:400">
        {{ pending }} 条待确认，确认后启用导出
      </span>
      <span v-else style="font-size:13px;color:var(--accent-strong);font-weight:400">已全部确认，可导出</span>
    </h2>
    <div v-if="!items.length" style="font-size:13.5px;color:var(--text-faint)">
      本转换无弯音/改音点（半音阶后端通常无此列表）。
    </div>
    <table v-else style="width:100%;border-collapse:collapse;font-size:13px">
      <thead>
        <tr style="text-align:left;color:var(--text-faint)">
          <th style="padding:6px">类型</th>
          <th style="padding:6px">小节</th>
          <th style="padding:6px">内容</th>
          <th style="padding:6px">原因</th>
          <th style="padding:6px">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="it in items" :key="it.id"
            :style="{ background: it.status === 'rejected' ? 'var(--danger-pale)' : 'transparent' }">
          <td style="padding:6px">{{ it.kind === 'bend' ? '弯音点' : '改音点' }}</td>
          <td style="padding:6px;cursor:pointer" @click="emit('locate', it.measure)">第 {{ it.measure }} 小节</td>
          <td style="padding:6px">
            <template v-if="it.kind === 'bend'">{{ label(it.note_midi) }} → {{ it.tab }}</template>
            <template v-else>{{ label(it.original_midi) }} → {{ label(it.replaced_midi) }}</template>
            <span v-if="it.status === 'rejected'" style="color:var(--danger)">（未解决）</span>
          </td>
          <td style="padding:6px;color:var(--text-soft)">{{ it.reason }}</td>
          <td style="padding:6px">
            <template v-if="it.kind === 'sub' && it.status === 'pending'">
              <select v-model="it.replacement" @change="emit('replace', it.id, Number(it.replacement))">
                <option v-for="c in it.candidates" :key="c" :value="c">{{ label(c) }}</option>
              </select>
              <button class="ghost" style="margin-left:6px" @click="emit('accept', it.id)">接受</button>
              <button class="ghost" style="margin-left:6px" @click="emit('reject', it.id)">拒绝</button>
            </template>
            <span v-else-if="it.kind === 'sub'" style="color:var(--accent-strong)">
              {{ it.status === 'accepted' ? '已接受' : '已拒绝' }}
            </span>
            <span v-else-if="it.status === 'pending'">
              <button class="ghost" @click="emit('accept', it.id)">确认</button>
            </span>
            <span v-else style="color:var(--accent-strong)">已确认</span>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
