<script setup lang="ts">
import { reactive, ref } from 'vue'
import type { Schema } from '../api/client'
import { defaultFilters, kindName, qualities, type Filters } from '../posts'

const props = defineProps<{ catalog: Schema['Catalog']; filters: Filters }>()
const emit = defineEmits<{ apply: [filters: Filters] }>()
const dialog = ref<HTMLDialogElement>()
const draft = reactive({ ...defaultFilters })
function open() {
  Object.assign(draft, props.filters)
  dialog.value?.showModal()
}
function reset() {
  Object.assign(draft, defaultFilters, { entry: props.filters.entry, q: props.filters.q, sort: props.filters.sort })
}
function submit() {
  emit('apply', { ...draft })
  dialog.value?.close()
}
defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" aria-labelledby="filter-name" @click.self="dialog?.close()">
    <form @submit.prevent="submit">
      <header>
        <h2 id="filter-name">筛选帖子</h2>
        <button type="button" class="plain" aria-label="关闭筛选" @click="dialog?.close()">×</button>
      </header>
      <label>板块
        <select v-model="draft.boardId" aria-label="板块">
          <option value="">全部板块</option>
          <option v-for="board in catalog.boards" :key="board.id" :value="board.id">{{ board.name }}</option>
        </select>
      </label>
      <label>标签
        <select v-model="draft.tag" aria-label="标签">
          <option value="">全部标签</option>
          <option v-for="tag in catalog.tags" :key="tag.id" :value="tag.name">{{ tag.name }}</option>
        </select>
      </label>
      <label v-if="draft.entry !== 'questions'">类型
        <select v-model="draft.kind" aria-label="类型" @change="draft.kind !== 'external' && (draft.source = '')">
          <option value="">全部类型</option>
          <option v-for="(label, value) in kindName" :key="value" :value="value">{{ label }}</option>
        </select>
      </label>
      <label v-if="draft.entry !== 'featured'">质量状态
        <select v-model="draft.quality">
          <option value="">全部状态</option>
          <option v-for="(label, value) in qualities" :key="value" :value="value">{{ label }}</option>
        </select>
      </label>
      <label v-if="draft.entry !== 'questions' && (!draft.kind || draft.kind === 'external')">外链来源
        <input v-model.trim="draft.source" list="sources" placeholder="全部来源" />
        <datalist id="sources"><option v-for="s in catalog.sources" :key="s.id" :value="s.name" /></datalist>
      </label>
      <label>作者编号<input v-model.trim="draft.authorId" inputmode="numeric" pattern="[1-9][0-9]*" placeholder="全部作者" /></label>
      <footer>
        <button type="button" class="plain" @click="reset">重置</button>
        <button type="button" @click="dialog?.close()">取消</button>
        <button class="primary">应用筛选</button>
      </footer>
    </form>
  </dialog>
</template>

<style scoped>
dialog { margin: 0 0 0 auto; width: min(390px, 96vw); max-width: none; padding: 0; height: 100dvh; max-height: none; border-radius: 16px 0 0 16px; overscroll-behavior: contain }
form { display: grid; gap: 16px; padding: 0 22px; grid-template-columns: minmax(0, 1fr) }
header, footer { display: flex; align-items: center; gap: 12px; position: sticky; background: white; padding-block: 15px }
header { top: 0; border-bottom: 1px solid var(--line); justify-content: space-between }
header button { font-size: 24px; line-height: 1; width: 36px }
footer { bottom: 0; border-top: 1px solid var(--line); padding-bottom: max(18px, env(safe-area-inset-bottom)) }
footer .plain { margin-right: auto; color: var(--blue) }
label { display: grid; gap: 5px; font-weight: 600; font-size: 14px }
input, select { width: 100%; font-size: 16px; font-weight: 400 }
</style>
