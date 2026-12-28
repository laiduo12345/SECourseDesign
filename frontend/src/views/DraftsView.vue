<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { apiRequest, explain, isWriteRejected, writeOptions, type Schema } from '../api/client'
import { dateText, kindName } from '../posts'

type Draft = Schema['DraftView']
const items = ref<Draft[]>([])
const cursor = ref('')
const loading = ref(false)
const deleting = ref('')
const loaded = ref(false)
const error = ref('')
const notice = ref('')
let failedAppend = false
const removalKeys = new Map<string, { version: number; key: string }>()

async function load(append = false) {
  if (loading.value || deleting.value) return
  loading.value = true
  error.value = ''
  failedAppend = append
  try {
    const query = append ? '?' + new URLSearchParams({ cursor: cursor.value }) : ''
    const page = await apiRequest<Schema['DraftsPage']>('/drafts' + query)
    items.value = append
      ? [...items.value, ...page.items.filter(item => !items.value.some(old => old.draftId === item.draftId))]
      : page.items
    cursor.value = page.nextCursor ?? ''
    loaded.value = true
  } catch (e) {
    error.value = explain(e)
  } finally {
    loading.value = false
  }
}

async function remove(draft: Draft) {
  if (loading.value || deleting.value || draft.state !== 'draft') return
  const prior = removalKeys.get(draft.draftId)
  const retry = prior?.version === draft.version
  if (!retry && !window.confirm('删除这份草稿？删除后无法继续编辑。')) return
  const key = retry ? prior.key : crypto.randomUUID()
  removalKeys.set(draft.draftId, { version: draft.version, key })
  deleting.value = draft.draftId
  error.value = ''
  notice.value = ''
  try {
    const request = writeOptions('DELETE', undefined, key)
    request.headers = { ...request.headers, 'X-Draft-Version': String(draft.version) }
    await apiRequest<void>('/drafts/' + draft.draftId, request)
    items.value = items.value.filter(item => item.draftId !== draft.draftId)
    removalKeys.delete(draft.draftId)
    notice.value = '草稿已删除。'
  } catch (e) {
    if (isWriteRejected(e)) removalKeys.delete(draft.draftId)
    error.value = explain(e)
    failedAppend = false
  } finally {
    deleting.value = ''
  }
}

onMounted(() => void load())
</script>

<template>
  <main class="panel composer">
    <div class="draft-links">
      <RouterLink to="/submit">新建稿件</RouterLink>
      <RouterLink to="/receipts">我的推荐回执</RouterLink>
    </div>
    <h1>我的草稿箱</h1>
    <p v-if="loading" role="status">正在加载草稿…</p>
    <p v-if="error" role="alert" class="error">
      {{ error }} <button type="button" :disabled="loading || !!deleting" @click="load(failedAppend)">重新加载</button>
    </p>
    <p v-if="notice" role="status">{{ notice }}</p>
    <p v-if="loaded && !items.length && !cursor">还没有草稿。</p>
    <ul v-if="items.length" class="draft-list">
      <li v-for="draft in items" :key="draft.draftId">
        <div>
          <RouterLink :to="{ name: 'draft', params: { draftId: draft.draftId } }">
            {{ draft.content.title || '未命名草稿' }}
          </RouterLink>
          <p class="muted">
            {{ kindName[draft.content.kind] }} · {{ draft.state === 'pending' ? '待审核' : '私有草稿' }}
            · {{ dateText(draft.updatedAt) }}
          </p>
          <RouterLink v-if="draft.content.kind === 'external'" :to="'/receipts/drafts/' + draft.draftId">
            查看此稿推荐回执
          </RouterLink>
        </div>
        <button v-if="draft.state === 'draft'" type="button" :disabled="loading || !!deleting"
          @click="remove(draft)">
          {{ deleting === draft.draftId ? '正在删除…' : '删除草稿' }}
        </button>
      </li>
    </ul>
    <button v-if="cursor" type="button" :disabled="loading || !!deleting" @click="load(true)">加载更多</button>
  </main>
</template>

<style scoped>
.draft-links { display: flex; gap: 18px; flex-wrap: wrap }
.draft-list { list-style: none; padding: 0 }
.draft-list li { display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap;
  gap: 12px; padding: 14px 0; border-top: 1px solid var(--line); overflow-wrap: anywhere }
.draft-list li > div { min-width: 0 }
.draft-list p { margin: 4px 0 0 }
</style>
