<script setup lang="ts">
import { computed, nextTick, reactive, useId, watch } from 'vue'
import type { Schema } from '../api/client'
import { kindName } from '../posts'
import MarkdownBody from './MarkdownBody.vue'

type Draft = Schema['Draft']
type Field = 'title' | 'boardId' | 'bodyMarkdown' | 'originalUrl' | 'source' | 'reason'

const props = defineProps<{
  initial?: Draft
  boards: Schema['Catalog']['boards']
  busy?: boolean
  publishEnabled?: boolean
  readOnly?: boolean
}>()
const emit = defineEmits<{ save: [draft: Draft]; submit: [draft: Draft, summary?: string] }>()
const formId = useId()
const form = reactive({
  kind: 'article' as Draft['kind'],
  title: '', boardId: '', bodyMarkdown: '', tags: '', originalUrl: '', source: '', reason: '',
  privateNotes: '', summary: '',
})
const errors = reactive<Partial<Record<Field, string>>>({})
const external = computed(() => form.kind === 'external')
// Changing kind must never promote external draft notes to a public post body.
const draftBody = computed({
  get: () => external.value ? form.privateNotes : form.bodyMarkdown,
  set: (value: string) => {
    if (external.value) form.privateNotes = value
    else form.bodyMarkdown = value
  },
})

function clearErrors() {
  for (const field of Object.keys(errors) as Field[]) delete errors[field]
}

// Escape delimiters on display so appending a new tag cannot split an existing name.
function tagText(tags: string[] = []) {
  return tags.map(tag => tag.replace(/[\\,，]/g, '\\$&')).join(', ')
}

function readTags(value: string) {
  const original = props.initial?.tags
  if (original && value === tagText(original)) return [...original]
  const tags = new Set<string>()
  let tag = ''
  for (let i = 0; i < value.length; i++) {
    const char = value[i]
    if (char === '\\' && /[\\,，]/.test(value[i + 1] ?? '')) tag += value[++i]
    else if (char === ',' || char === '，') {
      if (tag.trim()) tags.add(tag.trim())
      tag = ''
    } else tag += char
  }
  if (tag.trim()) tags.add(tag.trim())
  return [...tags]
}

watch(() => props.initial, draft => {
  Object.assign(form, {
    kind: draft?.kind ?? 'article',
    title: draft?.title ?? '',
    boardId: draft?.boardId ?? '',
    bodyMarkdown: draft?.kind === 'external' ? '' : draft?.bodyMarkdown ?? '',
    privateNotes: draft?.kind === 'external' ? draft.bodyMarkdown ?? '' : '',
    summary: '',
    tags: tagText(draft?.tags),
    originalUrl: draft?.originalUrl ?? '',
    source: draft?.source ?? '',
    reason: draft?.reason ?? '',
  })
  clearErrors()
}, { immediate: true })

function validOriginalUrl(value: string) {
  if (!/^https?:\/\//.test(value) || /\s/.test(value)) return false
  try {
    return Boolean(new URL(value).hostname)
  } catch {
    return false
  }
}

async function emitDraft(action: 'save' | 'submit') {
  if (props.busy || props.readOnly) return
  clearErrors()
  const draft: Draft = {
    kind: form.kind,
    title: form.title.trim() || undefined,
    boardId: form.boardId || undefined,
    bodyMarkdown: draftBody.value.trim() ? draftBody.value : undefined,
    tags: readTags(form.tags),
  }
  if (external.value) {
    draft.originalUrl = form.originalUrl.trim() || undefined
    draft.source = form.source.trim() || undefined
    draft.reason = form.reason.trim() || undefined
  }

  if (action === 'submit') {
    if (!draft.title) errors.title = '请输入标题。'
    if (!draft.boardId) errors.boardId = '请选择板块。'
    if (!external.value && !draft.bodyMarkdown) errors.bodyMarkdown = '请输入正文。'
    if (external.value) {
      if (!draft.originalUrl) errors.originalUrl = '请输入原文地址。'
      if (!draft.source) errors.source = '请输入来源。'
      if (!draft.reason) errors.reason = '请输入推荐理由。'
    }
  }
  if (draft.originalUrl && !validOriginalUrl(draft.originalUrl)) {
    errors.originalUrl = '请输入有效的 HTTP 或 HTTPS 地址。'
  }

  const firstError = fields.find(field => fieldError(field.name))?.name
  if (firstError) {
    await nextTick()
    document.getElementById(formId + '-' + firstError)?.focus()
    return
  }

  if (action === 'save') emit('save', draft)
  else if (external.value && form.summary.trim()) emit('submit', draft, form.summary.trim())
  else emit('submit', draft)
}

const fields = [
  { name: 'title', label: '标题' },
  { name: 'boardId', label: '板块' },
  { name: 'tags', label: '标签' },
  { name: 'bodyMarkdown', label: '正文' },
  { name: 'originalUrl', label: '原文地址' },
  { name: 'source', label: '来源' },
  { name: 'reason', label: '推荐理由' },
] as const

function fieldError(name: typeof fields[number]['name']) {
  return name === 'tags' ? undefined : errors[name]
}
</script>

<template>
  <form novalidate @submit.prevent="emitDraft('submit')" @input="clearErrors">
    <label>
      稿件类型
      <select v-model="form.kind" :disabled="busy || readOnly" @change="clearErrors">
        <option v-for="(label, kind) in kindName" :key="kind" :value="kind">{{ label }}</option>
      </select>
    </label>
    <template v-for="field in fields" :key="field.name">
      <label v-if="external || !['originalUrl', 'source', 'reason'].includes(field.name)">
        {{ external && field.name === 'bodyMarkdown' ? '私有笔记（仅自己可见）' : field.label }}
        <select v-if="field.name === 'boardId'" :id="formId + '-boardId'" v-model="form.boardId"
          :disabled="busy || readOnly" :aria-invalid="Boolean(errors.boardId)"
          :aria-describedby="errors.boardId ? formId + '-boardId-error' : undefined">
          <option value="">请选择板块</option>
          <option v-if="form.boardId && !boards.some(board => board.id === form.boardId)" :value="form.boardId">
            已选板块 #{{ form.boardId }}
          </option>
          <option v-for="board in boards" :key="board.id" :value="board.id">{{ board.name }}</option>
        </select>
        <textarea v-else-if="field.name === 'bodyMarkdown'" :id="formId + '-bodyMarkdown'"
          v-model="draftBody" :rows="external ? 3 : 10" :disabled="busy || readOnly" :aria-invalid="Boolean(errors.bodyMarkdown)"
          :aria-describedby="errors.bodyMarkdown ? formId + '-bodyMarkdown-error' : undefined"
          :placeholder="external ? '随草稿保存，不进入公开摘要或审核快照' : '用 Markdown 记录思路和代码'"></textarea>
        <input v-else :id="formId + '-' + field.name" v-model="form[field.name]" :disabled="busy || readOnly"
          :inputmode="field.name === 'originalUrl' ? 'url' : undefined"
          :placeholder="field.name === 'tags' ? '用逗号分隔，标签内的逗号写作 \\,' : undefined"
          :aria-invalid="Boolean(fieldError(field.name))"
          :aria-describedby="fieldError(field.name) ? formId + '-' + field.name + '-error' : undefined" />
        <span v-if="fieldError(field.name)" :id="formId + '-' + field.name + '-error'" class="error" role="alert">
          {{ fieldError(field.name) }}
        </span>
      </label>
    </template>
    <label v-if="external && !readOnly">公开摘要（选填）
      <textarea :id="formId + '-summary'" v-model="form.summary" :disabled="busy" rows="4"
        placeholder="概述原文中可公开引用的内容" :aria-describedby="formId + '-summary-hint'"></textarea>
      <span class="muted" :id="formId + '-summary-hint'">仅随本次推荐提交，审核员和发布后的读者可见。保存草稿不含此项。</span>
    </label>
    <section v-if="!external && form.bodyMarkdown.trim()" class="draft-preview" aria-label="Markdown 预览">
      <h2>Markdown 预览</h2>
      <MarkdownBody :source="form.bodyMarkdown" />
    </section>
    <div v-if="!readOnly" class="draft-actions">
      <button type="button" class="primary" :disabled="busy" @click="emitDraft('save')">保存草稿</button>
      <button type="submit" :disabled="busy">
        {{ publishEnabled ? (external ? '提交外链推荐' : '发布帖子') : '检查发布条件' }}
      </button>
    </div>
  </form>
</template>

<style scoped>
label, input, select, textarea { min-width: 0 }
.draft-preview { min-width: 0; padding: 16px; border: 1px solid var(--line); border-radius: 8px }
.draft-preview h2 { margin: 0 0 12px; font-size: 1.1rem }
.draft-actions { display: flex; flex-wrap: wrap; gap: 10px }
</style>
