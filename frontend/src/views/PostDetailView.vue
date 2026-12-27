<template>
  <main>
    <!-- TODO(I1-10): 展示帖子详情：站内正文 / 外链来源与推荐理由 / 问答答案区，安全 Markdown 渲染 -->
    <h1>{{ title }}</h1>
    <p v-if="error" class="error">{{ error }}</p>
    <RouterLink to="/">返回列表</RouterLink>
  </main>
</template>

<script setup lang="ts">
// 依赖 I1-02（api/client）与 I1-07（GET /posts/{postId} 接口）。
import { onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { apiRequest } from '../api/client'

const route = useRoute()
const title = ref('')
const error = ref('')

onMounted(async () => {
  try {
    // TODO(I1-10): 不可见时（404）清除旧正文并显示不可用状态；组件位置约定：编辑、评论、答案区。
    const detail = await apiRequest<{ summary: { title: string } }>(`/posts/${route.params.postId}`)
    title.value = detail.summary.title
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  }
})
</script>
