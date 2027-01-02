<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, isWriteRejected, writeOptions, type Schema } from '../api/client'
import ReceiptSummary from '../components/ReceiptSummary.vue'
import { useSession } from '../session'

type Run = Schema['RunsPage']['items'][number]
type Source = Schema['Source']

const session = useSession()
const denied = ref(false)
const admin = computed(() => !denied.value && session.roles.includes('admin'))
let accessVersion = 0
let listRequest = 0
let detailRequest = 0

const statusLabel: Record<Schema['RunResult']['status'], string> = {
  queued: '排队中',
  running: '进行中',
  completed: '已完成',
  failed: '失败',
}
const initialOutcomeLabel: Record<Schema['RunItemsPage']['items'][number]['initialOutcome'], string> = {
  published: '已发布',
  linked: '已关联',
  pending: '待审核',
  failed: '失败',
}

// 来源列表（筛选 + 名称映射 + 手动采集目标）
const sources = ref<Source[]>([])
const sourcesBusy = ref(false)
const sourcesError = ref('')

// 采集任务列表
const selectedSourceId = ref('')
const runs = ref<Run[]>([])
const runsNext = ref<string>()
const runsBusy = ref(false)
const runsError = ref('')

// 任务详情（条目回执）
const selectedRun = ref<Run>()
const runItems = ref<Schema['RunItemsPage']['items']>([])
const runItemsNext = ref<string>()
const runItemsBusy = ref(false)
const runItemsError = ref('')

// 手动采集
const posting = ref('')
const unconfirmed = new Map<string, string>()
const source = computed(() => sources.value.find(s => s.sourceId === selectedSourceId.value))
const active = computed(() => runs.value.some(row => row.sourceId === selectedSourceId.value &&
  (row.run.status === 'running' || row.run.status === 'queued')))
const canHarvest = computed(() => !!source.value?.config.enabled && !active.value &&
  !posting.value && !runsBusy.value && !runsError.value)
const harvestError = ref('')
const harvestNotice = ref('')

function hasAccess(version: number) {
  return version === accessVersion
}

onBeforeUnmount(() => { accessVersion++ })

function rejectAccess(e: unknown, version: number) {
  if (!hasAccess(version)) return true
  if (!(e instanceof ApiError) || (e.status !== 401 && e.status !== 403)) return false
  denied.value = true
  void session.restore()
  return true
}

function sourceName(id: string) {
  return sources.value.find(s => s.sourceId === id)?.config.name || '内容源 #' + id
}

async function loadSources() {
  if (!admin.value || sourcesBusy.value) return
  const version = accessVersion
  sourcesBusy.value = true
  sourcesError.value = ''
  try {
    const all: Source[] = []
    let cursor: string | undefined
    do {
      const path = cursor ? '/sources?cursor=' + encodeURIComponent(cursor) : '/sources'
      const page: Schema['SourcesPage'] = await apiRequest(path)
      if (!hasAccess(version)) return
      all.push(...page.items)
      cursor = page.nextCursor
    } while (cursor)
    sources.value = all
  } catch (e) {
    if (!rejectAccess(e, version)) sourcesError.value = explain(e)
  } finally {
    if (hasAccess(version)) sourcesBusy.value = false
  }
}

function clearDetails() {
  ++detailRequest
  selectedRun.value = undefined
  runItems.value = []
  runItemsNext.value = undefined
  runItemsError.value = ''
  runItemsBusy.value = false
}

function changeSource() {
  clearDetails()
  runs.value = []
  runsNext.value = undefined
  harvestError.value = harvestNotice.value = ''
  void loadRuns()
}

// When refreshing an expanded list, read through its previous boundary so a
// newly queued run cannot push the selected batch off the visible pages.
async function loadRuns(cursor = '') {
  if (!admin.value) return
  const version = accessVersion
  const request = ++listRequest
  const id = selectedSourceId.value
  const current = () => hasAccess(version) && listRequest === request && id === selectedSourceId.value
  runsBusy.value = true
  runsError.value = ''
  const end = cursor ? undefined : runs.value.at(-1)?.run.runId
  const rows = cursor ? [...runs.value] : []
  let next: string | undefined = cursor
  try {
    do {
      const query = new URLSearchParams()
      if (id) query.set('sourceId', id)
      if (next) query.set('cursor', next)
      const page: Schema['RunsPage'] = await apiRequest('/harvest-runs?' + query)
      if (!current()) return
      rows.push(...page.items)
      next = page.nextCursor
      if (!end || page.items.some(row => row.run.runId === end)) break
    } while (next)
    runs.value = rows
    runsNext.value = next
    if (selectedRun.value) {
      const updated = rows.find(row => row.run.runId === selectedRun.value?.run.runId)
      if (updated) selectedRun.value = updated
      else clearDetails()
    }
  } catch (e) {
    if (current() && !rejectAccess(e, version)) runsError.value = explain(e)
  } finally {
    if (current()) runsBusy.value = false
  }
}

function openRun(run: Run) {
  clearDetails()
  selectedRun.value = run
  void loadRunItems()
}

async function loadRunItems(cursor = '') {
  const id = selectedRun.value?.run.runId
  if (!admin.value || !id) return
  const version = accessVersion
  const request = ++detailRequest
  const current = () => hasAccess(version) && detailRequest === request && selectedRun.value?.run.runId === id
  runItemsBusy.value = true
  runItemsError.value = ''
  const keep = cursor ? 0 : runItems.value.length
  const items = cursor ? [...runItems.value] : []
  let next: string | undefined = cursor
  try {
    do {
      const query = new URLSearchParams()
      if (next) query.set('cursor', next)
      const page: Schema['RunItemsPage'] = await apiRequest('/harvest-runs/' + id + '/items?' + query)
      if (!current()) return
      items.push(...page.items)
      next = page.nextCursor
    } while (next && items.length < keep)
    runItems.value = items
    runItemsNext.value = next
  } catch (e) {
    if (current() && !rejectAccess(e, version)) runItemsError.value = explain(e)
  } finally {
    if (current()) runItemsBusy.value = false
  }
}

async function refresh() {
  await Promise.all([loadRuns(), loadRunItems(), loadSources()])
}

async function enqueue(row?: Run) {
  if (!admin.value || posting.value || runsBusy.value) return
  if (row ? row.run.status !== 'failed' : !canHarvest.value) return
  const version = accessVersion
  const path = row ? '/harvest-runs/' + row.run.runId + '/retry' : '/sources/' + selectedSourceId.value + '/runs'
  const key = unconfirmed.get(path) ?? crypto.randomUUID()
  unconfirmed.set(path, key)
  posting.value = path
  harvestError.value = harvestNotice.value = ''
  try {
    const result = await apiRequest<Schema['RunResult']>(path, writeOptions('POST', undefined, key))
    if (!hasAccess(version)) return
    unconfirmed.delete(path)
    harvestNotice.value = (row ? '恢复原批次 ' + row.batchKey : '新采集任务 #' + result.runId) +
      ' · ' + statusLabel[result.status] + '。请刷新查看最新进度。'
    await refresh()
  } catch (e) {
    if (rejectAccess(e, version)) return
    if (isWriteRejected(e)) {
      unconfirmed.delete(path)
      harvestError.value = explain(e)
      if (e instanceof ApiError && e.status === 409) await refresh()
    } else {
      harvestError.value = '结果暂未确认，请刷新进度或重试同一操作。'
    }
  } finally {
    if (hasAccess(version)) posting.value = ''
  }
}

watch(admin, granted => {
  accessVersion++
  if (granted) {
    void loadSources()
    void loadRuns()
    return
  }
  sources.value = []
  runs.value = []
  clearDetails()
  runsNext.value = undefined
  runsBusy.value = sourcesBusy.value = false
  unconfirmed.clear()
  posting.value = harvestNotice.value = ''
  selectedSourceId.value = ''
  sourcesError.value = runsError.value = runItemsError.value = harvestError.value = ''
}, { immediate: true, flush: 'sync' })
</script>

<template>
  <main class="harvest">
    <header><h1>采集历史</h1></header>
    <p v-if="!admin" class="error" role="alert">此页面仅管理员可访问。
      <button v-if="denied && session.roles.includes('admin')" @click="denied = false">重新加载</button>
    </p>

    <template v-else>
      <section class="panel controls" aria-label="采集控制">
        <label>内容源
          <select v-model="selectedSourceId" :disabled="!!posting" @change="changeSource">
            <option value="">全部来源</option>
            <option v-for="source in sources" :key="source.sourceId" :value="source.sourceId">{{ source.config.name }}</option>
          </select>
        </label>
        <div class="actions">
          <button class="primary" type="button" :disabled="!canHarvest" @click="enqueue()">手动采集</button>
          <button type="button" :disabled="runsBusy || !!posting" @click="refresh">刷新</button>
        </div>
        <p v-if="posting" role="status">正在提交任务…</p>
        <p v-else-if="active" role="status">该来源已有排队或进行中的任务，请刷新查看进度。</p>
        <p v-else-if="source && !source.config.enabled" role="status">该来源已停用。</p>
        <p v-if="sourcesError" class="error" role="alert">{{ sourcesError }}</p>
        <p v-if="harvestNotice" class="notice" role="status">{{ harvestNotice }}</p>
        <p v-if="harvestError" class="error" role="alert">{{ harvestError }}</p>
      </section>

      <p v-if="runsError" class="error" role="alert">{{ runsError }}</p>
      <p v-if="runsBusy" class="muted" role="status">正在读取任务…</p>

      <section v-else-if="runs.length" class="panel runs" aria-labelledby="runs-heading">
        <h2 id="runs-heading">采集任务</h2>
        <ul>
          <li v-for="run in runs" :key="run.run.runId">
            <button type="button" class="run" :aria-current="selectedRun?.run.runId === run.run.runId" @click="openRun(run)">
              <span class="status" :class="run.run.status">{{ statusLabel[run.run.status] }}</span>
              <strong>{{ sourceName(run.sourceId) }}</strong>
              <small>批次 {{ run.batchKey }} · 重试 {{ run.retries }} 次</small>
              <span class="counts">首次统计 · 新增 {{ run.added }} · 重复 {{ run.duplicates }} · 待审 {{ run.pending }} · 失败 {{ run.failed }}</span>
              <small v-if="run.failure" class="failure">失败原因：{{ run.failure }}</small>
            </button>
            <button v-if="run.run.status === 'failed'" type="button" :disabled="!!posting || !!runsError || sources.some(s => s.sourceId === run.sourceId && !s.config.enabled)" @click="enqueue(run)">重跑</button>
          </li>
        </ul>
        <div v-if="runsNext" class="actions">
          <button type="button" :disabled="runsBusy || !!posting" @click="loadRuns(runsNext)">下一页 →</button>
        </div>
      </section>
      <p v-else class="muted">暂无采集任务。</p>

      <section v-if="selectedRun" class="panel detail" aria-labelledby="detail-heading">
        <div class="actions">
          <h2 id="detail-heading">{{ sourceName(selectedRun.sourceId) }} · 批次 {{ selectedRun.batchKey }}</h2>
          <button class="plain" type="button" :disabled="runItemsBusy" @click="loadRunItems()">刷新条目</button>
        </div>
        <p v-if="runItemsError" class="error" role="alert">{{ runItemsError }}</p>
        <p v-if="runItemsBusy" class="muted" role="status">正在读取条目…</p>
        <ul v-else-if="runItems.length" class="items">
          <li v-for="item in runItems" :key="item.inputKey">
            <div class="item-head">
              <code>{{ item.inputKey }}</code>
              <span class="muted">首次：{{ initialOutcomeLabel[item.initialOutcome] }}</span>
            </div>
            <ReceiptSummary :receipt="item.receipt" />
          </li>
        </ul>
        <p v-else class="muted">该批次暂无条目。</p>
        <div v-if="runItemsNext" class="actions">
          <button type="button" :disabled="runItemsBusy" @click="loadRunItems(runItemsNext)">下一页 →</button>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.harvest { max-width: 900px; margin: 24px auto 64px; overflow-wrap: anywhere }
.harvest > .panel { padding: clamp(16px, 2.3vw, 26px); margin-bottom: 18px }
.actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap }
.controls { display: grid; gap: 14px }
.controls label { display: grid; gap: 6px; font-weight: 600 }
select, input { font-weight: 400; width: 100% }
.runs h2, .detail h2 { font-size: 16px }
.runs li { display: flex; align-items: center; gap: 12px; padding: 12px 0; border-top: 1px solid var(--line); list-style: none }
.runs li:first-child { border-top: 0 }
.run { display: grid; gap: 4px; text-align: left; flex: 1; border: 0; background: none; padding: 0; overflow-wrap: anywhere }
.run[aria-current=true] strong { color: var(--blue) }
.run small, .counts { color: var(--muted); font-size: 13px }
.status { justify-self: start; font-size: 12px; padding: 2px 8px; border-radius: 6px; background: var(--subtle) }
.status.failed { color: var(--danger); background: #fdecec }
.status.running, .status.queued { color: #18459e; background: #e6efff }
.status.completed { color: #1c7d3d; background: #e5f5ea }
.failure { color: var(--danger) }
.items li { padding: 12px 0; border-top: 1px solid var(--line); list-style: none }
.items li:first-child { border-top: 0 }
.item-head { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 6px }
.item-head code { color: var(--blue); font-size: 13px }
</style>
