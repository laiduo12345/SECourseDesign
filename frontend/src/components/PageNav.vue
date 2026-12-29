<script setup lang="ts">
import { computed, ref, watch } from 'vue'
const props = defineProps<{
  label: string; page: number; total: number; size: number; sizes?: number[]; busy?: boolean
}>()
const emit = defineEmits<{ go: [page: number]; resize: [size: number] }>()
const last = computed(() => Math.max(1, Math.ceil(props.total / props.size)))
const jump = ref<number | string>('')
watch(() => props.page, () => { jump.value = '' })
const pages = computed(() => {
  const end = last.value
  const start = Math.max(2, Math.min(props.page - 1, end - 3))
  const result = [1]
  if (start > 2) result.push(start === 3 ? 2 : 0)
  for (let i = start; i < end && i < start + 3; i++) result.push(i)
  if (end > start + 3) result.push(end === start + 4 ? end - 1 : 0)
  if (end > 1) result.push(end)
  return result
})
function go(value: number) {
  if (!props.busy && Number.isInteger(value) && value >= 1 && value <= last.value && value !== props.page) emit('go', value)
}
</script>

<template>
  <nav class="pager" :aria-label="label + '分页'" v-if="last > 1 || sizes">
    <span class="count">共 {{ total }} 条</span>
    <div class="numbers" v-if="last > 1">
      <button type="button" :disabled="busy || page <= 1" aria-label="上一页" @click="go(page - 1)">‹</button>
      <template v-for="(n, index) in pages" :key="index">
        <button v-if="n" type="button" :aria-label="'第 ' + n + ' 页'" :aria-current="page === n ? 'page' : undefined"
          :disabled="busy" @click="go(n)">{{ n }}</button>
        <span v-else aria-hidden="true">…</span>
      </template>
      <button type="button" :disabled="busy || page >= last" aria-label="下一页" @click="go(page + 1)">›</button>
    </div>
    <select v-if="sizes" aria-label="每页条数" :value="size" :disabled="busy"
      @change="emit('resize', Number(($event.target as HTMLSelectElement).value))">
      <option v-for="n in sizes" :key="n" :value="n">{{ n }} 条 / 页</option>
    </select>
    <form v-if="last > 1" @submit.prevent="go(Number(jump))">
      <input v-model="jump" type="number" min="1" :max="last" required inputmode="numeric" :disabled="busy"
        aria-label="跳转页码" :placeholder="String(page)" />
      <span>/ {{ last }}</span>
      <button type="submit" :disabled="busy">跳转</button>
    </form>
  </nav>
</template>

<style scoped>
.pager, .numbers, form { display: flex; align-items: center; flex-wrap: wrap; justify-content: center; gap: 6px }
.pager { width: 100%; gap: 12px 18px; color: var(--muted); font-size: 14px; font-variant-numeric: tabular-nums; container-type: inline-size }
.numbers { gap: 4px }
.pager :is(button,select,input) { border-radius: 7px; padding: 4px 8px; height: 36px; color: var(--text); font-size: 14px }
.pager input { width: 52px; text-align: center; appearance: textfield }
input::-webkit-inner-spin-button { appearance: none }
.numbers button { min-width: 36px; border-color: transparent; font-weight: 500 }
.numbers button[aria-label$="一页"] { font-size: 22px; line-height: 1; border-color: var(--line) }
.numbers button:hover:not(:disabled) { background: var(--soft) }
.numbers button[aria-current], .numbers button[aria-current]:hover:not(:disabled) { background: var(--blue); color: white }
@container (max-width: 620px) {
  .numbers { order: -1; width: 100%; gap: 2px }
  .numbers button { min-width: 32px; padding: 3px 5px }
  .pager :is(select, input) { font-size: 16px }
}
</style>
