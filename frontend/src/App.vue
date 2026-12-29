<script setup lang="ts">
import { computed, onMounted, onUnmounted, provide, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiRequest, explain, type Schema } from './api/client'
import { useSession } from './session'
import AccountMenu from './components/AccountMenu.vue'
import SearchBox from './components/SearchBox.vue'

const session = useSession()
const router = useRouter()
const route = useRoute()
const leaving = ref(false)
// History navigation can still fire behind a modal and discard the keyed view.
const removeRecoveryGuard = router.beforeEach(() => !session.suspended)
onUnmounted(removeRecoveryGuard)
const recovery = ref<HTMLDialogElement>()
watch(() => session.suspended, paused => {
  // Cover any existing modal too, without dismissing its unsaved editor.
  if (paused) recovery.value?.showModal()
  else recovery.value?.close()
}, { flush: 'post' })
const library = computed(() => route.name === 'home' && route.query.entry === 'library')
const searchHost = ref<HTMLElement>()
provide('searchHost', searchHost)
watch(() => [session.memberId, route.name, route.hash === '#governance'], async (_, __, onCleanup) => {
  if (!session.memberId || (route.name === 'inbox' && route.hash !== '#governance')) return
  let active = true
  onCleanup(() => { active = false })
  try {
    const data = await apiRequest<Schema['Inbox']>('/inbox?limit=1')
    if (active) session.unread = data.unread
  } catch { /* The inbox itself provides retry feedback. */ }
})
const refresh = () => { if (!document.hidden && !leaving.value) void session.restore() }

onMounted(() => {
  void session.restore()
  document.addEventListener('visibilitychange', refresh)
})
onUnmounted(() => document.removeEventListener('visibilitychange', refresh))
watch(() => [session.ready, session.memberId, route.name], () => {
  if (!session.ready) return
  if (!session.memberId && route.meta.memberOnly && !leaving.value) {
    const query = { resume: route.fullPath }
    void router.replace({ name: 'login', query })
  }
  if (session.memberId && ['login', 'register'].includes(String(route.name))) {
    const resume = route.query.resume
    const local = typeof resume === 'string' && /^\/(?![\\/])/.test(resume) && router.resolve(resume)
    void router.replace(local && (local.meta.memberOnly || local.name === 'post') ? local.fullPath : '/')
  }
})

async function logout() {
  if (leaving.value) return
  const member = session.memberId
  leaving.value = true
  try {
    // Clearing the session unmounts the editor. Run its route guard while
    // the current member can still save a draft or cancel the navigation.
    if (route.name === 'submit' || route.name === 'draft') {
      const cancelled = await router.replace('/')
      if (cancelled || member !== session.memberId) return
    }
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
  <header v-show="!session.suspended" class="site-header">
    <div class="wrap bar">
      <RouterLink class="brand" to="/" aria-label="DevForum 首页">
        <svg viewBox="0 0 36 36" width="27" height="27" aria-hidden="true">
          <path fill="currentColor" d="M2 9Q2 3 8 3H28Q34 3 34 9V23Q34 29 28 29H15L7 35V29Q2 28 2 23Z"/>
          <path d="m9 11 5 5-5 5m9 0h8" fill="none" stroke="white" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>
        </svg>DevForum
      </RouterLink>
      <nav class="main-nav" aria-label="主导航">
        <RouterLink to="/" :aria-current-value="library ? 'false' : 'page'" :class="{ chosen: !library && ['home','post'].includes(String(route.name)) }">社区</RouterLink>
        <RouterLink to="/?entry=library" :aria-current-value="library ? 'page' : 'false'" :class="{ chosen: library }">知识库</RouterLink>
        <RouterLink v-if="session.staff" class="staff-nav" to="/inbox#governance"
          :class="{ chosen: route.hash === '#governance' || route.name === 'intake-admin' }">治理</RouterLink>
      </nav>
      <div v-if="route.name !== 'login' && route.name !== 'register'" class="search-host" ref="searchHost">
        <SearchBox v-if="route.name !== 'home'" :key="route.fullPath" @search="q => router.push({ path: '/', query: q ? { q } : {} })" />
      </div>
      <nav v-if="session.ready" class="account" aria-label="账号">
        <template v-if="session.memberId">
          <RouterLink to="/submit" class="primary" aria-label="投稿">
            <svg width="15" height="15" viewBox="0 0 16 16" aria-hidden="true"><path d="M2 8h12M8 2v12" stroke="currentColor" stroke-width="2"/></svg>
            <span>投稿</span>
          </RouterLink>
          <RouterLink to="/inbox" class="bell" :aria-label="session.unread ? '消息与举报，' + session.unread + ' 条未读' : '消息与举报'" title="消息与举报">
            <svg width="21" height="21" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
              <path d="M5 10a7 7 0 0 1 14 0c0 5 2 5 2 7H3c0-2 2-2 2-7ZM10 20q2 2 4 0"/>
            </svg>
            <span v-if="session.unread">{{ session.unread > 99 ? '99+' : session.unread }}</span>
          </RouterLink>
          <AccountMenu :leaving="leaving" @logout="logout" />
        </template>
        <template v-else>
          <RouterLink to="/login">登录</RouterLink>
          <RouterLink to="/register" class="primary">注册</RouterLink>
        </template>
      </nav>
    </div>
  </header>
  <dialog v-if="session.suspended" ref="recovery" aria-labelledby="recover-title" @cancel.prevent>
    <h2 id="recover-title">暂时无法确认登录状态</h2>
    <p>当前页面已暂停。未提交的输入仅保留在此标签页，请勿刷新或关闭。</p>
    <p v-if="session.failure" role="alert" class="error">{{ session.failure }}</p>
    <button class="primary" :disabled="!session.failure" @click="session.restore">
      {{ session.failure ? '重试并继续' : '正在重新连接…' }}
    </button>
  </dialog>
  <div class="wrap" v-show="!session.suspended" :inert="session.suspended">
    <div class="notice" role="status" v-if="session.notice">
      {{ session.notice }}<button class="plain" aria-label="关闭提示" @click="session.notice = ''">×</button>
    </div>
    <p v-if="session.failure" class="error" role="alert">
      {{ session.failure }} <button @click="session.restore">重试</button>
    </p>
    <p v-else-if="!session.ready" role="status">正在读取会话…</p>
    <RouterView v-if="(session.ready || session.suspended) && (!route.meta.memberOnly || session.memberId)"
      :key="[route.name, route.params.draftId, route.params.receiptId, session.memberId].join(':')" />
  </div>
</template>

<style scoped>
dialog { width: min(430px, 92vw); padding: 26px; border: 0; border-radius: 16px; color: var(--ink) }
dialog::backdrop { background: #eff3fa }
dialog p { margin: 14px 0; line-height: 1.7 }
</style>
