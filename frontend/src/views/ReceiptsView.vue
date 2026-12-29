<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { apiRequest, explain, type Schema } from '../api/client'
import ReceiptSummary from '../components/ReceiptSummary.vue'

const props = defineProps<{ draftId?: string }>()
const items = ref<Schema['ReceiptEntry'][]>([])
const cursor = ref<string>()
const loading = ref(false)
const error = ref('')

async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  const query = new URLSearchParams()
  if (props.draftId) query.set('draftId', props.draftId)
  if (cursor.value) query.set('cursor', cursor.value)
  try {
    const page = await apiRequest<Schema['ReceiptsPage']>('/receipts' + (query.size ? '?' + query : ''))
    items.value.push(...page.items)
    cursor.value = page.nextCursor
  } catch (e) {
    error.value = explain(e)
  } finally {
    loading.value = false
  }
}
onMounted(load)
</script>

<template>
  <main class="panel composer">
    <RouterLink to="/drafts">← 草稿箱</RouterLink>
    <h1>{{ draftId ? '草稿 #' + draftId + ' 的推荐回执' : '我的推荐回执' }}</h1>
    <RouterLink v-if="draftId" to="/receipts">查看全部推荐回执</RouterLink>
    <ul v-if="items.length">
      <li v-for="item in items" :key="item.receiptId">
        <RouterLink :to="{ name: 'receipt', params: { receiptId: item.receiptId },
          query: item.draftId ? { draftId: item.draftId } : {} }">{{ item.title }}</RouterLink>
        <ReceiptSummary :receipt="item" />
      </li>
    </ul>
    <p v-if="loading" role="status">正在查询回执…</p>
    <p v-else-if="error" class="error" role="alert">{{ error }} <button @click="load">重试</button></p>
    <button v-else-if="cursor" @click="load">加载更多</button>
    <p v-else-if="!items.length">还没有推荐回执。</p>
  </main>
</template>

<style scoped>
ul { list-style: none; padding: 0 }
li { padding: 14px 0; border-top: 1px solid var(--line); overflow-wrap: anywhere }
li > a { font-weight: 600 }
</style>
