<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ApiError, apiRequest, explain, isWriteRejected, writeOptions, type Schema } from '../api/client'
import DraftEditor from '../components/DraftEditor.vue'

const props = defineProps<{ draftId?: string }>()
const router = useRouter()
const boards = ref<Schema['Catalog']['boards']>([])
const catalogError = ref('')
const loadError = ref('')
const loading = ref(!!props.draftId)
const busy = ref(false)
const error = ref('')
const loaded = ref<Schema['DraftView']>()
const saved = ref<Schema['DraftResult']>()
const notice = ref('')
const publication = ref<{ draftId: string; version: number; key: string }>()
const conflict = ref(false)
let savedPayload: string | undefined
type SaveAttempt = { data: Schema['Draft']; key: string }
let pendingSave: SaveAttempt | undefined
let active = true

onUnmounted(() => { active = false })

async function loadBoards() {
  catalogError.value = ''
  try {
    boards.value = (await apiRequest<Schema['Catalog']>('/catalog')).boards
  } catch (e) {
    catalogError.value = explain(e)
  }
}

async function loadDraft() {
  if (!props.draftId) return
  loading.value = true
  loadError.value = ''
  try {
    loaded.value = await apiRequest<Schema['DraftView']>('/drafts/' + props.draftId)
    saved.value = loaded.value
  } catch (e) {
    loadError.value = explain(e)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void loadBoards()
  void loadDraft()
})

async function writeDraft(attempt: SaveAttempt) {
  const current = saved.value
  const request = writeOptions(current ? 'PUT' : 'POST', attempt.data, attempt.key)
  if (current) request.headers = { ...request.headers, 'X-Draft-Version': String(current.version) }
  try {
    const path = current ? '/drafts/' + current.draftId : '/drafts'
    const result = await apiRequest<Schema['DraftResult']>(path, request)
    saved.value = result
    savedPayload = JSON.stringify(attempt.data)
    pendingSave = undefined
    return result
  } catch (e) {
    if (isWriteRejected(e)) pendingSave = undefined
    throw e
  }
}

async function persist(data: Schema['Draft']) {
  // Resolve an unconfirmed create or replace before using its id/version for new edits.
  if (pendingSave) {
    const same = JSON.stringify(pendingSave.data) === JSON.stringify(data)
    const result = await writeDraft(pendingSave)
    if (same || !active) return result
  }
  pendingSave = { data, key: crypto.randomUUID() }
  return writeDraft(pendingSave)
}

function showError(e: unknown) {
  conflict.value = e instanceof ApiError && e.body?.code === 'DRAFT_VERSION_CONFLICT'
  error.value = publication.value ? '暂时未确认发布结果。请重试同一次发布。' : explain(e)
}

async function save(data: Schema['Draft']) {
  if (busy.value || publication.value || loaded.value?.state === 'pending') return
  notice.value = ''
  error.value = ''
  busy.value = true
  try {
    const result = await persist(data)
    notice.value = '已保存到私有草稿 #' + result.draftId + ' · 版本 ' + result.version
  } catch (e) {
    showError(e)
  } finally {
    busy.value = false
  }
}

async function publish(data?: Schema['Draft']) {
  if (busy.value || loaded.value?.state === 'pending') return
  error.value = ''
  notice.value = ''
  if (data?.kind === 'external') {
    notice.value = '外链字段检查通过。可保存私有草稿，等待从外链推荐入口提交。'
    return
  }
  busy.value = true
  try {
    if (data && !publication.value) {
      // Only publication may reuse a confirmed save, and the server checks that version.
      const result = !pendingSave && saved.value && savedPayload === JSON.stringify(data)
        ? saved.value : await persist(data)
      if (!active) return
      publication.value = { draftId: result.draftId, version: result.version, key: crypto.randomUUID() }
    }
    const attempt = publication.value
    if (!attempt) return
    const request = writeOptions('POST', undefined, attempt.key)
    request.headers = { ...request.headers, 'X-Draft-Version': String(attempt.version) }
    const result = await apiRequest<Schema['PublishResult']>('/drafts/' + attempt.draftId + '/publication', request)
    if (active) await router.replace({ name: 'post', params: { postId: result.postId } })
  } catch (e) {
    if (isWriteRejected(e)) publication.value = undefined
    showError(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="panel composer">
    <RouterLink to="/drafts">← 草稿箱</RouterLink>
    <h1>{{ draftId ? '编辑草稿' : '投稿' }}</h1>
    <p v-if="catalogError" role="alert" class="error">
      板块加载失败。{{ catalogError }}
      <button type="button" @click="loadBoards">重试</button>
    </p>
    <p v-if="loading" role="status">正在读取草稿…</p>
    <p v-else-if="loadError" role="alert" class="error">
      {{ loadError }} <button type="button" @click="loadDraft">重试</button>
    </p>
    <template v-else>
      <p v-if="loaded?.state === 'pending'" role="status">稿件待审核，当前仅可查看。</p>
      <DraftEditor :boards="boards" :initial="loaded?.content" :busy="busy || !!publication"
        :read-only="loaded?.state === 'pending'" publish-enabled
        @input="notice = ''" @change="notice = ''" @save="save" @submit="publish" />
      <p v-if="error" role="alert" class="error">
        {{ error }}
        <RouterLink v-if="conflict && saved" :to="'/drafts/' + saved.draftId" target="_blank" rel="noopener">
          在新窗口查看最新草稿
        </RouterLink>
      </p>
      <button v-if="error && publication" type="button" :disabled="busy" @click="publish()">重试发布</button>
      <p v-if="notice" role="status" class="muted">{{ notice }}</p>
    </template>
  </main>
</template>
