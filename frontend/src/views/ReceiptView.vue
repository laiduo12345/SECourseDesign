<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { apiRequest, explain, type Schema } from '../api/client'
import ReceiptSummary from '../components/ReceiptSummary.vue'

const props = defineProps<{ receiptId: string }>()
const route = useRoute()
const heading = ref<HTMLElement>()
const receipt = ref<Schema['Receipt']>()
const loading = ref(false)
const error = ref('')
const draftId = computed(() => {
  const id = route.query.draftId
  return typeof id === 'string' && /^[1-9][0-9]*$/.test(id) ? id : undefined
})

async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  try {
    receipt.value = await apiRequest<Schema['Receipt']>('/receipts/' + props.receiptId)
  } catch (e) {
    receipt.value = undefined
    error.value = explain(e)
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  heading.value?.focus()
  void load()
})
</script>

<template>
  <main class="panel composer">
    <RouterLink to="/submit">← 返回投稿</RouterLink>
    <RouterLink to="/receipts" class="all-receipts">我的推荐回执</RouterLink>
    <h1 ref="heading" tabindex="-1">外链推荐回执</h1>
    <p v-if="loading" role="status">正在查询回执…</p>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <div v-if="receipt && !loading" role="status">
      <ReceiptSummary :receipt="receipt" />
      <RouterLink v-if="draftId && ['pending', 'returned', 'failed'].includes(receipt.outcome)"
        :to="'/drafts/' + draftId">查看已保存的草稿</RouterLink>
    </div>
    <button type="button" :disabled="loading" @click="load">刷新状态</button>
  </main>
</template>

<style scoped>
.all-receipts { margin-left: 18px }
</style>
