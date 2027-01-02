<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, isWriteRejected, writeOptions, type Schema } from '../api/client'
import ReceiptSummary from '../components/ReceiptSummary.vue'

type Candidate = Schema['Candidate']
type Draft = {
  version: number
  action: '' | 'approve' | 'link' | 'return'
  target: string
  reason: string
  checked: boolean
  stale: boolean
}
const props = defineProps<{
  candidates: Candidate[]
  loading: boolean
  loadError: string
  cursor: string
  next?: string
}>()
const labels = { approve: '通过', link: '关联', return: '退回', '': '未选择' }
const emit = defineEmits<{
  refresh: [cursor: string]
  resolved: [ids: string[]]
  locked: [value: boolean]
  denied: [error: ApiError]
  cancel: []
}>()
const choices = ref<Record<string, Draft>>({})
const selected = computed(() => props.candidates.filter(c => choices.value[c.candidateId]?.checked))
const error = ref('')
const busy = ref(false)
const attempt = ref<{ data: Schema['BatchDecisions']; key: string }>()
const results = ref<Schema['BatchDecisionResult']['items']>([])
const locked = computed(() => !!attempt.value || busy.value)
let disposed = false
onBeforeUnmount(() => { disposed = true })
watch(locked, value => emit('locked', value), { flush: 'sync' })

function validUrl(url?: string) {
  try { return ['http:', 'https:'].includes(new URL(url || '').protocol) }
  catch { return false }
}

// A refreshed row is not evidence that the reviewer saw its new contents.
watch(() => props.candidates, rows => {
  for (const row of rows) {
    const draft = choices.value[row.candidateId]
    if (draft && draft.version !== row.version) {
      draft.checked = false
      draft.stale = true
    }
  }
})

function toggle(row: Candidate) {
  if (locked.value || props.loading) return
  const id = row.candidateId
  const previous = choices.value[id]
  if (previous && !previous.stale && previous.version === row.version) {
    previous.checked = !previous.checked
  } else {
    choices.value[id] = {
      version: row.version, checked: true, stale: false,
      action: '', target: '', reason: previous?.reason ?? '',
    }
  }
  error.value = ''
}

function prepare() {
  const items: Schema['BatchDecisions']['items'] = []
  for (const row of selected.value) {
    const { candidateId } = row
    const pick = choices.value[candidateId]
    const reason = pick.reason.trim()
    const target = pick.target.trim()
    const prefix = '候选 #' + candidateId + ' '
    if (pick.stale || pick.version !== row.version) return prefix + '已更新，请重新核对。'
    if (!pick.action) return prefix + '请选择动作。'
    if (pick.action !== 'return' && !validUrl(row.originalUrl)) return prefix + '请先补全原文地址。'
    if (pick.action === 'link' && !/^[1-9][0-9]*$/.test(target)) return prefix + '请填写有效的原文编号。'
    if (!reason) return prefix + '请填写裁定理由。'
    const decision = pick.action === 'link'
      ? { action: pick.action, resourceId: target, reason }
      : { action: pick.action, reason }
    items.push({ candidateId, version: pick.version, decision })
  }
  if (!items.length) return '请先选择候选。'
  attempt.value = { key: crypto.randomUUID(), data: { items } }
  return ''
}

async function submit() {
  if (busy.value || props.loading || (props.loadError && !attempt.value)) return
  error.value = attempt.value ? '' : prepare()
  if (!attempt.value) return
  const { data, key } = attempt.value
  busy.value = true
  try {
    const result = await apiRequest<Schema['BatchDecisionResult']>('/candidate-decisions', writeOptions('POST', data, key))
    if (disposed) return
    attempt.value = undefined
    const done: string[] = []
    for (const { candidateId, result: outcome } of result.items) {
      const draft = choices.value[candidateId]
      if ('receiptId' in outcome) {
        done.push(candidateId)
        delete choices.value[candidateId]
      } else if (outcome.code === 'STATE_CONFLICT' || outcome.code === 'NOT_FOUND') {
        draft.checked = false
        draft.stale = true
      }
    }
    const updated = new Set(result.items.map(r => r.candidateId))
    results.value = [...results.value.filter(r => !updated.has(r.candidateId)), ...result.items]
    emit('resolved', done)
  } catch (e) {
    if (disposed) return
    if (e instanceof ApiError && [401, 403].includes(e.status)) {
      emit('denied', e)
      return
    }
    if (isWriteRejected(e)) attempt.value = undefined
    error.value = attempt.value ? '结果暂未确认，请重试原批次。' : explain(e)
  } finally {
    busy.value = false
  }
}

function cancel() {
  if (locked.value) return
  choices.value = {}
  results.value = []
  error.value = ''
  emit('cancel')
}
</script>

<template>
  <section class="panel batch" aria-labelledby="batch-decide-heading">
    <div class="actions">
      <h2 id="batch-decide-heading">批量审核</h2>
      <button type="button" :disabled="loading || locked" @click="emit('refresh', cursor)">刷新队列</button>
    </div>
    <p class="muted">仅提交本页勾选的候选。缺少有效链接时，请先补全或退回。</p>
    <p v-if="loadError" class="error" role="alert">{{ loadError }}</p>
    <p v-if="loading" role="status">正在读取候选…</p>
    <p v-else-if="!candidates.length && !loadError" class="muted">当前没有待审核候选。</p>
    <ul class="batch-list">
      <li v-for="row in candidates" :key="row.candidateId">
        <label>
          <input type="checkbox" :disabled="locked || loading || !!loadError"
            :checked="!!choices[row.candidateId]?.checked" @change="toggle(row)" />
          <strong>#{{ row.candidateId }} · {{ row.title || '未填写标题' }}</strong>
        </label>
        <p>{{ row.reason }} · 版本 {{ row.version }}</p>
        <a v-if="validUrl(row.originalUrl)" :href="row.originalUrl" target="_blank" rel="noopener noreferrer nofollow">{{ row.originalUrl }}</a>
        <p v-else class="error">缺少有效原文地址</p>
        <p v-if="row.summary">{{ row.summary }}</p>
        <p v-for="input in row.inputs" :key="input.receiptId" class="muted">
          <template v-if="input.kind === 'harvest'">{{ input.sourceName }} · 采集任务 #{{ input.runId }}</template>
          <template v-else-if="input.kind === 'member'">成员 #{{ input.memberId }}</template>
          <template v-else>收录批次 #{{ input.seedId }}</template>
          · 回执 #{{ input.receiptId }}
        </p>
        <p v-for="match in row.matches" :key="match.resourceId">
          原文 #{{ match.resourceId }} · {{ match.title }} · 相似度 {{ (match.similarity * 100).toFixed(1) }}%
        </p>
        <p v-if="choices[row.candidateId]?.stale" role="status" class="error">
          请重新核对后勾选。上次操作为 {{ labels[choices[row.candidateId].action] }}，理由为 {{ choices[row.candidateId].reason || '未填写' }}。
        </p>
      </li>
    </ul>
    <fieldset v-for="c in selected" :key="c.candidateId" class="batch-choice" :disabled="locked || loading">
      <legend>#{{ c.candidateId }} · {{ c.title || '未填写标题' }}</legend>
      <label>动作
        <select v-model="choices[c.candidateId].action">
          <option disabled value="">请选择动作</option>
          <option :disabled="!validUrl(c.originalUrl)" value="approve">通过并发布</option>
          <option :disabled="!validUrl(c.originalUrl)" value="link">关联已有原文</option>
          <option value="return">退回</option>
        </select>
      </label>
      <label v-if="choices[c.candidateId].action === 'link'">原文编号
        <input v-model.trim="choices[c.candidateId].target" inputmode="numeric" />
      </label>
      <label>理由
        <textarea v-model.trim="choices[c.candidateId].reason" required rows="2"></textarea>
      </label>
    </fieldset>
    <div class="actions">
      <button type="button" class="primary" :disabled="busy || loading || (!attempt && (!selected.length || !!loadError))" @click="submit">
        {{ attempt && !busy ? '重试原批次' : '提交批量审核' }}
      </button>
      <button type="button" :disabled="locked" @click="cancel">取消批量审核</button>
      <button v-if="cursor" type="button" :disabled="loading || locked" @click="emit('refresh', '')">回到首批</button>
      <button v-if="next" type="button" :disabled="loading || locked" @click="emit('refresh', next)">下一页 →</button>
    </div>
    <p v-if="busy" role="status">正在提交…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <ul v-if="results.length" class="batch-results" aria-live="polite">
      <li v-for="r in results" :key="r.candidateId">
        <strong>候选 #{{ r.candidateId }}</strong>
        <ReceiptSummary v-if="'receiptId' in r.result" :receipt="r.result" />
        <span v-else class="error">{{ r.result.code === 'STATE_CONFLICT' ? '审核冲突' : '未处理' }} · {{ r.result.message }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.batch, .batch-choice, .batch-choice label { display: grid; gap: 10px; min-width: 0 }
.batch { padding: clamp(16px, 2.3vw, 28px); overflow-wrap: anywhere }
.actions, .batch-list label { display: flex; align-items: center; gap: 10px }
.actions { flex-wrap: wrap }
.batch-list input { flex: none; width: auto }
.batch-list, .batch-results { margin: 0; padding: 0; list-style: none }
.batch-list li, .batch-results li { padding: 12px 0; border-top: 1px solid var(--line); display: grid; gap: 5px }
.batch-choice { padding: 14px; border: 1px solid var(--line); border-radius: 8px }
.batch-choice legend { max-width: 100%; font-weight: 600 }
.batch-choice :is(input,select,textarea) { width: 100%; min-width: 0 }
</style>
