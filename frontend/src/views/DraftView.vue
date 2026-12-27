<script setup lang="ts">
import { ref } from 'vue'
import { apiRequest, explain, writeOptions, type Schema } from '../api/client'
import PostFields from '../components/PostFields.vue'
const title = ref('')
const body = ref('')
const busy = ref(false)
const error = ref('')
const saved = ref<Schema['DraftResult']>()
let pending = { payload: '', key: '' }
async function save() {
  if (busy.value) return
  error.value = ''
  busy.value = true
  try {
    const data: Schema['Draft'] = { kind: 'article', title: title.value.trim(), bodyMarkdown: body.value || undefined }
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
    <h1>撰写文章</h1>
    <form @submit.prevent="save">
      <PostFields v-model:title="title" v-model:body="body" :busy="busy" />
      <p class="error" role="alert" v-if="error">{{ error }}</p>
      <p role="status" class="muted" v-else-if="saved">已保存到私有草稿 #{{ saved.draftId }} · 版本 {{ saved.version }}</p>
      <button class="primary" :disabled="busy || !title.trim()">保存草稿</button>
    </form>
  </main>
</template>
