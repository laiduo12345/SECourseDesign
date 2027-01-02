<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, isWriteRejected, writeOptions, type Schema } from '../api/client'
import { useSession } from '../session'

type Source = Schema['Source']
type SourceInput = Schema['SourceInput']
type Suggestion = Schema['Suggestion']

const session = useSession()
const denied = ref(false)
const admin = computed(() => !denied.value && session.roles.includes('admin'))
let accessVersion = 0
let sourcesRequest = 0
let suggestionsRequest = 0
// A timeout can arrive after commit. Match the target and payload before reusing a key.
const attempts = new Map<string, { body: string; key: string }>()
async function write<T>(path: string, method: 'POST' | 'PUT', data: SourceInput | Suggestion) {
  const body = JSON.stringify(data)
  const prior = attempts.get(path)
  const attempt = prior?.body === body ? prior : { body, key: crypto.randomUUID() }
  attempts.set(path, attempt)
  try {
    const result = await apiRequest<T>(path, writeOptions(method, data, attempt.key))
    if (attempts.get(path) === attempt) attempts.delete(path)
    return result
  } catch (e) {
    if (isWriteRejected(e) && attempts.get(path) === attempt) attempts.delete(path)
    throw e
  }
}

// 来源列表
const sources = ref<Source[]>([])
const sourcesNext = ref<string>()
const sourcesBusy = ref(false)
const sourcesError = ref('')

// 成员建议
const suggestions = ref<Schema['SuggestionsPage']['items']>([])
const suggestionsNext = ref<string>()
const suggestionsBusy = ref(false)
const suggestionsError = ref('')

// 建议提交
const suggestionUrl = ref('')
const suggestionReason = ref('')
const suggestBusy = ref(false)
const suggestError = ref('')
const suggestNotice = ref('')

// 板块目录（defaultBoardId 选项）
const boards = ref<Schema['Catalog']['boards']>([])
const boardsError = ref('')

// 新建/编辑表单
const formOpen = ref(false)
const editing = ref<Source | null>(null)
const name = ref('')
const feedUrl = ref('')
const protocol = ref<'rss' | 'atom'>('rss')
const domain = ref('')
const defaultBoardId = ref('')
const reputation = ref('80')
const intervalMinutes = ref('60')
const enabled = ref(true)
const policy = ref<'review' | 'auto'>('review')
const formBusy = ref(false)
const formError = ref('')
const invalidField = ref<'feedUrl' | 'intervalMinutes' | 'reputation' | ''>('')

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

async function loadBoards() {
  const version = accessVersion
  boardsError.value = ''
  try {
    const catalog = await apiRequest<Schema['Catalog']>('/catalog')
    if (hasAccess(version)) boards.value = catalog.boards
  } catch (e) {
    if (hasAccess(version)) boardsError.value = explain(e)
  }
}

async function loadSources(cursor = '') {
  if (!admin.value) return
  const version = accessVersion
  const request = ++sourcesRequest
  sourcesBusy.value = true
  sourcesError.value = ''
  const query = new URLSearchParams()
  if (cursor) query.set('cursor', cursor)
  try {
    const page = await apiRequest<Schema['SourcesPage']>('/sources?' + query)
    if (!hasAccess(version) || request !== sourcesRequest) return
    sources.value = cursor ? [...sources.value, ...page.items] : page.items
    sourcesNext.value = page.nextCursor
  } catch (e) {
    if (request === sourcesRequest && !rejectAccess(e, version)) sourcesError.value = explain(e)
  } finally {
    if (hasAccess(version) && request === sourcesRequest) sourcesBusy.value = false
  }
}

async function loadSuggestions(cursor = '') {
  if (!admin.value) return
  const version = accessVersion
  const request = ++suggestionsRequest
  suggestionsBusy.value = true
  suggestionsError.value = ''
  const query = new URLSearchParams()
  if (cursor) query.set('cursor', cursor)
  try {
    const page = await apiRequest<Schema['SuggestionsPage']>('/source-suggestions?' + query)
    if (!hasAccess(version) || request !== suggestionsRequest) return
    suggestions.value = cursor ? [...suggestions.value, ...page.items] : page.items
    suggestionsNext.value = page.nextCursor
  } catch (e) {
    if (request === suggestionsRequest && !rejectAccess(e, version)) suggestionsError.value = explain(e)
  } finally {
    if (hasAccess(version) && request === suggestionsRequest) suggestionsBusy.value = false
  }
}

async function submitSuggestion() {
  if (suggestBusy.value) return
  const version = accessVersion
  suggestBusy.value = true
  suggestError.value = ''
  suggestNotice.value = ''
  try {
    const data: Suggestion = { url: suggestionUrl.value, reason: suggestionReason.value }
    await write('/source-suggestions', 'POST', data)
    if (!hasAccess(version)) return
    suggestNotice.value = '建议已提交，谢谢。'
    suggestionUrl.value = ''
    suggestionReason.value = ''
    if (admin.value) void loadSuggestions()
  } catch (e) {
    if (!hasAccess(version)) return
    if (e instanceof ApiError && [401, 403].includes(e.status)) void session.restore()
    suggestError.value = isWriteRejected(e) ? explain(e) : '提交结果暂未确认，保留原内容重试不会重复提交。'
  } finally {
    if (hasAccess(version)) suggestBusy.value = false
  }
}

function openForm(source?: Source) {
  if (formOpen.value || formBusy.value || sourcesBusy.value) return
  editing.value = source ?? null
  const config = source?.config
  name.value = config?.name ?? ''
  feedUrl.value = config?.feedUrl ?? ''
  protocol.value = config?.protocol ?? 'rss'
  domain.value = config?.domain ?? ''
  defaultBoardId.value = config?.defaultBoardId ?? ''
  reputation.value = String(config?.reputation ?? 80)
  intervalMinutes.value = String(config?.intervalMinutes ?? 60)
  enabled.value = config?.enabled ?? true
  policy.value = config?.policy ?? 'review'
  formError.value = ''
  invalidField.value = ''
  formOpen.value = true
}

async function saveSource() {
  if (!admin.value || formBusy.value) return
  const reputationNum = Number(reputation.value)
  const intervalNum = Number(intervalMinutes.value)
  invalidField.value = !/^https?:\/\/\S+$/.test(feedUrl.value) ? 'feedUrl'
    : !/^\d+$/.test(intervalMinutes.value) || intervalNum < 1 || intervalNum > 2147483647 ? 'intervalMinutes'
    : !/^\d+$/.test(reputation.value) || reputationNum > 100 ? 'reputation'
    : ''
  if (invalidField.value) return

  const version = accessVersion
  formBusy.value = true
  formError.value = ''
  const body: SourceInput = {
    name: name.value,
    feedUrl: feedUrl.value,
    protocol: protocol.value,
    domain: domain.value,
    reputation: reputationNum,
    intervalMinutes: intervalNum,
    defaultBoardId: defaultBoardId.value || null,
    enabled: enabled.value,
    policy: editing.value ? policy.value : 'review',
  }

  try {
    const saved = editing.value
      ? await write<Source>('/sources/' + editing.value.sourceId, 'PUT', body)
      : await write<Source>('/sources', 'POST', body)
    if (!hasAccess(version)) return
    sources.value = sources.value.map(row => row.sourceId === saved.sourceId ? saved : row)
    formOpen.value = false
    await loadSources()
  } catch (e) {
    if (rejectAccess(e, version)) return
    formError.value = explain(e)
  } finally {
    if (hasAccess(version)) formBusy.value = false
  }
}

async function toggleSource(source: Source) {
  if (!admin.value || formOpen.value || formBusy.value || sourcesBusy.value) return
  const version = accessVersion
  formBusy.value = true
  sourcesError.value = ''
  try {
    const saved = await write<Source>('/sources/' + source.sourceId, 'PUT', {
      ...source.config, enabled: !source.config.enabled,
    })
    if (!hasAccess(version)) return
    sources.value = sources.value.map(row => row.sourceId === source.sourceId ? saved : row)
  } catch (e) {
    if (rejectAccess(e, version)) return
    sourcesError.value = explain(e)
  } finally {
    if (hasAccess(version)) formBusy.value = false
  }
}

watch(admin, granted => {
  accessVersion++
  suggestBusy.value = false
  if (granted) {
    void loadBoards()
    void loadSources()
    void loadSuggestions()
    return
  }
  sourcesBusy.value = suggestionsBusy.value = formBusy.value = false
  for (const path of attempts.keys()) if (path !== '/source-suggestions') attempts.delete(path)
  sourcesNext.value = suggestionsNext.value = undefined
  sources.value = []
  suggestions.value = []
  formOpen.value = false
  sourcesError.value = suggestionsError.value = suggestError.value = ''
}, { immediate: true, flush: 'sync' })
</script>

<template>
  <main class="sources">
    <header><h1>内容源</h1></header>

    <section class="panel suggest" aria-labelledby="suggest-heading">
      <h2 id="suggest-heading">建议内容源</h2>
      <p class="muted">填写你希望收录的订阅源与理由，管理员审核后决定是否启用。</p>
      <form @submit.prevent="submitSuggestion">
        <label>订阅地址
          <input :disabled="suggestBusy" v-model.trim="suggestionUrl" type="url" pattern="https?://\S+" required placeholder="https://example.org/feed.xml" />
        </label>
        <label>建议理由
          <textarea :disabled="suggestBusy" v-model.trim="suggestionReason" required rows="2" placeholder="这个来源为什么值得收录？"></textarea>
        </label>
        <button class="primary" type="submit" :disabled="suggestBusy">提交建议</button>
      </form>
      <p v-if="suggestNotice" class="notice" role="status">{{ suggestNotice }}</p>
      <p v-if="suggestError" class="error" role="alert">{{ suggestError }}</p>
    </section>

    <p v-if="denied && session.roles.includes('admin')" role="alert">
      无法访问来源管理。<button type="button" @click="denied = false">重新加载</button>
    </p>
    <template v-if="admin">
      <section class="panel" aria-labelledby="sources-heading">
        <div class="actions">
          <h2 id="sources-heading">订阅源</h2>
          <button class="primary" type="button" :disabled="formOpen || formBusy || sourcesBusy" @click="openForm()">新建来源</button>
        </div>
        <p v-if="sourcesError" class="error" role="alert">{{ sourcesError }}
          <button type="button" :disabled="formOpen || formBusy || sourcesBusy" @click="loadSources()">刷新来源</button>
        </p>
        <p v-if="sourcesBusy" class="muted" role="status">正在读取来源…</p>
        <ul v-else-if="sources.length" class="sources">
          <li v-for="source in sources" :key="source.sourceId">
            <div>
              <strong>{{ source.config.name }}</strong>
              <span class="muted">{{ source.config.domain }} · 每 {{ source.config.intervalMinutes }} 分钟 ·
                {{ source.config.policy === 'auto' ? '自动发布' : '人工审核' }}
                <template v-if="!source.config.enabled"> · 已停用</template>
              </span>
              <small class="url">{{ source.config.feedUrl }}</small>
            </div>
            <div class="actions">
              <button type="button" :disabled="formOpen || formBusy" @click="openForm(source)">编辑</button>
              <button type="button" :disabled="formOpen || formBusy" @click="toggleSource(source)">{{ source.config.enabled ? '停用' : '启用' }}</button>
            </div>
          </li>
        </ul>
        <p v-else class="muted">暂无订阅源。</p>
        <div v-if="sourcesNext" class="actions">
          <button type="button" :disabled="sourcesBusy || formBusy" @click="loadSources(sourcesNext)">下一页 →</button>
        </div>
      </section>

      <section v-if="formOpen" class="panel" aria-labelledby="form-heading">
        <h2 id="form-heading">{{ editing ? '编辑来源' : '新建来源' }}</h2>
        <p v-if="boardsError" class="error" role="alert">{{ boardsError }} <button @click="loadBoards">重试加载板块</button></p>
        <form @submit.prevent="saveSource" :inert="formBusy">
          <label>显示名称 <input v-model.trim="name" required /></label>
          <label>订阅地址
            <input v-model.trim="feedUrl" type="url" pattern="https?://\S+" required
              :aria-invalid="invalidField === 'feedUrl'" @input="invalidField = ''" />
            <span v-if="invalidField === 'feedUrl'" class="error">请输入有效的 http(s) 订阅地址。</span>
          </label>
          <div class="row">
            <label>订阅格式
              <select v-model="protocol">
                <option value="rss">RSS</option>
                <option value="atom">Atom</option>
              </select>
            </label>
            <label>技术领域 <input v-model.trim="domain" required placeholder="如 数据库" /></label>
          </div>
          <label>默认板块
            <select v-model="defaultBoardId">
              <option value="">未配置</option>
              <option v-for="board in boards" :key="board.id" :value="board.id">{{ board.name }}</option>
            </select>
          </label>
          <div class="row">
            <label>采集间隔（分钟）
              <input v-model.trim="intervalMinutes" inputmode="numeric"
                :aria-invalid="invalidField === 'intervalMinutes'" @input="invalidField = ''" />
              <span v-if="invalidField === 'intervalMinutes'" class="error">请输入 1 至 2147483647 之间的整数。</span>
            </label>
            <label>来源信誉（0-100）
              <input v-model.trim="reputation" inputmode="numeric"
                :aria-invalid="invalidField === 'reputation'" @input="invalidField = ''" />
              <span v-if="invalidField === 'reputation'" class="error">请输入 0 至 100 之间的整数。</span>
            </label>
          </div>
          <template v-if="editing">
            <label>发布策略
              <select v-model="policy">
                <option value="review">人工审核</option>
                <option value="auto">自动发布</option>
              </select>
            </label>
          </template>
          <label class="check"><input v-model="enabled" type="checkbox" /> 启用采集</label>
          <div class="actions">
            <button class="primary" type="submit" :disabled="formBusy">
              {{ editing ? '保存修改' : '创建来源' }}
            </button>
            <button type="button" @click="formOpen = false">取消</button>
          </div>
          <p v-if="formBusy" class="muted" role="status">正在保存…</p>
          <p v-if="formError" class="error" role="alert">{{ formError }}</p>
        </form>
      </section>

      <section class="panel" aria-labelledby="suggestions-heading">
        <div class="actions">
          <h2 id="suggestions-heading">成员建议</h2>
          <button class="plain" type="button" :disabled="suggestionsBusy" @click="loadSuggestions()">刷新</button>
        </div>
        <p v-if="suggestionsError" class="error" role="alert">{{ suggestionsError }}</p>
        <p v-if="suggestionsBusy" class="muted" role="status">正在读取建议…</p>
        <ul v-else-if="suggestions.length" class="suggestions">
          <li v-for="item in suggestions" :key="item.id">
            <a :href="item.suggestion.url" target="_blank" rel="noopener noreferrer nofollow">{{ item.suggestion.url }}</a>
            <p>{{ item.suggestion.reason }}</p>
            <small class="muted">成员 #{{ item.memberId }}</small>
          </li>
        </ul>
        <p v-else class="muted">暂无成员建议。</p>
        <div v-if="suggestionsNext" class="actions">
          <button type="button" :disabled="suggestionsBusy" @click="loadSuggestions(suggestionsNext)">下一页 →</button>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.sources { max-width: 880px; margin: 24px auto 64px; overflow-wrap: anywhere }
.sources > .panel { padding: clamp(16px, 2.3vw, 28px); margin-bottom: 18px }
.actions { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap }
.sources h2 { font-size: 16px }
.sources form { display: grid; gap: 14px; margin-top: 14px }
label { display: grid; gap: 6px; font-weight: 600 }
.row { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px }
input, select, textarea { font-weight: 400; width: 100% }
.check { display: flex; align-items: center; gap: 8px; font-weight: 400 }
.check input { width: auto }
.url { color: var(--muted); font-size: 13px; display: block; word-break: break-all }
.sources li, .suggestions li { padding: 13px 0; border-top: 1px solid var(--line); list-style: none }
.sources li:first-child, .suggestions li:first-child { border-top: 0 }
.sources li { display: flex; justify-content: space-between; gap: 12px }
.sources li .muted { font-size: 13px }
.suggestions p { margin-top: 5px }
.suggestions small { display: block; margin-top: 4px }
@media (max-width: 640px) { .row { grid-template-columns: 1fr } }
</style>
