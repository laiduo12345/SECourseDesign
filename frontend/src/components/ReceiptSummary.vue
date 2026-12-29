<script setup lang="ts">
import type { Schema } from '../api/client'

defineProps<{ receipt: Schema['Receipt'] }>()
const outcomes: Record<Schema['Receipt']['outcome'], string> = {
  published: '已发布',
  linked: '已关联已有原文',
  pending: '待审核',
  returned: '已退回',
  failed: '处理失败',
}
</script>

<template>
  <div class="receipt-summary">
    <p><strong>{{ outcomes[receipt.outcome] }}</strong> · 回执 #{{ receipt.receiptId }}</p>
    <p v-if="receipt.reason">{{ receipt.reason }}</p>
    <p v-if="receipt.candidateId">候选 #{{ receipt.candidateId }}</p>
    <p v-if="receipt.mergedInto">已合并至候选 #{{ receipt.mergedInto }}</p>
    <RouterLink v-if="receipt.postId" :to="{ name: 'post', params: { postId: receipt.postId } }">查看原文帖</RouterLink>
  </div>
</template>
