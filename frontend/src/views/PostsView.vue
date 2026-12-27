<template>
  <main>
    <h1>技术讨论</h1>
    <!-- TODO(I1-10): 最新 / 板块 / 问答三个入口，共用筛选与分页组件 -->
    <form @submit.prevent="load()">
      <input v-model="q" placeholder="搜索关键词" />
      <select v-model="entry">
        <option value="latest">最新</option>
        <option value="board">板块</option>
        <option value="questions">问答</option>
      </select>
      <button type="submit" :disabled="busy">搜索</button>
    </form>

    <ul>
      <li v-for="item in items" :key="item.id">
        <RouterLink :to="`/posts/${item.id}`">{{ item.title }}</RouterLink>
      </li>
    </ul>
    <p v-if="!items.length">暂无内容</p>
    <p v-if="error" class="error">{{ error }}</p>
    <button v-if="nextCursor" @click="load(nextCursor)">下一页</button>
  </main>
</template>

<script setup lang="ts">
// 依赖 I1-02（api/client）与 I1-07（GET /posts 接口）。
import { ref } from 'vue'
import { apiRequest } from '../api/client'

interface PostSummary {
  id: string
  boardId: string
  title: string
  kind: string
  publishedAt: string
  tags: string[]
  authorId?: string
}

const entry = ref('latest')
const q = ref('')
const items = ref<PostSummary[]>([])
const nextCursor = ref<string>()
const busy = ref(false)
const error = ref('')

async function load(cursor?: string) {
  busy.value = true
  error.value = ''
  try {
    const params = new URLSearchParams({ entry: entry.value })
    if (q.value) params.set('q', q.value)
    if (cursor) params.set('cursor', cursor)
    // TODO(I1-10): 支持 boardId/kind/tag/sort/quality 等筛选；条件变化后清空旧游标。
    const page = await apiRequest<{ items: PostSummary[]; nextCursor?: string }>(`/posts?${params}`)
    items.value = cursor ? [...items.value, ...page.items] : page.items
    nextCursor.value = page.nextCursor
  } catch (e) {
    error.value = e instanceof Error ? e.message : '加载失败'
  } finally {
    busy.value = false
  }
}

load()
</script>
