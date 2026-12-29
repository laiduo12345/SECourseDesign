<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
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
const recommendation = ref<{ data: Schema['Recommendation']; version: number; key: string }>()
const conflict = ref(false)
let savedPayload: string | undefined
type SaveAttempt = { data: Schema['Draft']; key: string }
let pendingSave: SaveAttempt | undefined
let active = true

const editor = ref<InstanceType<typeof DraftEditor>>()
const dialog = ref<HTMLDialogElement>()
let resolveLeave: ((leave: boolean) => void) | undefined
let submitted = false

function finish(leave: boolean) {
  dialog.value?.close()
  resolveLeave?.(leave)
  resolveLeave = undefined
}
async function saveAndLeave() {
  dialog.value?.close()
  const data = await editor.value?.prepareSave()
  if (data) await save(data)
  finish(Boolean(data && !error.value && !editor.value?.dirty))
}
const needsConfirmation = computed(() => Boolean(editor.value?.dirty || publication.value || recommendation.value))
const removeGuard = router.beforeEach((to, from) => {
  if (submitted || to.path === from.path) return true
  if (busy.value || resolveLeave) return false
  if (!needsConfirmation.value) return true
  return new Promise<boolean>(resolve => {
    resolveLeave = resolve
    dialog.value?.showModal()
  })
})
function beforeUnload(e: BeforeUnloadEvent) {
  if (!submitted) {
    e.preventDefault()
    e.returnValue = true
  }
}
watch(needsConfirmation, dirty => {
  if (dirty) window.addEventListener('beforeunload', beforeUnload)
  else window.removeEventListener('beforeunload', beforeUnload)
})
onUnmounted(() => {
  active = false
  removeGuard()
  finish(false)
  window.removeEventListener('beforeunload', beforeUnload)
})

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
  error.value = recommendation.value ? '暂时未确认推荐结果。请重试同一次推荐。'
    : publication.value ? '暂时未确认发布结果。请重试同一次发布。' : explain(e)
}

async function save(data: Schema['Draft']) {
  if (busy.value || publication.value || recommendation.value || loaded.value?.state === 'pending') return
  notice.value = ''
  error.value = ''
  busy.value = true
  try {
    const result = await persist(data)
    editor.value?.markSaved()
    notice.value = '已保存到私有草稿 #' + result.draftId + ' · 版本 ' + result.version +
      (editor.value?.dirty ? '。公开摘要或其他稿件类型的内容未随草稿保存，请先处理后再离开。' : '')
  } catch (e) {
    showError(e)
  } finally {
    busy.value = false
  }
}

async function publish(data?: Schema['Draft'], summary?: string) {
  if (busy.value || loaded.value?.state === 'pending') return
  error.value = ''
  notice.value = ''
  busy.value = true
  try {
    if (data && !publication.value && !recommendation.value) {
      const result = !pendingSave && saved.value && savedPayload === JSON.stringify(data)
        ? saved.value : await persist(data)
      if (!active) return
      const { title, originalUrl, source, boardId, reason } = data
      const key = crypto.randomUUID()
      if (data.kind === 'external') {
        if (!title || !originalUrl || !source || !boardId || !reason) return
        recommendation.value = {
          data: { title, originalUrl, source, boardId, reason, summary, draftId: result.draftId },
          version: result.version, key,
        }
      } else {
        publication.value = { draftId: result.draftId, version: result.version, key }
      }
    }
    if (recommendation.value) {
      const { data: payload, key, version } = recommendation.value
      const request = writeOptions('POST', payload, key)
      request.headers = { ...request.headers, 'X-Draft-Version': String(version) }
      const receipt = await apiRequest<Schema['Receipt']>('/recommendations', request)
      submitted = true
      if (active) await router.replace({
        name: 'receipt', params: { receiptId: receipt.receiptId },
        query: { draftId: payload.draftId },
      })
      return
    }
    const attempt = publication.value
    if (!attempt) return
    const request = writeOptions('POST', undefined, attempt.key)
    request.headers = { ...request.headers, 'X-Draft-Version': String(attempt.version) }
    const result = await apiRequest<Schema['PublishResult']>('/drafts/' + attempt.draftId + '/publication', request)
    submitted = true
    if (active) await router.replace({ name: 'post', params: { postId: result.postId } })
  } catch (e) {
    if (isWriteRejected(e)) {
      publication.value = undefined
      recommendation.value = undefined
    }
    showError(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="composer draft-page">
    <RouterLink to="/drafts">← 草稿箱</RouterLink>
    <RouterLink class="receipts" :to="draftId && loaded?.content.kind === 'external'
      ? '/receipts/drafts/' + draftId : '/receipts'">
      {{ draftId && loaded?.content.kind === 'external' ? '查看此稿推荐回执' : '我的推荐回执' }}
    </RouterLink>
    <h1>{{ draftId ? '编辑草稿' : '投稿' }} <span v-if="editor?.dirty" class="unsaved">有未保存的内容</span></h1>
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
      <DraftEditor ref="editor" :boards="boards" :initial="loaded?.content" :busy="busy || !!publication || !!recommendation"
        :read-only="loaded?.state === 'pending'" publish-enabled
        @input="notice = ''" @change="notice = ''" @save="save" @submit="publish">
        <template #feedback>
          <p v-if="error" role="alert" class="error">
            {{ error }}
            <RouterLink v-if="conflict && saved" :to="'/drafts/' + saved.draftId" target="_blank" rel="noopener">
              在新窗口查看最新草稿
            </RouterLink>
          </p>
          <button v-if="error && publication" type="button" :disabled="busy" @click="publish()">重试发布</button>
          <button v-if="error && recommendation" type="button" :disabled="busy" @click="publish()">重试推荐</button>
          <p v-if="notice" role="status" class="saved">{{ notice }}</p>
        </template>
      </DraftEditor>
    </template>
    <dialog ref="dialog" aria-labelledby="leave-title" aria-describedby="leave-message" @cancel.prevent="finish(false)">
      <h2 id="leave-title">离开编辑页？</h2>
      <p id="leave-message">
        <template v-if="publication || recommendation">上次提交的结果还未确认，建议留在此页重试。</template>
        <template v-else-if="editor?.unsavedExtras">{{ editor.unsavedExtras }}不会随当前草稿保存。保存后会留在本页，方便你处理这些内容。</template>
        <template v-else>还有内容未保存。保存到草稿箱后，可以随时继续编辑。</template>
      </p>
      <div>
        <button type="button" class="plain discard" @click="finish(true)">放弃并离开</button>
        <button type="button" autofocus @click="finish(false)">继续编辑</button>
        <button v-if="!publication && !recommendation" type="button" class="primary" @click="saveAndLeave">
          {{ editor?.unsavedExtras ? '保存当前草稿' : '保存并离开' }}
        </button>
      </div>
    </dialog>
  </main>
</template>

<style scoped>
.receipts { margin-left: 18px }
.draft-page { max-width: none; padding: 0; font-size: 14px }
.draft-page > p { margin: 12px 0 }
.saved { color: #087047; margin-bottom: 6px }
.unsaved { color: #98520e; background: #fff1d5; border-radius: 6px; padding: 4px 8px; font-size: 13px; font-weight: 500; vertical-align: middle }
dialog { width: min(460px,94vw); padding: 24px }
dialog p { color: var(--text); margin: 12px 0 24px }
dialog div { display: flex; align-items: center; flex-wrap: wrap; gap: 10px; justify-content: end }
.discard { margin-right: auto; color: var(--danger) }
@media (max-width:440px) { dialog { padding: 18px } dialog div { gap: 7px } dialog button { padding-inline: 8px } }
</style>
