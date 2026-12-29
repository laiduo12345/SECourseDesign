<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { apiRequest, explain, type Schema } from '../api/client'
import { useSession } from '../session'

const session = useSession()
const route = useRoute()
const inbox = ref<Schema['Inbox']>()
const archived = ref(false)
const number = ref(String(route.query.report || ''))
const result = ref<Schema['ReportResult']>()
const error = ref('')
const offline = ref(false)
const busy = ref(false)
const states = {accepted:'已受理',verifying:'核实中',escalated:'已上报',closed:'已结案'}
let timer: ReturnType<typeof setInterval>
let generation = 0
let refreshing = false
let lookupGeneration = 0
const page = ref('')
let last = '', key = ''

async function refresh(cursor = page.value) {
  page.value = cursor
  const current = ++generation
  refreshing = true
  try {
    const value = await apiRequest<Schema['Inbox']>('/inbox?archived=' + archived.value +
      (cursor ? '&cursor=' + encodeURIComponent(cursor) : ''))
    if (generation === current) {
      inbox.value = value
      session.unread = value.unread
      offline.value = false
    }
  } catch { if (generation === current) offline.value = true }
  finally { if (generation === current) refreshing = false }
}
function toggleArchive() {
  archived.value = !archived.value
  inbox.value = undefined
  void refresh('')
}
watch(number, () => {
  ++lookupGeneration
  result.value = undefined
}, {flush:'sync'})
async function lookup() {
  const current = ++lookupGeneration
  result.value = undefined
  error.value = ''
  if (!/^[1-9]\d*$/.test(number.value)) return
  try {
    const value = await apiRequest<Schema['ReportResult']>('/reports/' + number.value)
    if (current === lookupGeneration) result.value = value
  } catch (e) { if (current === lookupGeneration) error.value = explain(e) }
}
async function write(path: string, data: object) {
  if (busy.value) return
  const body = JSON.stringify(data)
  if (last !== path + body) key = crypto.randomUUID()
  last = path + body
  busy.value = true
  error.value = ''
  try {
    await apiRequest<Schema['Unread']>(path, {
      method:'POST', headers:{'Idempotency-Key':key}, body
    })
    last = ''
    await refresh('')
  } catch (e) { error.value = explain(e) }
  finally { busy.value = false }
}
onMounted(() => {
  void refresh()
  if (number.value) void lookup()
  // A slow poll must be allowed to finish. Explicit navigation and writes
  // still supersede older requests via the generation check in refresh().
  timer = setInterval(() => {
    if (!document.hidden && !refreshing) void refresh()
  }, 4000)
})
onUnmounted(() => {
  clearInterval(timer)
  ++generation
})
</script>

<template>
  <main class="center">
    <header>
      <h1>消息与举报</h1>
      <RouterLink v-if="session.staff" to="/inbox#governance">举报管理 →</RouterLink>
    </header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <section class="panel">
      <div class="actions">
        <h2>{{ archived ? '已归档' : '收件箱' }} · {{ inbox?.unread ?? '…' }} 未读</h2>
        <button @click="toggleArchive">{{ archived ? '返回收件箱' : '查看归档' }}</button>
        <button v-if="!archived" :disabled="busy || !inbox?.unread" @click="write('/inbox/actions',{action:'read_all'})">全部已读</button>
      </div>
      <p v-if="offline" role="alert">同步失败，正在重试。</p>
      <p v-else-if="inbox && !inbox.items.length" class="message">暂无消息</p>
      <article v-for="item in inbox?.items" :key="item.eventKey" class="actions" :class="{ unread: !item.read }">
        <div><strong v-if="!item.read">未读</strong>{{ item.message }}
        <small>{{ new Date(item.deliveredAt).toLocaleString() }}</small>
        </div>
        <button v-if="!item.read" :disabled="busy" @click="write('/inbox/actions',{action:'read',eventKey:item.eventKey})">已读</button>
        <button :disabled="busy" @click="write('/inbox/actions',{action:archived?'unarchive':'archive',eventKey:item.eventKey})">{{ archived?'移回':'归档' }}</button>
      </article>
      <button v-if="page" @click="refresh('')">最新消息</button>
      <button v-if="inbox?.nextCursor" @click="refresh(inbox.nextCursor)">下一页</button>
    </section>
    <section class="panel">
      <h2>举报进度</h2>
      <form @submit.prevent="lookup">
        <label>案件编号 <input v-model="number" required pattern="[1-9][0-9]*" /></label>
        <button>查询</button>
      </form>
      <p v-if="result" role="status">#{{ result.reportId }} · {{ states[result.status] }} {{ result.resolution }}</p>
    </section>
  </main>
</template>

<style scoped>
.center { max-width: 880px; margin: 24px auto; overflow-wrap: anywhere }
header, .actions, form { display: flex; flex-wrap: wrap; align-items: center; gap: 10px }
header { justify-content: space-between }
.actions > :first-child { margin-right: auto }
section { padding: clamp(15px, 3vw, 24px); margin-block: 16px }
article { margin-top: 14px; padding-top: 14px; border-top: 1px solid var(--line) }
.unread strong { display: inline-block; border-radius: 5px; margin-right: 8px; padding: 2px 6px; font-size: 12px; background: var(--soft); color: var(--blue) }
button { color: #1949ae; font-size: 14px; padding: 6px 11px }
form, section > p { margin-block: 12px }
form label { flex: 1 1 155px; max-width: 350px }
form button { min-height: 40px }
label { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; font-size: 14px }
input { flex: 1; min-width: 68px }
small { display: block; color: var(--muted); margin-top: 5px }
</style>
