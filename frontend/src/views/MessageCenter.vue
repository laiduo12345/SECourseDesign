<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { apiRequest, explain, type Schema } from '../api/client'
import { dateText, shortDate } from '../posts'
import { useSession } from '../session'

type Item = Schema['Inbox']['items'][number]
const session = useSession()
const route = useRoute()
const router = useRouter()
const tabs = { unread:'未读', all:'全部', archive:'归档', reports:'举报进度' }
const tab = computed(() => {
  const key = route.query.tab
  if (route.query.report !== undefined || key === 'reports') return 'reports'
  return key === 'archive' || key === 'unread' ? key : 'all'
})
const archived = computed(() => tab.value === 'archive')
const inbox = ref<Schema['Inbox']>()
const number = ref('')
const result = ref<Schema['ReportResult']>()
const states = { accepted:'已受理', verifying:'核实中', escalated:'已上报', closed:'已结案' }
const kinds: Record<string,string> = {
  reply:'讨论回复', adoption:'答案采纳', accepted:'举报受理', closed:'案件结案', restore:'内容恢复',
  featured:'帖子入选精选', moderated:'版务处置',
}
function destination(item: Item) {
  const report = /^report\/([1-9]\d*)$/.exec(item.objectKey || '')
  if (report && ['accepted','closed'].includes(item.kind)) {
    return { path:'/inbox?report=' + report[1], label:'查看案件 #' + report[1] }
  }
  if (!item.postId || !/^[1-9]\d*$/.test(item.postId)) return
  const hash = item.kind === 'reply' ? '#comments' : item.kind === 'adoption' ? '#answers' : ''
  return { path:'/posts/' + item.postId + hash, label:item.postTitle || '帖子 #' + item.postId }
}
const rows = computed(() => inbox.value?.items.map(item => ({item, link:destination(item)})))
const offline = ref(false)
const error = ref('')
const busy = ref(false)
const loading = ref(false)
const querying = ref(false)
const cursor = computed(() => typeof route.query.cursor === 'string' ? route.query.cursor : '')
let timer: ReturnType<typeof setInterval>
let generation = 0, lookupGeneration = 0
let last = '', key = ''

async function refresh() {
  const current = ++generation
  loading.value = true
  const params = new URLSearchParams({ archived:String(archived.value), unreadOnly:String(tab.value === 'unread') })
  if (cursor.value) params.set('cursor',cursor.value)
  try {
    const data = await apiRequest<Schema['Inbox']>('/inbox?' + params)
    if (current !== generation) return
    // A read/archive can empty the last cursor page while earlier items remain.
    if (cursor.value && !data.items.length && data.total && tab.value !== 'reports') {
      await router.replace({path:'/inbox', query:{tab:tab.value}})
      return
    }
    inbox.value = data
    session.unread = data.unread
    offline.value = false
  } catch {
    if (current === generation) offline.value = true
  } finally {
    if (current === generation) loading.value = false
  }
}
watch(number, () => {
  ++lookupGeneration
  result.value = undefined
  querying.value = false
  error.value = ''
}, {flush:'sync'})
async function lookup() {
  if (!/^[1-9]\d{0,18}$/.test(number.value)) {
    error.value = '请输入有效的案件编号。'
    return
  }
  const current = ++lookupGeneration
  result.value = undefined
  error.value = ''
  querying.value = true
  try {
    const data = await apiRequest<Schema['ReportResult']>('/reports/' + number.value)
    if (current === lookupGeneration) result.value = data
  } catch (e) {
    if (current === lookupGeneration) error.value = explain(e)
  } finally {
    if (current === lookupGeneration) querying.value = false
  }
}
function search() {
  if (route.query.report === number.value) void lookup()
  else void router.push({path:'/inbox', query:{report:number.value}})
}
async function mark(action: 'read_all' | 'archive' | 'unarchive' | 'read', eventKey?:string) {
  if (busy.value) return
  const body = JSON.stringify({action,eventKey})
  if (last !== body) key = crypto.randomUUID()
  last = body
  const location = route.fullPath
  busy.value = true
  error.value = ''
  try {
    const data = await apiRequest<Schema['Unread']>('/inbox/actions', {
      method:'POST', headers:{'Idempotency-Key':key}, body,
    })
    last = ''
    if (disposed) return
    session.unread = data.unread
    if (tab.value !== 'reports') await refresh()
  } catch (e) { if (route.fullPath === location) error.value = explain(e) }
  finally { busy.value = false }
}
let disposed = false
watch(() => route.fullPath, () => {
  ++lookupGeneration
  result.value = undefined
  querying.value = false
  error.value = ''
  offline.value = false
  inbox.value = undefined
  number.value = typeof route.query.report === 'string' ? route.query.report : ''
  if (number.value) void lookup()
  void refresh()
}, {immediate:true})
onMounted(() => {
  timer = setInterval(() => {
    if (!document.hidden && !loading.value && !busy.value) void refresh()
  }, 4000)
})
onUnmounted(() => {
  clearInterval(timer)
  disposed = true
  ++generation
  ++lookupGeneration
})
</script>

<template>
  <main class="center">
    <header>
      <h1>消息中心</h1>
      <RouterLink v-if="session.staff" to="/inbox#governance">举报管理 →</RouterLink>
    </header>
    <section class="panel">
      <nav aria-label="消息分类">
        <RouterLink v-for="(label, id) in tabs" :key="id" :to="{path:'/inbox',query:id==='all'?{}:{tab:id}}"
          :class="{selected:tab===id}" :aria-current="tab===id ? 'page' : undefined">
          {{ label }} <span v-if="id==='unread' && session.unread">{{ session.unread }}</span>
        </RouterLink>
      </nav>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
      <div v-if="tab==='reports'" class="lookup">
        <h2>查询举报进度</h2>
        <form @submit.prevent="search">
          <label>案件编号<input v-model.trim="number" required inputmode="numeric" pattern="[1-9][0-9]{0,18}" placeholder="输入举报回执中的编号" /></label>
          <button class="primary" :disabled="querying">查询</button>
        </form>
        <p v-if="querying" role="status">正在查询…</p>
        <aside v-if="result" role="status">
          <h2>案件 #{{ result.reportId }} · {{ states[result.status] }}</h2>
          <p>{{ result.resolution || '请留意后续消息，案件结案时将通知你。' }}</p>
        </aside>
      </div>
      <template v-else>
        <div class="toolbar">
          <h2>{{ archived ? '已归档' : tab === 'unread' ? '未读消息' : '收件箱' }}
            <small v-if="inbox">{{ archived ? (inbox.total ?? inbox.items.length) + ' 条' : inbox.unread + ' 未读' }}</small>
          </h2>
          <button v-if="!archived" class="plain" :disabled="busy || !inbox?.unread" @click="mark('read_all')">全部已读</button>
        </div>
        <p v-if="offline" role="alert">同步失败，正在重试。<button @click="refresh">立即重试</button></p>
        <p v-else-if="!inbox" class="message" role="status">正在读取消息…</p>
        <p v-else-if="!inbox.items.length" class="message">{{ tab==='unread' ? '没有未读消息' : '暂无消息' }}</p>
        <article v-for="{item,link} in rows" :key="item.eventKey" :data-event="item.eventKey" :class="{unread:!item.read}">
          <div class="summary">
            <strong><i v-if="!item.read" aria-label="未读" role="img"></i>{{ kinds[item.kind] || '社区消息' }}</strong>
            <time :datetime="item.deliveredAt" :title="dateText(item.deliveredAt)">{{ shortDate(item.deliveredAt) }}</time>
          </div>
          <div class="body">
            <p>{{ item.message }}</p>
            <RouterLink v-if="link" :to="link.path">{{ link.label }} →</RouterLink>
            <small v-else-if="['reply','adoption','restore','featured'].includes(item.kind)">原内容暂不可访问</small>
          </div>
          <div class="actions">
            <button v-if="!item.read" class="plain" :disabled="busy" @click="mark('read',item.eventKey)">标为已读</button>
            <button :disabled="busy" @click="mark(archived?'unarchive':'archive',item.eventKey)">{{ archived?'移回收件箱':'归档' }}</button>
          </div>
        </article>
        <footer v-if="cursor || inbox?.nextCursor">
          <RouterLink v-if="cursor" :to="{path:'/inbox',query:{tab}}">回到最新</RouterLink>
          <RouterLink v-if="inbox?.nextCursor" :to="{path:'/inbox',query:{tab,cursor:inbox.nextCursor}}">下一页 →</RouterLink>
        </footer>
      </template>
    </section>
  </main>
</template>

<style scoped>
.center { max-width: 920px; margin: 24px auto 60px; overflow-wrap: anywhere }
header, nav, .toolbar, .actions, footer, form { display: flex; align-items: center; gap: 12px }
header, .toolbar, footer { justify-content: space-between }
header { margin-bottom: 18px }
section { overflow: hidden }
nav, .toolbar, article, footer, [role=alert] { padding: 14px 24px }
nav { gap: clamp(12px, 4vw, 34px); padding-block: 0; border-bottom: 1px solid var(--line) }
nav a { color: var(--muted); padding: 16px 0 13px; border-bottom: 3px solid transparent; font-weight: 600 }
nav a.selected, nav a:hover { color: var(--blue); text-decoration: none; border-color: var(--blue) }
nav span { font-size: 12px; background: var(--soft); color: var(--blue); padding: 2px 6px; border-radius: 8px }
.toolbar { min-height: 61px }
.toolbar h2 { font-size: 16px }
small, time { color: var(--muted); font-size: 13px; font-weight: 400 }
h2 small { margin-left: 6px }
article { display: grid; align-items: center; gap: 16px; grid-template-columns: 108px 1fr auto; border-top: 1px solid var(--line); padding-block: 18px }
.unread { background: #f8faff }
article:hover { background: #f1f6ff }
.summary, .body { display: grid; gap: 4px; font-size: 14px }
.summary { padding-left: 13px }
strong { position: relative }
i { position: absolute; left: -13px; top: 8px; width: 7px; height: 7px; border-radius: 50%; background: var(--blue) }
.body p { color: var(--text) }
.actions button, .toolbar button { color: var(--blue); font-size: 14px; padding: 6px 10px }
.lookup { padding: clamp(16px, 4vw, 32px) }
form { align-items: end; margin: 20px 0; max-width: 480px }
label { flex: 1; min-width: 0; display: grid; gap: 8px }
aside { background: var(--soft); padding: 20px; border-radius: 10px }
aside p { margin-top: 8px; color: var(--text) }
@media(max-width:680px) {
  nav, .toolbar, article, footer { padding-inline: 15px }
  nav { justify-content: space-between; font-size: 14px; gap: 4px }
  article { grid-template-columns: 1fr; gap: 6px; padding-block: 14px }
  .summary { display: flex; justify-content: space-between }
  .actions { justify-content: end; gap: 6px }
  .actions button { min-height: 36px }
}
</style>
