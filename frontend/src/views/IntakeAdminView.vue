<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, isWriteRejected, writeOptions, type Schema } from '../api/client'
import CandidateBatch from '../components/CandidateBatch.vue'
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
const activeCursor = ref('')
const nextCursor = ref<string>()
const queueBusy = ref(false)
const queueError = ref('')
const selected = ref<Candidate>()
const selectionNotice = ref('')
const importing = ref(false)
const opened = ref(false)
const confirmation = ref<HTMLDialogElement>()
const actions = {approve:'通过并发布', link:'关联已有原文', return:'退回'}
type Choice = keyof typeof actions | ''
const drafts = new Map<string,{version:number;action:Choice;target:string;reason:string}>()
const action = ref<Choice>('')
const sources = ref<Schema['Catalog']['sources']>([])
function board(id?:string) {
  return boards.value.find(b => b.id === id)?.name || (id ? '板块 #' + id : '未指定板块')
}
function origin(url?:string) {
  try {
    const value = new URL(url || '')
    if (['http:','https:'].includes(value.protocol)) return value.host
  } catch { /* Keep malformed input as text only. */ }
}
function link(id:string) {
  action.value = 'link'
  target.value = id
  invalidField.value = undefined
  reasonInput.value?.focus()
}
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

// —— 补全候选信息（completeCandidate）——
const completing = ref(false)
const editTitle = ref('')
const editSummary = ref('')
const editOriginalUrl = ref('')
const editBoardId = ref('')
const editSource = ref('')
const editAttribution = ref('')
const completeBusy = ref(false)
const completeError = ref('')
const completeInvalid = ref(false)

const editBase = ref<Candidate>()
const completeAttempt = ref<WriteAttempt<Schema['CandidateEdit']>>()
const editLocked = computed(() => completeBusy.value || !!completeAttempt.value)
const outdated = computed(() => completing.value && (
  editBase.value?.candidateId !== selected.value?.candidateId ||
  editBase.value?.version !== selected.value?.version
))
const deciding = ref(false)
const batchLocked = ref(false)

function afterBatch(ids: string[]) {
  for (const id of ids) drafts.delete(id)
  candidates.value = candidates.value.filter(c => !ids.includes(c.candidateId))
  if (selected.value && ids.includes(selected.value.candidateId)) {
    selected.value = undefined
    opened.value = completing.value = false
  }
  void loadQueue()
}

function denyBatch(e: ApiError) {
  rejectAccess(e, accessVersion)
}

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
  if (decisionAttempt.value || completeAttempt.value) return
  confirmation.value?.close()
  if (!selected.value) {
    if (candidates.value.length && !decisionResults.value.length) choose(candidates.value[0])
    return
  }
  const { candidateId: id, version } = selected.value
  remember()
  selected.value = candidates.value.find(item => item.candidateId === id)
  if (selected.value?.version !== version) {
    drafts.delete(id)
    action.value = reason.value = target.value = ''
    selectionNotice.value = '候选 #' + id + ' 的资料已更新，请重新核对原文和匹配依据。'
  }
  if (!selected.value) {
    completing.value = false
    // A new arrival can move an unresolved item onto another cursor page.
    opened.value = false
    selectionNotice.value = '候选 #' + id + ' 已不在当前待审列表，请重新选择。'
  }
}

async function loadBoards() {
  const version = accessVersion
  catalogError.value = ''
  try {
    const catalog = await apiRequest<Schema['Catalog']>('/catalog')
    if (hasAccess(version)) {
      boards.value = catalog.boards
      sources.value = catalog.sources ?? []
    }
  } catch (e) {
    if (hasAccess(version)) catalogError.value = explain(e)
  }
}

async function loadQueue(cursor = activeCursor.value): Promise<void> {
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
    const pending = page.items.filter(item => item.status === 'pending')
    if (cursor && !pending.length && !decisionAttempt.value) {
      await loadQueue('')
      return
    }
    if (cursor !== activeCursor.value && !decisionAttempt.value) {
      completing.value = false
      remember()
      selected.value = undefined
      opened.value = false
    }
    activeCursor.value = cursor
    candidates.value = pending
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
  drafts.clear()
  confirmation.value?.close()
  sources.value = []
  importing.value = opened.value = false
  rows.value = [newRow()]
  boards.value = []
  catalogError.value = queueError.value = batchError.value = decisionError.value = receiptError.value = ''
  reason.value = target.value = selectionNotice.value = ''
  completing.value = deciding.value = false
  completeAttempt.value = editBase.value = undefined
  completeBusy.value = batchLocked.value = false
  completeError.value = ''
  invalidField.value = undefined
  batchReason.value = ''
  batchAttempt.value = undefined
  batchResults.value = []
  candidates.value = []
  activeCursor.value = ''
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

function remember() {
  if (selected.value) drafts.set(selected.value.candidateId, {
    version:selected.value.version,action:action.value,reason:reason.value,target:target.value,
  })
}
function choose(candidate: Candidate) {
  remember()
  completing.value = false
  selectionNotice.value = ''
  const draft = drafts.get(candidate.candidateId)
  const prior = draft?.version === candidate.version ? draft : undefined
  selected.value = candidate
  action.value = prior?.action ?? ''
  reason.value = prior?.reason ?? ''
  target.value = prior?.target ?? ''
  invalidField.value = undefined
  decisionError.value = ''
}

async function openDecision(candidate: Candidate) {
  if (decisionAttempt.value || editLocked.value || queueBusy.value || decisionBusy.value) return
  choose(candidate)
  opened.value = true
  await nextTick()
  decisionHeading.value?.focus({preventScroll:true})
  decisionHeading.value?.scrollIntoView?.({block:'nearest'})
}

async function cancelDecision() {
  if (editLocked.value) return
  const id = selected.value?.candidateId
  remember()
  opened.value = false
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

async function decide(confirmed = false) {
  const candidate = selected.value
  if (!admin.value || !candidate || completing.value || decisionBusy.value || queueBusy.value || receiptBusy.value) return
  if (!decisionAttempt.value) {
    if (!action.value || queueError.value) return
    if (action.value !== 'return' && !origin(candidate.originalUrl)) {
      decisionError.value = '请先补全原文地址，或选择退回。'
      return
    }
    invalidField.value = action.value === 'link' && !/^[1-9][0-9]*$/.test(target.value) ? 'target'
      : !reason.value ? 'reason' : undefined
    if (invalidField.value) {
      await nextTick()
      if (invalidField.value === 'target') targetInput.value?.focus()
      else reasonInput.value?.focus()
      return
    }
    if (!confirmed) {
      confirmation.value?.showModal()
      return
    }
    confirmation.value?.close()
    const data = action.value === 'link'
      ? { action: action.value, reason: reason.value, resourceId: target.value }
      : { action: action.value, reason: reason.value }
    decisionAttempt.value = { data, key: crypto.randomUUID() }
  }
  const version = accessVersion
  const { data, key } = decisionAttempt.value
  // Keep the only valid retry accessible if the viewport becomes narrow.
  opened.value = true
  decisionBusy.value = true
  decisionError.value = ''
  try {
    const result = await apiRequest<Receipt>(
      '/candidates/' + candidate.candidateId + '/decision', writeOptions('POST', data, key),
    )
    if (!hasAccess(version)) return
    drafts.delete(candidate.candidateId)
    opened.value = false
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
      if (e instanceof ApiError && [404,409].includes(e.status)) await loadQueue()
      if (!hasAccess(version) || selected.value?.candidateId !== candidate.candidateId) return
    }
    decisionError.value = decisionAttempt.value ? '暂时未确认裁定结果，请重试同一次裁定。' : explain(e)
  } finally {
    if (hasAccess(version)) decisionBusy.value = false
  }
}

function openComplete() {
  const candidate = selected.value
  if (!candidate || editLocked.value || queueBusy.value) return
  editBase.value = candidate
  editTitle.value = candidate.title ?? ''
  editSummary.value = candidate.summary ?? ''
  editOriginalUrl.value = candidate.originalUrl ?? ''
  editBoardId.value = candidate.boardId ?? ''
  editSource.value = candidate.source ?? ''
  editAttribution.value = candidate.attribution ?? ''
  completeError.value = ''
  completeInvalid.value = false
  completing.value = true
}

async function submitComplete() {
  const base = editBase.value
  if (!admin.value || !base || completeBusy.value || queueBusy.value || outdated.value || queueError.value) return
  if (!completeAttempt.value) {
    completeError.value = ''
    completeInvalid.value = !!editOriginalUrl.value && !origin(editOriginalUrl.value)
    if (completeInvalid.value) return
    if (!editTitle.value || !editBoardId.value) {
      completeError.value = '请填写标题并选择板块。'
      return
    }
    const data: Schema['CandidateEdit'] = {
      version: base.version, title: editTitle.value, boardId: editBoardId.value,
      summary: editSummary.value,
    }
    if (editOriginalUrl.value) data.originalUrl = editOriginalUrl.value
    if (editSource.value) data.source = editSource.value
    if (editAttribution.value) data.attribution = editAttribution.value
    completeAttempt.value = { data, key: crypto.randomUUID() }
  }
  const version = accessVersion
  const { data, key } = completeAttempt.value
  completeBusy.value = true
  completeError.value = ''
  try {
    const updated = await apiRequest<Candidate>('/candidates/' + base.candidateId, writeOptions('PUT', data, key))
    if (!hasAccess(version)) return
    completeAttempt.value = editBase.value = undefined
    completing.value = false
    const id = base.candidateId
    drafts.delete(id)
    action.value = reason.value = target.value = ''
    if (updated.status === 'pending') {
      selected.value = updated
      candidates.value = candidates.value.map(c => c.candidateId === id ? updated : c)
      selectionNotice.value = '已保存候选 #' + id + '，请核对最新的原文和匹配依据。'
    } else {
      candidates.value = candidates.value.filter(c => c.candidateId !== id)
      selected.value = undefined
      opened.value = false
      selectionNotice.value = '候选 #' + id + (updated.status === 'merged'
        ? ' 已合并至候选 #' + updated.mergedInto : ' 已关联已有原文')
      if (updated.receiptIds?.length) {
        relatedIds.value = updated.receiptIds
        decisionResults.value = []
        await refreshReceipts()
        if (!hasAccess(version)) return
      }
    }
    await loadQueue()
  } catch (e) {
    if (rejectAccess(e, version)) return
    if (isWriteRejected(e)) completeAttempt.value = undefined
    completeError.value = completeAttempt.value ? '保存结果暂未确认，请重试同一次补全。' : explain(e)
    if (e instanceof ApiError && [404,409].includes(e.status)) await loadQueue()
  } finally {
    if (hasAccess(version)) completeBusy.value = false
  }
}
</script>

<template>
  <main class="intake">
    <header><h1>外链审核</h1><RouterLink v-if="admin" to="/inbox#governance">举报管理 →</RouterLink></header>
    <p v-if="!admin" class="error" role="alert">
      此页面仅管理员可访问。
      <button v-if="denied && session.roles.includes('admin')" type="button" @click="denied = false">重新加载</button>
    </p>
    <template v-else>
      <nav aria-label="外链管理">
        <button :aria-pressed="!importing && !deciding" :disabled="batchLocked" @click="importing=false; deciding=false">待审核</button>
        <button :aria-pressed="deciding" :disabled="!!decisionAttempt || decisionBusy || editLocked || batchBusy" @click="importing=false; deciding=true">批量审核</button>
        <button :aria-pressed="importing" :disabled="!!decisionAttempt || decisionBusy || editLocked || batchLocked" @click="importing=true; deciding=false">批量收录</button>
      </nav>
      <p v-if="catalogError" class="error" role="alert">
        板块加载失败。{{ catalogError }} <button type="button" @click="loadBoards">重试板块加载</button>
      </p>
      <CandidateBatch v-show="deciding" :candidates="candidates" :loading="queueBusy" :load-error="queueError"
        :cursor="activeCursor" :next="nextCursor" @refresh="loadQueue" @resolved="afterBatch"
        @denied="denyBatch" @locked="batchLocked = $event" @cancel="deciding = false" />
      <section v-if="importing" class="panel seed" aria-labelledby="seed-heading">
        <h2 id="seed-heading">批量收录</h2>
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

      <template v-else-if="!deciding">
        <p v-if="selectionNotice" class="notice" role="status">{{ selectionNotice }}</p>
        <p v-if="queueError" class="error" role="alert">{{ queueError }} <button @click="loadQueue()">重新加载</button></p>
        <section v-if="decisionResults.length" class="panel receipts" aria-labelledby="decision-results">
          <h3 id="decision-results" ref="resultHeading" tabindex="-1">裁定结果</h3>
          <ul role="status">
            <li v-for="receipt in decisionResults" :key="receipt.receiptId"><ReceiptSummary :receipt="receipt" /></li>
          </ul>
          <button type="button" :disabled="receiptBusy || decisionBusy" @click="refreshReceipts">刷新相关回执</button>
          <p v-if="receiptError" class="error" role="alert">{{ receiptError }}</p>
        </section>
        <div class="workspace" :class="{ opened }">
          <section class="panel queue" aria-labelledby="queue-heading">
            <div class="actions">
              <h2 id="queue-heading">待审核候选</h2>
              <button class="plain" type="button" :disabled="queueBusy || decisionBusy || editLocked" @click="loadQueue()">刷新队列</button>
            </div>
            <p v-if="queueBusy" role="status" class="message">正在读取候选…</p>
            <p v-else-if="!candidates.length && !queueError" role="status" class="message">当前没有待审核候选。</p>
            <button v-for="item in candidates" :key="item.candidateId" class="candidate"
              :id="'intake-decide-' + item.candidateId" type="button" :disabled="!!decisionAttempt || decisionBusy || queueBusy || editLocked"
              :aria-current="selected?.candidateId === item.candidateId"
              :aria-label="'裁定候选 #' + item.candidateId + ' ' + (item.title || '未填写标题')" @click="openDecision(item)">
              <small>#{{ item.candidateId }} · {{ board(item.boardId) }}</small>
              <strong>{{ item.title || '未填写标题' }}</strong>
              <span>{{ origin(item.originalUrl) || '未提供有效网址' }}<template v-if="item.attribution"> · {{ item.attribution }}</template></span>
              <em v-if="item.matches.length">{{ item.matches.length }} 篇相似原文</em>
            </button>
            <div v-if="activeCursor || nextCursor" class="actions pages">
              <button v-if="activeCursor" :disabled="queueBusy || !!decisionAttempt || decisionBusy || editLocked" @click="loadQueue('')">回到首批</button>
              <button v-if="nextCursor" :disabled="queueBusy || !!decisionAttempt || decisionBusy || editLocked" @click="loadQueue(nextCursor)">下一页 →</button>
            </div>
          </section>

          <form v-if="selected" class="panel review" aria-labelledby="decision-heading" novalidate @submit.prevent="decide()">
            <button type="button" class="back plain" :disabled="!!decisionAttempt || editLocked" @click="cancelDecision">← 返回队列</button>
            <div class="meta">候选 #{{ selected.candidateId }} · {{ board(selected.boardId) }}
              <span v-if="selected.sourceId">{{ sources.find(s=>s.id===selected?.sourceId)?.name || '内容源 #' + selected.sourceId }}</span>
            </div>
            <h2 id="decision-heading" ref="decisionHeading" tabindex="-1">{{ selected.title || '未填写标题' }}</h2>
            <p v-for="input in selected.inputs" :key="input.receiptId" class="muted">
              <template v-if="input.kind === 'harvest'">{{ input.sourceName }} · 采集任务 #{{ input.runId }} · </template>
              回执 #{{ input.receiptId }}
            </p>
            <p v-if="selected.source">来源　{{ selected.source }}</p>
            <button type="button" class="plain" :disabled="!!decisionAttempt || editLocked || queueBusy" @click="completing ? (completing = false) : openComplete()">{{ completing ? '收起补全' : '补全信息' }}</button>
            <div v-if="completing" class="complete">
              <p v-if="outdated" class="error" role="alert">
                资料已更新到第 {{ selected.version }} 版，旧表单不能直接保存。请核对后重新载入。
                <button type="button" @click="openComplete">放弃旧输入并载入最新资料</button>
              </p>
              <fieldset :disabled="editLocked || outdated">
                <label>标题 <input v-model.trim="editTitle" required /></label>
                <label>摘要 <textarea v-model.trim="editSummary" rows="2"></textarea></label>
                <label>原文地址
                  <input v-model.trim="editOriginalUrl" type="url" placeholder="https://…" :aria-invalid="completeInvalid" @input="completeInvalid = false" />
                  <span v-if="completeInvalid" class="error">请输入有效的 http(s) 地址。</span>
                </label>
                <label>板块
                  <select v-model="editBoardId" required>
                    <option value="">未指定</option>
                    <option v-for="board in boards" :key="board.id" :value="board.id">{{ board.name }}</option>
                  </select>
                </label>
                <label>来源 <input v-model.trim="editSource" /></label>
                <label>署名 <input v-model.trim="editAttribution" /></label>
              </fieldset>
              <div class="actions">
                <button class="primary" type="button" :disabled="completeBusy || queueBusy || outdated || !!queueError" @click="submitComplete()">
                  {{ completeAttempt && !completeBusy ? '重试补全' : '保存补全' }}
                </button>
              </div>
              <p v-if="completeBusy" class="muted" role="status">正在保存…</p>
              <p v-if="completeError && !outdated" class="error" role="alert">{{ completeError }}</p>
            </div>
            <a v-if="origin(selected.originalUrl)" :href="selected.originalUrl" target="_blank" rel="noopener noreferrer nofollow">
              {{ origin(selected.originalUrl) }} · 阅读原文 ↗
            </a>
            <p v-if="selected.originalUrl" class="url">{{ selected.originalUrl }}</p>
            <p v-if="selected.attribution">署名　{{ selected.attribution }}</p>
            <p v-if="selected.summary">{{ selected.summary }}</p>
            <p v-if="selected.submittedReason">推荐理由　{{ selected.submittedReason }}</p>
            <div class="compare">
              <strong>送审原因</strong>　{{ selected.reason }}
              <ul v-if="selected.matches.length" aria-label="相似原文">
                <li v-for="match in selected.matches" :key="match.resourceId">
                  <div>{{ match.title }}<small>原文 #{{ match.resourceId }} · 相似度 {{ (match.similarity * 100).toFixed(1) }}%</small></div>
                  <button type="button" :aria-pressed="action==='link' && target===match.resourceId" :disabled="!!decisionAttempt || completing || !origin(selected.originalUrl)"
                    @click="link(match.resourceId)">{{ action==='link' && target===match.resourceId ? '已选择' : '选择关联' }}</button>
                </li>
              </ul>
              <p v-else class="muted">没有相似原文。</p>
            </div>
            <template v-if="!completing">
              <label>裁定动作
                <select v-model="action" required :disabled="!!decisionAttempt" @change="invalidField = undefined">
                  <option disabled value="">请选择裁定动作</option>
                  <option v-for="(label, value) in actions" :key="value" :value="value"
                    :disabled="value !== 'return' && !origin(selected.originalUrl)">{{ label }}</option>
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
                <textarea ref="reasonInput" v-model.trim="reason" required rows="3" :disabled="!!decisionAttempt"
                  :aria-invalid="invalidField === 'reason'"
                  :aria-describedby="invalidField === 'reason' ? 'intake-reason-error' : undefined"
                  @input="invalidField = undefined"></textarea>
                <span v-if="invalidField === 'reason'" id="intake-reason-error" class="error" role="alert">请输入裁定理由。</span>
              </label>
              <div class="actions">
                <button class="primary" type="submit" :disabled="!action || decisionBusy || queueBusy || receiptBusy || (!!queueError && !decisionAttempt)">
                  {{ decisionAttempt ? '重试裁定' : '核对裁定' }}
                </button>
                <button type="button" :disabled="!!decisionAttempt || editLocked" @click="cancelDecision">返回队列</button>
              </div>
            </template>
            <p v-if="decisionBusy" role="status">正在裁定…</p>
            <p v-if="decisionError" class="error" role="alert">{{ decisionError }}</p>
          </form>
          <p v-else-if="candidates.length" class="panel message choose">请选择左侧候选查看详情</p>
        </div>
        <dialog ref="confirmation" aria-labelledby="check-decision">
          <template v-if="selected && action">
            <h2 id="check-decision">确认{{ actions[action] }}？</h2>
            <strong>候选 #{{ selected.candidateId }} · {{ selected.title || '未填写标题' }}</strong>
            <p>{{ origin(selected.originalUrl) || selected.attribution }} · {{ board(selected.boardId) }}</p>
            <p v-if="action==='link'">关联原文 #{{ target }}　{{ selected.matches.find(m=>m.resourceId===target)?.title }}</p>
            <blockquote>{{ reason }}</blockquote>
            <div class="actions">
              <button autofocus @click="confirmation?.close()">取消</button>
              <button class="primary" :disabled="queueBusy || decisionBusy || receiptBusy" @click="decide(true)">确认裁定</button>
            </div>
          </template>
        </dialog>
      </template>
    </template>
  </main>
</template>

<style scoped>
.intake { max-width: 1080px; margin: 24px auto 64px; overflow-wrap: anywhere }
header, nav, .actions, .compare li { display: flex; align-items: center; gap: 12px; flex-wrap: wrap }
header, .queue .actions, .compare li { justify-content: space-between }
header a, .plain { font-size: 14px; color: var(--blue) }
nav { border-bottom: 1px solid var(--line); margin: 14px 0 20px; gap: 26px }
nav button { background: none; color: var(--muted); border: 0; border-bottom: 3px solid transparent; border-radius: 0; font-weight: 600; padding: 10px 0 }
nav button[aria-pressed=true] { color: var(--blue); border-color: var(--blue) }
.workspace { display: grid; grid-template-columns: minmax(280px, 34%) minmax(0,1fr); gap: 20px; align-items: start }
.queue { overflow: auto; max-height: calc(100dvh - 115px) }
.queue h2 { font-size: 16px }
.queue .actions { padding: 16px 20px }
.candidate { display: grid; gap: 5px; text-align: left; width: 100%; padding: 16px 20px; border-radius: 0; border: 0; border-top: 1px solid var(--line); overflow-wrap: anywhere }
.candidate:hover, .candidate[aria-current=true] { background: var(--soft); box-shadow: inset 3px 0 var(--blue) }
.candidate[aria-current=true] strong { color: var(--blue) }
.candidate:focus-visible { outline-offset: -4px }
small, .url, .candidate span { color: var(--muted); font-size: 13px; display: block }
em { justify-self: start; color: #885113; background: #fff3db; padding: 2px 8px; font-size: 12px; border-radius: 6px; font-style: normal }
.review, .seed, .receipts { padding: clamp(16px, 2.3vw, 28px) }
.review { font-size: 14px; color: var(--text) }
.review h2 { margin: 7px 0; font-size: 21px; color: var(--ink) }
.review p { margin-top: 7px }
.review .meta { color: var(--blue); font-weight: 600 }
.compare { background: #f4f7fb; padding: 14px 16px; border-radius: 10px; margin: 16px 0 }
.compare ul { margin: 0; padding: 0; max-height: 30dvh; overflow: auto }
.compare li { padding-top: 10px; margin-top: 10px; border-top: 1px solid var(--line) }
.compare li div { flex: 1 1 155px }
.compare button { padding: 6px 10px; color: var(--blue) }
.compare button[aria-pressed=true] { background: var(--blue); color: white }
label { display: grid; gap: 6px; font-weight: 600 }
.review label { margin-block: 14px }
textarea, select, input { font-weight: 400; width: 100% }
.review .actions, dialog .actions { justify-content: end }
.seed, .seed form { display: grid; gap: 16px }
.seed-row { display: grid; gap: 12px; min-width: 0; margin: 0; padding: 14px; border: 1px solid var(--line); border-radius: 8px }
.receipts { margin-bottom: 18px }
dialog { width: min(460px, 92vw); border-radius: 14px; padding: 24px; border: 0; color: var(--ink); overflow-wrap: anywhere }
dialog::backdrop { background: #12243b66 }
dialog h2 { margin-bottom: 12px }
dialog blockquote { margin: 16px 0; padding: 12px; background: var(--subtle); max-height: 28dvh; overflow: auto }
.back { display: none }
@media (min-width: 640px) { .seed-row { grid-template-columns: repeat(2, minmax(0, 1fr)) } }
@media (max-width:760px) {
  .workspace { display: block }
  .queue { max-height: none }
  .opened .queue, .workspace:not(.opened) .review, .choose { display: none }
  .back { display: block; margin-bottom: 14px }
  .review h2 { font-size: 19px }
}
.complete, .complete fieldset, .complete label { display: grid; gap: 10px; min-width: 0 }
.complete { margin-top: 14px }
.complete fieldset { border: 0; padding: 0; margin: 0 }
</style>
