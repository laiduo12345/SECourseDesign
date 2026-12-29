<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, isWriteRejected, writeOptions, type Schema } from '../api/client'
import ReceiptSummary from '../components/ReceiptSummary.vue'
import { useSession } from '../session'

type SeedRow = Schema['SeedBatch']['items'][number]
type Candidate = Schema['Candidate']
type Receipt = Schema['Receipt']
type WriteAttempt<T> = { data: T; key: string }

const session = useSession()
const denied = ref(false)
const admin = computed(() => !denied.value && session.roles.includes('admin'))
let accessVersion = 0
let queueRequest = 0
let nextRow = 1
const newRow = (): SeedRow => ({
  rowKey: String(nextRow++), originalUrl: '', title: '', source: '', boardId: '',
})
const boards = ref<Schema['Catalog']['boards']>([])
const catalogError = ref('')
const rows = ref<SeedRow[]>([newRow()])
const batchReason = ref('')
const batchBusy = ref(false)
const batchError = ref('')
const batchAttempt = ref<WriteAttempt<Schema['SeedBatch']>>()
const batchResults = ref<Receipt[]>([])
const candidates = ref<Candidate[]>([])
const nextCursor = ref<string>()
const queueBusy = ref(false)
const queueError = ref('')
const selected = ref<Candidate>()
const selectionNotice = ref('')
const action = ref<Schema['IntakeDecision']['action']>('approve')
const reason = ref('')
const target = ref('')
const targetInput = ref<HTMLInputElement>()
const reasonInput = ref<HTMLTextAreaElement>()
const invalidField = ref<'target' | 'reason'>()
const decisionHeading = ref<HTMLElement>()
const resultHeading = ref<HTMLElement>()
const decisionBusy = ref(false)
const decisionError = ref('')
const decisionAttempt = ref<WriteAttempt<Schema['IntakeDecision']>>()
const decisionResults = ref<Receipt[]>([])
const receiptError = ref('')
const receiptBusy = ref(false)
const relatedIds = ref<string[]>([])

function hasAccess(version: number) {
  return admin.value && version === accessVersion
}

onBeforeUnmount(() => { accessVersion++ })

// A GET can revoke the view before the session store has observed a role change.
function rejectAccess(e: unknown, version: number) {
  if (!hasAccess(version)) return true
  if (!(e instanceof ApiError) || (e.status !== 401 && e.status !== 403)) return false
  denied.value = true
  void session.restore()
  return true
}

function reconcileSelection() {
  // A lost decision response can itself explain why the candidate disappeared.
  // Keep that exact request available for idempotent replay, never a new decision.
  if (!selected.value || decisionAttempt.value) return
  const id = selected.value.candidateId
  selected.value = candidates.value.find(item => item.candidateId === id)
  if (!selected.value) selectionNotice.value = '候选 #' + id + ' 已不在当前待审列表，请重新选择。'
}

async function loadBoards() {
  const version = accessVersion
  catalogError.value = ''
  try {
    const catalog = await apiRequest<Schema['Catalog']>('/catalog')
    if (hasAccess(version)) boards.value = catalog.boards
  } catch (e) {
    if (hasAccess(version)) catalogError.value = explain(e)
  }
}

async function loadQueue(cursor?: string) {
  if (!admin.value) return
  const version = accessVersion
  const request = ++queueRequest
  queueBusy.value = true
  queueError.value = ''
  const query = new URLSearchParams({ status: 'pending' })
  if (cursor) query.set('cursor', cursor)
  try {
    const page = await apiRequest<Schema['CandidatesPage']>('/candidates?' + query)
    if (!hasAccess(version) || request !== queueRequest) return
    candidates.value = page.items.filter(item => item.status === 'pending')
    nextCursor.value = page.nextCursor
    reconcileSelection()
  } catch (e) {
    if (!rejectAccess(e, version) && request === queueRequest) queueError.value = explain(e)
  } finally {
    if (hasAccess(version) && request === queueRequest) queueBusy.value = false
  }
}

watch(admin, granted => {
  accessVersion++
  if (granted) {
    void loadBoards()
    void loadQueue()
    return
  }
  rows.value = [newRow()]
  boards.value = []
  catalogError.value = queueError.value = batchError.value = decisionError.value = receiptError.value = ''
  reason.value = target.value = selectionNotice.value = ''
  invalidField.value = undefined
  batchReason.value = ''
  batchAttempt.value = undefined
  batchResults.value = []
  candidates.value = []
  nextCursor.value = undefined
  selected.value = undefined
  decisionAttempt.value = undefined
  decisionResults.value = []
  relatedIds.value = []
  batchBusy.value = queueBusy.value = decisionBusy.value = receiptBusy.value = false
}, { immediate: true, flush: 'sync' })

async function importBatch() {
  if (!admin.value || batchBusy.value) return
  if (!batchAttempt.value) {
    batchAttempt.value = {
      key: crypto.randomUUID(),
      data: { reason: batchReason.value, items: rows.value.map(row => ({ ...row })) },
    }
    batchResults.value = []
  }
  const version = accessVersion
  const { data, key } = batchAttempt.value
  batchBusy.value = true
  batchError.value = ''
  try {
    const results = await apiRequest<Schema['BatchResult']>('/seed-imports', writeOptions('POST', data, key))
    if (!hasAccess(version)) return
    batchResults.value = results.receipts
    batchAttempt.value = undefined
    rows.value = [newRow()]
    batchReason.value = ''
    await loadQueue()
  } catch (e) {
    if (rejectAccess(e, version)) return
    if (isWriteRejected(e)) batchAttempt.value = undefined
    batchError.value = batchAttempt.value ? '暂时未确认导入结果，请重试同一批次。' : explain(e)
  } finally {
    if (hasAccess(version)) batchBusy.value = false
  }
}

async function openDecision(candidate: Candidate) {
  selectionNotice.value = ''
  selected.value = candidate
  action.value = 'approve'
  reason.value = ''
  target.value = ''
  invalidField.value = undefined
  decisionError.value = ''
  await nextTick()
  decisionHeading.value?.focus()
}

async function cancelDecision() {
  const id = selected.value?.candidateId
  selected.value = undefined
  await nextTick()
  document.getElementById('intake-decide-' + id)?.focus()
}

async function refreshReceipts() {
  if (!admin.value || receiptBusy.value) return
  const version = accessVersion
  receiptBusy.value = true
  receiptError.value = ''
  try {
    const results = await Promise.allSettled(relatedIds.value.map(id =>
      apiRequest<Receipt>('/receipts/' + id).catch(e => {
        rejectAccess(e, version)
        throw e
      }),
    ))
    if (!hasAccess(version)) return
    const updated = new Map<string, Receipt>()
    for (const result of results) {
      if (result.status === 'fulfilled') updated.set(result.value.receiptId, result.value)
    }
    const primary = decisionResults.value.find(receipt => receipt.receiptId === relatedIds.value[0])
    if (primary && !updated.has(primary.receiptId)) updated.set(primary.receiptId, primary)
    decisionResults.value = [...updated.values()]
    batchResults.value = batchResults.value.map(receipt => updated.get(receipt.receiptId) ?? receipt)
    if (results.some(result => result.status === 'rejected')) receiptError.value = '部分回执读取失败，可以重新查询。'
  } finally {
    if (hasAccess(version)) receiptBusy.value = false
  }
}

async function decide() {
  const candidate = selected.value
  if (!admin.value || !candidate || decisionBusy.value || queueBusy.value || receiptBusy.value) return
  if (!decisionAttempt.value) {
    invalidField.value = action.value === 'link' && !/^[1-9][0-9]*$/.test(target.value) ? 'target'
      : !reason.value ? 'reason' : undefined
    if (invalidField.value) {
      await nextTick()
      if (invalidField.value === 'target') targetInput.value?.focus()
      else reasonInput.value?.focus()
      return
    }
    const data = action.value === 'link'
      ? { action: action.value, reason: reason.value, resourceId: target.value }
      : { action: action.value, reason: reason.value }
    decisionAttempt.value = { data, key: crypto.randomUUID() }
  }
  const version = accessVersion
  const { data, key } = decisionAttempt.value
  decisionBusy.value = true
  decisionError.value = ''
  try {
    const result = await apiRequest<Receipt>(
      '/candidates/' + candidate.candidateId + '/decision', writeOptions('POST', data, key),
    )
    if (!hasAccess(version)) return
    decisionResults.value = [result]
    const batchIds = batchResults.value.filter(receipt => receipt.candidateId === candidate.candidateId)
      .map(receipt => receipt.receiptId)
    relatedIds.value = [...new Set([result.receiptId, ...(candidate.receiptIds ?? []), ...batchIds])]
    batchResults.value = batchResults.value.map(receipt => receipt.receiptId === result.receiptId ? result : receipt)
    candidates.value = candidates.value.filter(item => item.candidateId !== candidate.candidateId)
    selected.value = undefined
    decisionAttempt.value = undefined
    await nextTick()
    resultHeading.value?.focus()
    await Promise.all([loadQueue(), refreshReceipts()])
  } catch (e) {
    if (rejectAccess(e, version)) return
    if (isWriteRejected(e)) {
      decisionAttempt.value = undefined
      reconcileSelection()
      if (e instanceof ApiError && e.status === 409) await loadQueue()
      if (!hasAccess(version)) return
    }
    decisionError.value = decisionAttempt.value ? '暂时未确认裁定结果，请重试同一次裁定。' : explain(e)
  } finally {
    if (hasAccess(version)) decisionBusy.value = false
  }
}
</script>

<template>
  <main class="panel composer intake">
    <h1>外链管理</h1>
    <p v-if="!admin" class="error" role="alert">
      此页面仅管理员可访问。
      <button v-if="denied && session.roles.includes('admin')" type="button" @click="denied = false">重新加载</button>
    </p>
    <template v-else>
      <section aria-labelledby="seed-heading">
        <h2 id="seed-heading">批量收录</h2>
        <p v-if="catalogError" class="error" role="alert">
          板块加载失败。{{ catalogError }} <button type="button" @click="loadBoards">重试板块加载</button>
        </p>
        <form @submit.prevent="importBatch">
          <label>遴选理由
            <textarea v-model.trim="batchReason" rows="2" required :disabled="!!batchAttempt"></textarea>
          </label>
          <fieldset v-for="(row, index) in rows" :key="row.rowKey" class="seed-row" :disabled="!!batchAttempt">
            <legend>第 {{ index + 1 }} 行</legend>
            <label>标题 <input v-model.trim="row.title" required /></label>
            <label>原文地址 <input v-model.trim="row.originalUrl" type="url" pattern="https?://\S+" required /></label>
            <label>来源 <input v-model.trim="row.source" required /></label>
            <label>板块
              <select v-model="row.boardId" required>
                <option value="">请选择板块</option>
                <option v-for="board in boards" :key="board.id" :value="board.id">{{ board.name }}</option>
              </select>
            </label>
            <button v-if="rows.length > 1" type="button" @click="rows.splice(index, 1)">删除第 {{ index + 1 }} 行</button>
          </fieldset>
          <div class="actions">
            <button type="button" :disabled="!!batchAttempt" @click="rows.push(newRow())">添加一行</button>
            <button class="primary" type="submit" :disabled="batchBusy || !boards.length">
              {{ batchAttempt ? '重试导入' : '导入本批' }}
            </button>
          </div>
        </form>
        <p v-if="batchBusy" role="status">正在导入…</p>
        <p v-if="batchError" class="error" role="alert">{{ batchError }}</p>
        <section v-if="batchResults.length" aria-labelledby="batch-results">
          <h3 id="batch-results">逐行导入结果</h3>
          <ol role="status">
            <li v-for="receipt in batchResults" :key="receipt.receiptId"><ReceiptSummary :receipt="receipt" /></li>
          </ol>
        </section>
      </section>

      <section aria-labelledby="queue-heading">
        <h2 id="queue-heading">待审核候选</h2>
        <div class="actions">
          <button type="button" :disabled="queueBusy || decisionBusy" @click="loadQueue()">刷新队列</button>
          <button v-if="nextCursor" type="button" :disabled="queueBusy || !!selected || decisionBusy"
            @click="loadQueue(nextCursor)">下一页</button>
        </div>
        <p v-if="queueBusy" role="status">正在读取候选…</p>
        <p v-else-if="queueError" class="error" role="alert">{{ queueError }}</p>
        <p v-else-if="!candidates.length" role="status">当前没有待审核候选。</p>
        <p v-if="selectionNotice" role="status">{{ selectionNotice }}</p>
        <article v-for="candidate in candidates" :key="candidate.candidateId" class="candidate">
          <h3>{{ candidate.title || '未填写标题' }} · #{{ candidate.candidateId }}</h3>
          <p v-if="candidate.summary">{{ candidate.summary }}</p>
          <p v-if="candidate.originalUrl">原文地址 {{ candidate.originalUrl }}</p>
          <p v-if="candidate.boardId">板块 #{{ candidate.boardId }}</p>
          <p v-if="candidate.sourceId">内容源 #{{ candidate.sourceId }}</p>
          <p v-if="candidate.attribution">署名 {{ candidate.attribution }}</p>
          <p v-if="candidate.submittedReason">推荐理由 {{ candidate.submittedReason }}</p>
          <p>送审原因 {{ candidate.reason }}</p>
          <ul v-if="candidate.matches.length" aria-label="相似原文">
            <li v-for="match in candidate.matches" :key="match.resourceId">
              {{ match.title }} · 原文 #{{ match.resourceId }} · 相似度 {{ (match.similarity * 100).toFixed(1) }}%
            </li>
          </ul>
          <p v-else class="muted">没有相似原文。</p>
          <button :id="'intake-decide-' + candidate.candidateId" type="button" :disabled="!!selected || decisionBusy || queueBusy"
            :aria-label="'裁定候选 #' + candidate.candidateId" @click="openDecision(candidate)">裁定</button>
        </article>
        <form v-if="selected" class="candidate" aria-labelledby="decision-heading" novalidate @submit.prevent="decide">
          <h3 id="decision-heading" ref="decisionHeading" tabindex="-1">裁定候选 #{{ selected.candidateId }}</h3>
          <label>裁定动作
            <select v-model="action" :disabled="!!decisionAttempt" @change="invalidField = undefined">
              <option value="approve">通过</option>
              <option value="link">关联已有原文</option>
              <option value="return">退回</option>
            </select>
          </label>
          <label v-if="action === 'link'">关联的原文编号
            <input ref="targetInput" v-model.trim="target" list="intake-match-ids" inputmode="numeric"
              required :disabled="!!decisionAttempt" :aria-invalid="invalidField === 'target'"
              :aria-describedby="invalidField === 'target' ? 'intake-target-error' : undefined"
              @input="invalidField = undefined" />
            <span v-if="invalidField === 'target'" id="intake-target-error" class="error" role="alert">
              请选择或输入有效的原文编号。
            </span>
            <datalist id="intake-match-ids">
              <option v-for="match in selected.matches" :key="match.resourceId" :value="match.resourceId">{{ match.title }}</option>
            </datalist>
          </label>
          <label>裁定理由
            <textarea ref="reasonInput" v-model.trim="reason" required rows="2" :disabled="!!decisionAttempt"
              :aria-invalid="invalidField === 'reason'"
              :aria-describedby="invalidField === 'reason' ? 'intake-reason-error' : undefined"
              @input="invalidField = undefined"></textarea>
            <span v-if="invalidField === 'reason'" id="intake-reason-error" class="error" role="alert">请输入裁定理由。</span>
          </label>
          <div class="actions">
            <button class="primary" type="submit" :disabled="decisionBusy || queueBusy || receiptBusy">
              {{ decisionAttempt ? '重试裁定' : '确认裁定' }}
            </button>
            <button type="button" :disabled="!!decisionAttempt" @click="cancelDecision">取消</button>
          </div>
          <p v-if="decisionBusy" role="status">正在裁定…</p>
          <p v-if="decisionError" class="error" role="alert">{{ decisionError }}</p>
        </form>
        <section v-if="decisionResults.length" aria-labelledby="decision-results">
          <h3 id="decision-results" ref="resultHeading" tabindex="-1">裁定结果</h3>
          <ul role="status">
            <li v-for="receipt in decisionResults" :key="receipt.receiptId"><ReceiptSummary :receipt="receipt" /></li>
          </ul>
          <button type="button" :disabled="receiptBusy || decisionBusy" @click="refreshReceipts">刷新相关回执</button>
          <p v-if="receiptError" class="error" role="alert">{{ receiptError }}</p>
        </section>
      </section>
    </template>
  </main>
</template>

<style scoped>
.intake { overflow-wrap: anywhere; max-width: 1160px; background: transparent; border: none; box-shadow: none; padding: 0; display: grid; gap: 20px; align-items: start }
.intake h1 { grid-column: 1 / -1; margin: 0 }
.intake > section { min-width: 0; display: grid; grid-template-columns: minmax(0,1fr); gap: 14px; background: white; padding: clamp(14px, 2vw, 24px); border-radius: 14px; border: 1px solid var(--line) }
.candidate { font-size: 14px }
.candidate h3 { font-size: 16px }
.candidate ul { margin: 0; padding-left: 19px }
.candidate > button { justify-self: start; color: var(--blue) }
form.candidate { background: #f7faff; border-color: #c0d3fb }
@media(min-width: 1000px) { .intake { grid-template-columns: repeat(2,minmax(0,1fr)) } }
.seed-row, .candidate { display: grid; gap: 10px; min-width: 0; margin: 0; padding: 14px; border: 1px solid var(--line); border-radius: 8px }
.actions { display: flex; flex-wrap: wrap; gap: 8px }
@media (min-width: 640px) {
  .seed-row { grid-template-columns: repeat(2, minmax(0, 1fr)) }
}
</style>
