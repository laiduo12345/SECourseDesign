<script setup lang="ts">
import { computed, nextTick, reactive, ref, useId, watch } from 'vue'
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

const savedForm = ref('')
const dirty = computed(() => !props.readOnly && JSON.stringify(form) !== savedForm.value)
function markSaved() {
  // Public summaries and fields for an inactive kind are never sent with the draft.
  savedForm.value = JSON.stringify({
    ...form, summary: '', bodyMarkdown: external.value ? '' : form.bodyMarkdown,
    privateNotes: external.value ? form.privateNotes : '', originalUrl: external.value ? form.originalUrl : '',
    source: external.value ? form.source : '', reason: external.value ? form.reason : '',
  })
}
const unsavedExtras = computed(() => {
  const fields = []
  if (form.summary) fields.push('外链公开摘要')
  if (external.value ? form.bodyMarkdown : form.privateNotes || form.originalUrl || form.source || form.reason) {
    fields.push('切换稿件类型前填写的内容')
  }
  return fields.join('和')
})
defineExpose({ dirty, unsavedExtras, markSaved, prepareSave: () => prepare('save') })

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
  markSaved()
}, { immediate: true })

function validOriginalUrl(value: string) {
  if (!/^https?:\/\//.test(value) || /\s/.test(value)) return false
  try {
    return Boolean(new URL(value).hostname)
  } catch {
    return false
  }
}

async function prepare(action: 'save' | 'submit') {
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

  return draft
}

async function emitDraft(action: 'save' | 'submit') {
  const draft = await prepare(action)
  if (!draft) return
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
// Place both selectors together without changing the title-first validation order.
const displayFields = [fields[1], fields[0], ...fields.slice(2)]

function fieldError(name: typeof fields[number]['name']) {
  return name === 'tags' ? undefined : errors[name]
}

function format(left: string, right: string, example: string) {
  const field = document.getElementById(formId + '-bodyMarkdown') as HTMLTextAreaElement
  const start = field.selectionStart
  const text = field.value.slice(start, field.selectionEnd) || example
  field.setRangeText(left + text + right)
  field.dispatchEvent(new Event('input', {bubbles:true}))
  field.focus()
  field.setSelectionRange(start + left.length, start + left.length + text.length)
}
</script>

<template>
  <form class="editor" novalidate @submit.prevent="emitDraft('submit')" @input="clearErrors">
    <div class="fields panel">
      <label>
        稿件类型
        <select v-model="form.kind" :disabled="busy || readOnly" @change="clearErrors">
          <option v-for="(label, kind) in kindName" :key="kind" :value="kind">{{ label }}</option>
        </select>
      </label>
      <template v-for="field in displayFields" :key="field.name">
        <div class="field" :class="field.name" v-if="external || !['originalUrl', 'source', 'reason'].includes(field.name)">
          <label :for="formId + '-' + field.name">{{ external && field.name === 'bodyMarkdown' ? '私有笔记（仅自己可见）' : field.label }}</label>
          <div v-if="field.name === 'bodyMarkdown' && !external && !readOnly" class="formatting" role="group" aria-label="Markdown 格式">
            <button type="button" :disabled="busy" @click="format('## ', '', '小标题')">标题</button>
            <button type="button" :disabled="busy" @click="format('**', '**', '加粗文字')"><b>加粗</b></button>
            <button type="button" :disabled="busy" @click="format('[', '](https://)', '链接文字')">链接</button>
            <button type="button" :disabled="busy" @click="format('\n```\n', '\n```\n', '代码')">代码块</button>
          </div>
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
        </div>
      </template>
      <label v-if="external && !readOnly">公开摘要（选填）
        <textarea :id="formId + '-summary'" v-model="form.summary" :disabled="busy" rows="4"
          placeholder="概述原文中可公开引用的内容" :aria-describedby="formId + '-summary-hint'"></textarea>
        <span class="muted" :id="formId + '-summary-hint'">仅随本次推荐提交，审核员和发布后的读者可见。保存草稿不含此项。</span>
      </label>
    </div>
    <section class="panel draft-preview" :aria-label="external ? '外链预览' : 'Markdown 预览'">
      <h2>{{ external ? '外链推荐预览' : 'Markdown 预览' }}</h2>
      <span class="kind" :class="form.kind">{{ kindName[form.kind] }}</span>
      <h3>{{ form.title.trim() || '未命名稿件' }}</h3>
      <div class="tags" v-if="form.tags.trim() && !external">
        <span v-for="tag in readTags(form.tags)" :key="tag"># {{ tag }}</span>
      </div>
      <template v-if="external">
        <p class="muted">{{ form.source }} {{ form.originalUrl }}</p>
        <p v-if="form.reason">{{ form.reason }}</p>
        <p v-if="form.summary">{{ form.summary }}</p>
        <p class="muted">私有笔记仅保存在草稿中。</p>
      </template>
      <MarkdownBody v-else-if="form.bodyMarkdown.trim()" :source="form.bodyMarkdown" />
      <p v-else class="muted">输入正文后，在这里查看排版。</p>
    </section>
    <div v-if="!readOnly" class="editor-footer">
      <slot name="feedback" />
      <div class="draft-actions">
        <button type="button" :disabled="busy" @click="emitDraft('save')">保存草稿</button>
        <button type="submit" class="primary" :disabled="busy">
          {{ publishEnabled ? (external ? '提交外链推荐' : '发布帖子') : '检查发布条件' }}
        </button>
      </div>
    </div>
  </form>
</template>

<style scoped>
.editor { grid-template-columns: minmax(0, 1.1fr) minmax(0, 1fr); align-items: start }
.fields, .draft-preview { padding: clamp(15px, 2vw, 24px); min-width: 0 }
.fields { display: grid; gap: 15px; grid-template-columns: repeat(2,minmax(0, 1fr)) }
.field { display: grid; gap: 6px; grid-template-columns: minmax(0, 1fr) }
.fields > * { grid-column: 1 / -1; min-width: 0 }
.fields > :first-child { grid-column: 1; grid-row: 1 }
.fields > .boardId { grid-column: 2; grid-row: 1; align-self: start }
.fields > label { align-self: start }
.fields .muted, .error { font-size: 13px; font-weight: 400 }
.formatting { display: flex; flex-wrap: wrap; padding: 2px; border-radius: 8px; background: var(--subtle) }
.formatting button { padding: 6px 10px; font-size: 13px; background: transparent; border: 0 }
.formatting button:hover { background: white }
.draft-preview { position: sticky; top: calc(var(--header) + 18px); max-height: calc(100dvh - var(--header) - 48px); overflow: auto; overflow-wrap: anywhere }
.draft-preview h2 { font-size: 16px; border-bottom: 1px solid var(--line); padding-bottom: 14px; margin-bottom: 18px }
.draft-preview h3 { font-size: 21px; margin-top: 6px }
.draft-preview p { margin-top: 14px; white-space: pre-wrap }
.editor-footer { grid-column: 1; position: sticky; bottom: 0; background: #f4f6fa; padding: 10px 0 max(10px, env(safe-area-inset-bottom)); margin-top: -12px }
.draft-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 10px }
@media (max-width: 860px) {
  .editor { grid-template-columns: minmax(0,1fr) }
  .draft-preview { position: static; max-height: 48dvh; grid-row: 3 }
  .editor-footer { grid-row: 2 }
  .fields { gap: 12px }
  .formatting button { padding: 7px }
}
</style>
