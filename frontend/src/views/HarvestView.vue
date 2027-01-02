<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, writeOptions, type Schema } from '../api/client'
import ReceiptSummary from '../components/ReceiptSummary.vue'
import { useSession } from '../session'

type Run = Schema['RunsPage']['items'][number]
type Source = Schema['Source']

const session = useSession()
const admin = computed(() => session.roles.includes('admin'))
let accessVersion = 0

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
const harvestBusy = ref(false)
const harvestError = ref('')
const harvestNotice = ref('')

function hasAccess(version: number) {
  return version === accessVersion
}

onBeforeUnmount(() => { accessVersion++ })

function rejectAccess(e: unknown, version: number) {
  if (!hasAccess(version)) return true
  if (!(e instanceof ApiError) || (e.status !== 401 && e.status !== 403)) return false
  void session.restore()
  return true
}

function sourceName(id: string) {
  return sources.value.find(s => s.sourceId === id)?.config.name || '内容源 #' + id
}

async function loadSources() {
  if (!admin.value) return
  const version = accessVersion
  sourcesError.value = ''
  try {
    const page = await apiRequest<Schema['SourcesPage']>('/sources')
    if (hasAccess(version)) sources.value = page.items
  } catch (e) {
    if (hasAccess(version)) sourcesError.value = explain(e)
  }
}

async function loadRuns(cursor = '') {
  if (!admin.value) return
  const version = accessVersion
  runsBusy.value = true
  runsError.value = ''
  const query = new URLSearchParams()
  if (selectedSourceId.value) query.set('sourceId', selectedSourceId.value)
  if (cursor) query.set('cursor', cursor)
  try {
    const page = await apiRequest<Schema['RunsPage']>('/harvest-runs?' + query)
    if (!hasAccess(version)) return
    runs.value = cursor ? [...runs.value, ...page.items] : page.items
    runsNext.value = page.nextCursor
  } catch (e) {
    if (!rejectAccess(e, version)) runsError.value = explain(e)
  } finally {
    if (hasAccess(version)) runsBusy.value = false
  }
}

async function openRun(run: Run) {
  selectedRun.value = run
  runItems.value = []
  runItemsNext.value = undefined
  await loadRunItems(run.run.runId)
}

async function loadRunItems(runId = selectedRun.value?.run.runId, cursor = '') {
  if (!admin.value || !runId) return
  const version = accessVersion
  runItemsBusy.value = true
  runItemsError.value = ''
  const query = new URLSearchParams()
  if (cursor) query.set('cursor', cursor)
  try {
    const page = await apiRequest<Schema['RunItemsPage']>('/harvest-runs/' + runId + '/items?' + query)
    if (!hasAccess(version)) return
    runItems.value = cursor ? [...runItems.value, ...page.items] : page.items
    runItemsNext.value = page.nextCursor
  } catch (e) {
    if (!rejectAccess(e, version)) runItemsError.value = explain(e)
  } finally {
    if (hasAccess(version)) runItemsBusy.value = false
  }
}

async function harvest() {
  if (!admin.value || !selectedSourceId.value || harvestBusy.value) return
  const version = accessVersion
  harvestBusy.value = true
  harvestError.value = ''
  harvestNotice.value = ''
  try {
    await apiRequest('/sources/' + selectedSourceId.value + '/runs', writeOptions('POST', undefined, crypto.randomUUID()))
    if (!hasAccess(version)) return
    harvestNotice.value = '已排队采集，请刷新查看进度。'
    await loadRuns()
  } catch (e) {
    if (rejectAccess(e, version)) return
    harvestError.value = explain(e)
  } finally {
    if (hasAccess(version)) harvestBusy.value = false
  }
}

async function retryRun(run: Run) {
  if (!admin.value || run.run.status === 'running' || run.run.status === 'queued') return
  const version = accessVersion
  runsError.value = ''
  try {
    await apiRequest('/harvest-runs/' + run.run.runId + '/retry', writeOptions('POST', undefined, crypto.randomUUID()))
    if (!hasAccess(version)) return
    await loadRuns()
  } catch (e) {
    if (rejectAccess(e, version)) return
    runsError.value = explain(e)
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
  runItems.value = []
  selectedRun.value = undefined
  selectedSourceId.value = ''
  sourcesError.value = runsError.value = runItemsError.value = harvestError.value = ''
}, { immediate: true, flush: 'sync' })
</script>

<template>
  <main class="harvest">
    <header><h1>采集历史</h1></header>
    <p v-if="!admin" class="error" role="alert">此页面仅管理员可访问。</p>

    <template v-else>
      <section class="panel controls" aria-label="采集控制">
        <label>内容源
          <select v-model="selectedSourceId" @change="loadRuns()">
            <option value="">全部来源</option>
            <option v-for="source in sources" :key="source.sourceId" :value="source.sourceId">{{ source.config.name }}</option>
          </select>
        </label>
        <div class="actions">
          <button class="primary" type="button" :disabled="!selectedSourceId || harvestBusy" @click="harvest">手动采集</button>
          <button type="button" :disabled="runsBusy" @click="loadRuns()">刷新</button>
        </div>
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
              <span class="counts">新增 {{ run.added }} · 重复 {{ run.duplicates }} · 待审 {{ run.pending }} · 失败 {{ run.failed }}</span>
              <small v-if="run.failure" class="failure">失败原因：{{ run.failure }}</small>
            </button>
            <button v-if="run.run.status === 'failed'" type="button" @click="retryRun(run)">重跑</button>
          </li>
        </ul>
        <div v-if="runsNext" class="actions">
          <button type="button" :disabled="runsBusy" @click="loadRuns(runsNext)">下一页 →</button>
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
          <button type="button" :disabled="runItemsBusy" @click="loadRunItems(undefined, runItemsNext)">下一页 →</button>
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
