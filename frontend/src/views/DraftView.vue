<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { apiRequest, explain, writeOptions, type Schema } from '../api/client'
import DraftEditor from '../components/DraftEditor.vue'

const boards = ref<Schema['Catalog']['boards']>([])
const catalogError = ref('')
const busy = ref(false)
const error = ref('')
const saved = ref<Schema['DraftResult']>()
const checked = ref(false)
let pending = { payload: '', key: '' }

async function loadBoards() {
  catalogError.value = ''
  try {
    boards.value = (await apiRequest<Schema['Catalog']>('/catalog')).boards
  } catch (e) {
    catalogError.value = explain(e)
  }
}

onMounted(loadBoards)

function checkSubmission() {
  error.value = ''
  checked.value = true
}

async function save(data: Schema['Draft']) {
  if (busy.value) return
  checked.value = false
  error.value = ''
  busy.value = true
  try {
    const payload = JSON.stringify(data)
    if (pending.payload !== payload) pending = {payload, key: crypto.randomUUID()}
    const current = saved.value
    const request = writeOptions(current ? 'PUT' : 'POST', data, pending.key)
    if (current) request.headers = { ...request.headers, 'X-Draft-Version': String(current.version) }
    saved.value = await apiRequest<Schema['DraftResult']>('/drafts' + (current ? '/' + current.draftId : ''), request)
    pending.payload = ''
  } catch (e) {
    error.value = explain(e)
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <main class="panel composer">
    <RouterLink to="/">← 返回讨论</RouterLink>
    <h1>投稿</h1>
    <p v-if="catalogError" role="alert" class="error">
      板块加载失败。{{ catalogError }}
      <button type="button" @click="loadBoards">重试</button>
    </p>
    <DraftEditor :boards="boards" :busy="busy" @input="checked = false" @change="checked = false"
      @save="save" @submit="checkSubmission" />
    <p v-if="error" role="alert" class="error">{{ error }}</p>
    <p v-else-if="checked" role="status">发布条件检查通过。可将当前内容保存为私有草稿。</p>
    <p v-else-if="saved" role="status" class="muted">已保存到私有草稿 #{{ saved.draftId }} · 版本 {{ saved.version }}</p>
  </main>
</template>
