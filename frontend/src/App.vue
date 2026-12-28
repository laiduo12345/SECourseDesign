<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { explain } from './api/client'
import { useSession } from './session'

const session = useSession()
const router = useRouter()
const route = useRoute()
const leaving = ref(false)
const refresh = () => { if (!document.hidden && !leaving.value) void session.restore() }

onMounted(() => {
  void session.restore()
  document.addEventListener('visibilitychange', refresh)
})
onUnmounted(() => document.removeEventListener('visibilitychange', refresh))
watch(() => [session.ready, session.memberId, route.name], () => {
  if (!session.ready) return
  if (!session.memberId && route.meta.memberOnly && !leaving.value) {
    const query = route.path.startsWith('/receipts') ? { resume: route.fullPath } : {}
    void router.replace({ name: 'login', query })
  }
  if (session.memberId && ['login', 'register'].includes(String(route.name))) {
    const resume = route.query.resume
    const receipt = typeof resume === 'string' && resume.startsWith('/receipts') &&
      ['receipts', 'draft-receipts', 'receipt'].includes(String(router.resolve(resume).name))
    void router.replace(receipt ? resume : '/')
  }
})

async function logout() {
  leaving.value = true
  try {
    await session.logout()
    await router.replace('/')
  } catch (e) {
    session.notice = explain(e)
  } finally {
    leaving.value = false
  }
}
</script>

<template>
  <header class="site-header">
    <div class="wrap bar">
      <RouterLink class="brand" to="/" aria-label="DevForum 首页">
        <svg viewBox="0 0 36 36" width="32" height="32" aria-hidden="true">
          <path fill="currentColor" d="M2 9Q2 3 8 3H28Q34 3 34 9V23Q34 29 28 29H15L7 35V29Q2 28 2 23Z"/>
          <path d="m9 11 5 5-5 5m9 0h8" fill="none" stroke="white" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>DevForum
      </RouterLink>
      <nav v-if="session.ready" aria-label="账号">
        <template v-if="session.memberId">
          <RouterLink class="identity" :to="{ name: 'member', params: { memberId: session.memberId } }">我的主页</RouterLink>
          <RouterLink to="/inbox">消息与举报</RouterLink>
          <RouterLink to="/drafts">草稿箱</RouterLink>
          <RouterLink v-if="session.roles.includes('admin')" to="/admin/intake">外链管理</RouterLink>
          <RouterLink to="/submit" class="primary">投稿</RouterLink>
          <button class="plain" :disabled="leaving" @click="logout">退出</button>
        </template>
        <template v-else>
          <RouterLink to="/login">登录</RouterLink>
          <RouterLink to="/register" class="primary">注册</RouterLink>
        </template>
      </nav>
    </div>
  </header>
  <div class="wrap">
    <div class="notice" role="status" v-if="session.notice">
      {{ session.notice }}<button class="plain" aria-label="关闭提示" @click="session.notice = ''">×</button>
    </div>
    <p v-if="session.failure" class="error" role="alert">
      {{ session.failure }} <button @click="session.restore">重试</button>
    </p>
    <p v-else-if="!session.ready" role="status">正在读取会话…</p>
    <RouterView v-else-if="!route.meta.memberOnly || session.memberId"
      :key="[route.name, route.params.draftId, route.params.receiptId, session.memberId].join(':')" />
  </div>
</template>
