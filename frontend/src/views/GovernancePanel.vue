<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, writeOptions, type Schema } from '../api/client'
import { useSession } from '../session'
import { dateText } from '../posts'
import CaseHandling from './CaseHandling.vue'

type Entry = Schema['ReportsPage']['items'][number]
type Mode = 'pending' | 'closed' | 'manual'
type ManualAction = Schema['Direct']['action'] | 'restore'
type Action = ManualAction | Schema['CloseReport']['action']
const labels: Record<Action,string> = {
  hide_post:'隐藏帖子', hide_comment:'隐藏回复', restore:'恢复内容', lock:'锁定帖子', unlock:'解锁帖子',
  pin:'置顶帖子', unpin:'取消置顶', nominate:'提名精选', feature:'批准精选',
  withdraw:'下架帖子', delete:'删除帖子', dismiss:'驳回举报',
}
const adminOnly: ManualAction[] = ['withdraw','delete','feature']
const destructive: Action[] = ['hide_post','hide_comment','withdraw','delete']
type Proposal = { title:string; object:string; reason:string; path:string; action:Action; key:string; draft:string }
const session = useSession()
const isAdmin = computed(() => session.roles.includes('admin'))
const manualChoices = computed(() => (Object.keys(labels) as Action[]).filter(
  (a): a is ManualAction => a !== 'dismiss' && (isAdmin.value || !adminOnly.includes(a)),
))
const mode = ref<Mode>('pending')
const queue = ref<Schema['ReportsPage']>()
const selected = ref<string>()
const opened = ref(false)
const current = computed(() => queue.value?.items.find(item => item.report.reportId === selected.value))
const heading = ref<HTMLElement>()
const states = {accepted:'已受理',verifying:'核实中',escalated:'已移交',closed:'已结案'}
const canClose = computed(() => {
  const report = current.value?.report
  return report?.status === 'accepted' ||
    (report?.status === 'verifying' && !!session.memberId && report.handlerId === session.memberId &&
      (!report.takenOver || isAdmin.value))
})
const reasons = ref<Record<string,string>>({})
const manual = ref<ManualAction>('hide_post')
const targetName = computed(() => manual.value === 'restore' ? '隐藏或下架决定' :
  manual.value === 'hide_comment' ? '回复' : '帖子')
const number = ref('')
const draft = computed(() => mode.value === 'manual' ? manual.value + '/' + number.value : 'report/' + selected.value)
const reason = computed({
  get: () => reasons.value[draft.value] || '',
  set: v => { reasons.value[draft.value] = v },
})
const confirmation = ref<HTMLDialogElement>()
const proposal = ref<Proposal>()
const decision = ref<Schema['DecisionResult']>()
const error = ref(''), failure = ref('')
const busy = ref(false), loading = ref(false)
const cursor = ref('')
let generation = 0
const attempts = new Map<string,Proposal>()
const changed = ref('')

function afterStep(message:string) {
  changed.value = message
  decision.value = undefined
  void load()
}

function handler(item:Entry) {
  if (item.report.handlerId) return '经办人 #' + item.report.handlerId
  return item.report.status === 'escalated' ? '待管理员接手' : '暂无经办人'
}

function subject(item: Entry) {
  return 'commentId' in item.target ? '回复 #' + item.target.commentId : '帖子 #' + item.target.postId
}
function reset() {
  ++generation
  confirmation.value?.close()
  attempts.clear()
  proposal.value = undefined
  changed.value = ''
  busy.value = loading.value = opened.value = false
  queue.value = decision.value = undefined
  reasons.value = {}
  manual.value = 'hide_post'
  number.value = error.value = failure.value = cursor.value = ''
  selected.value = undefined
}
function denied(e: unknown) {
  if (!(e instanceof ApiError) || ![401,403].includes(e.status)) return false
  reset()
  error.value = '当前账号无法处理这些案件，请检查板块权限。'
  void session.restore()
  return true
}
async function load(page = cursor.value) {
  const id = ++generation
  loading.value = true
  error.value = ''
  const params = new URLSearchParams({closed:String(mode.value === 'closed')})
  if (page) params.set('cursor', page)
  try {
    const data = await apiRequest<Schema['ReportsPage']>('/reports?' + params)
    if (id !== generation) return
    cursor.value = page
    queue.value = data
    if (!current.value) {
      selected.value = data.items[0]?.report.reportId
      opened.value = false
    }
  } catch (e) {
    if (id === generation && !denied(e)) {
      error.value = explain(e)
      queue.value = undefined
      opened.value = false
    }
  } finally { if (id === generation) loading.value = false }
}
watch(() => JSON.stringify([session.memberId,session.roles,session.grantedBoards]), () => {
  reset()
  if (session.staff) {
    mode.value = 'pending'
    void load()
  }
}, {immediate:true})
onBeforeUnmount(() => { ++generation })

function change(next: Mode) {
  if (busy.value || mode.value === next) return
  ++generation
  changed.value = ''
  mode.value = next
  loading.value = opened.value = false
  selected.value = undefined
  cursor.value = error.value = ''
  if (next !== 'manual') {
    queue.value = undefined
    void load()
  }
}
async function select(item: Entry) {
  selected.value = item.report.reportId
  opened.value = true
  await nextTick()
  heading.value?.focus({preventScroll:true})
  heading.value?.scrollIntoView?.({block:'nearest'})
}
async function back() {
  opened.value = false
  await nextTick()
  document.getElementById('case-' + selected.value)?.focus()
}
async function propose(action:Action) {
  const item = current.value
  const isManual = mode.value === 'manual'
  if (!reason.value.trim() || busy.value || loading.value) return
  if (isManual ? !/^[1-9]\d{0,18}$/.test(number.value) || !manualChoices.value.includes(manual.value)
    : !item || !canClose.value) return
  const title = isManual || action === 'dismiss' ? labels[action] :
    action.startsWith('hide') ? '隐藏并结案' : labels[action] + '并结案'
  const object = isManual ? targetName.value + ' #' + number.value :
    '案件 #' + item!.report.reportId + ' · ' + subject(item!) + ' · ' + item!.target.category
  const path = isManual ? '/moderation-decisions' + (action === 'restore' ? '/' + number.value + '/restoration' : '') :
    '/reports/' + item!.report.reportId + '/closure'
  const text = reason.value.trim()
  const intent = JSON.stringify([draft.value,action,text])
  proposal.value = attempts.get(intent) ?? {action,title,object,path,reason:text,key:crypto.randomUUID(),draft:draft.value}
  failure.value = changed.value = ''
  await nextTick()
  if (proposal.value) confirmation.value?.showModal()
}
async function confirm() {
  const p = proposal.value
  if (!p || busy.value || draft.value !== p.draft || reason.value.trim() !== p.reason) return
  const id = generation
  // A cancelled dialog does not invalidate the receipt of an unconfirmed write.
  const intent = JSON.stringify([p.draft,p.action,p.reason])
  attempts.set(intent,p)
  busy.value = true
  failure.value = ''
  const target = p.path === '/moderation-decisions'
    ? (p.action === 'hide_comment' ? {commentId:number.value} : {postId:number.value}) : {}
  const body = { ...target, reason:p.reason, action:p.action === 'restore' ? undefined : p.action }
  try {
    const data = await apiRequest<Schema['DecisionResult']>(p.path, writeOptions('POST',body,p.key))
    if (id !== generation) return
    decision.value = data
    delete reasons.value[p.draft]
    for (const [key, prior] of attempts) {
      if (prior.draft === p.draft) attempts.delete(key)
    }
    proposal.value = undefined
    confirmation.value?.close()
    busy.value = false
    if (mode.value === 'manual') {
      number.value = ''
      return
    }
    const index = queue.value!.items.findIndex(row => row.report.reportId === selected.value)
    const next = queue.value!.items[index+1] ?? queue.value!.items[index-1]
    selected.value = next?.report.reportId
    await load()
    if (!queue.value?.items.length && cursor.value && !error.value) await load('')
    if (current.value && opened.value) await select(current.value)
  } catch (e) {
    if (id !== generation || denied(e)) return
    if (e instanceof ApiError && [404,409].includes(e.status) && mode.value === 'pending') {
      // Never invite a blind resubmission after a competing closure.
      attempts.delete(intent)
      confirmation.value?.close()
      proposal.value = undefined
      decision.value = undefined
      changed.value = p.object + ' 的状态已变化，请核对最新队列。'
      busy.value = opened.value = false
      await load('')
    } else failure.value = explain(e)
  } finally { if (id === generation) busy.value = false }
}
</script>

<template>
  <main class="workbench" id="governance">
    <header>
      <h1>举报管理</h1>
      <RouterLink to="/inbox">收件箱</RouterLink>
      <RouterLink v-if="session.roles.includes('admin')" to="/admin/intake">外链审核 →</RouterLink>
    </header>
    <nav aria-label="案件分类">
      <button :aria-pressed="mode==='pending'" :disabled="busy" @click="change('pending')">待处理 <span>{{ queue?.pendingCount }}</span></button>
      <button :aria-pressed="mode==='closed'" :disabled="busy" @click="change('closed')">已结案 <span>{{ queue?.closedCount }}</span></button>
      <button :aria-pressed="mode==='manual'" :disabled="busy" @click="change('manual')">手动处置</button>
    </nav>
    <p v-if="changed" role="alert" class="notice">{{ changed }}</p>
    <p v-if="decision" class="notice" role="status">
      已记录决定 #{{ decision.decisionId }} · {{ decision.reason }}
      <button class="plain" aria-label="关闭提示" @click="decision=undefined">×</button>
    </p>
    <p v-if="error" role="alert" class="error">{{ error }} <button @click="load()">重新加载</button></p>
    <details v-if="mode==='pending' && session.roles.includes('moderator') && !isAdmin"
      :key="session.memberId" class="forward">
      <summary>按案号移交管辖范围外的举报</summary>
      <CaseHandling :disabled="busy || loading" @busy="busy=$event" @refresh="afterStep" />
    </details>
    <form v-if="mode==='manual'" class="manual panel" @submit.prevent="propose(manual)">
      <h2>手动处置</h2>
      <label>处置方式
        <select v-model="manual" :disabled="busy" @change="number=''">
          <option v-for="a in manualChoices" :key="a" :value="a">{{ labels[a] }}</option>
        </select>
      </label>
      <label>{{ targetName }}编号
        <input required v-model.trim="number" :disabled="busy" inputmode="numeric" pattern="[1-9][0-9]{0,18}" />
      </label>
      <small v-if="manual==='restore'">请填写当前生效的决定编号。帖子恢复后回到常规状态，不再置顶。</small>
      <small v-if="manual==='nominate'">提名只会进入精选候选队列，仍需管理员批准。</small>
      <small v-if="manual==='feature'">批准后入选理由将公开展示，请勿填写内部信息。</small>
      <label>{{ manual==='feature'?'公开入选理由':'处置或复核理由' }}
        <textarea v-model="reason" required rows="4" :disabled="busy || !number" />
      </label>
      <button :class="{danger:destructive.includes(manual)}" :disabled="busy || !reason.trim()">{{ labels[manual] }}</button>
    </form>
    <div v-else class="workspace" :class="{ opened }">
      <section class="panel queue">
        <div class="line">
          <h2>{{ mode==='closed'?'结案记录':'举报队列' }}</h2>
          <button class="plain" :disabled="busy || loading" @click="load()">刷新队列</button>
        </div>
        <p v-if="loading" role="status" class="message">正在读取案件…</p>
        <p v-else-if="queue && !queue.items.length" class="message">暂无{{ mode==='closed'?'结案记录':'待处理案件' }}</p>
        <button v-for="item in queue?.items" :id="'case-'+item.report.reportId" :key="item.report.reportId"
          :disabled="busy || loading" class="case" :aria-current="item===current" @click="select(item)">
          <span class="line"><strong>案件 #{{ item.report.reportId }}</strong><em>{{ states[item.report.status] }}</em></span>
          <b>{{ item.target.category }} · {{ subject(item) }}</b>
          <small>{{ handler(item) }} · {{ item.target.description }}</small>
        </button>
        <div v-if="cursor || queue?.nextCursor" class="line pages">
          <button v-if="cursor" :disabled="busy || loading" @click="load('')">回到首批</button>
          <button v-if="queue?.nextCursor" :disabled="busy || loading" @click="load(queue.nextCursor)">下一页</button>
        </div>
      </section>
      <article v-if="current" class="panel detail">
        <button class="back plain" @click="back">← 返回队列</button>
        <div class="line">
          <h2 ref="heading" tabindex="-1">案件 #{{ current.report.reportId }} · {{ current.target.category }}</h2>
          <em :class="{closed:mode==='closed'}">{{ states[current.report.status] }}</em>
        </div>
        <div class="subject">{{ subject(current) }}
          <RouterLink v-if="'postId' in current.target && mode==='pending'" :to="'/posts/'+current.target.postId" target="_blank" rel="noopener">查看帖子 ↗</RouterLink>
        </div>
        <h3>举报说明</h3><p>{{ current.target.description }}</p>
        <h3>举报时的内容</h3><blockquote>{{ current.evidence }}</blockquote>
        <small>{{ handler(current) }}</small>
        <CaseHandling :key="current.report.reportId" :report="current.report" :subject="subject(current)"
          :evidence="current.evidence" :disabled="busy || loading" @busy="busy=$event" @refresh="afterStep" />
        <template v-if="canClose">
          <label>处置理由<textarea v-model="reason" :disabled="busy || loading" rows="3" :placeholder="'填写案件 #' + current.report.reportId + ' 的处置依据'" /></label>
          <div class="controls">
            <button :disabled="busy || loading || !reason.trim()" @click="propose('dismiss')">驳回举报</button>
            <button class="danger" :disabled="busy || loading || !reason.trim()" @click="propose('commentId' in current.target?'hide_comment':'hide_post')">隐藏并结案</button>
            <template v-if="'postId' in current.target">
              <button :disabled="busy || loading || !reason.trim()" @click="propose('lock')">锁帖并结案</button>
              <button :disabled="busy || loading || !reason.trim()" @click="propose('unpin')">取消置顶并结案</button>
              <button v-if="isAdmin" class="danger" :disabled="busy || loading || !reason.trim()" @click="propose('withdraw')">下架并结案</button>
              <button v-if="isAdmin" class="danger" :disabled="busy || loading || !reason.trim()" @click="propose('delete')">删除并结案</button>
            </template>
          </div>
        </template>
        <p v-else-if="current.report.takenOver" class="notice">仅接手案件且仍有管理员权限的经办人可结案。</p>
        <p v-else-if="current.report.status!=='closed'" class="notice">
          {{ current.report.status==='escalated'?'已移交，等待管理员接手。':'案件核实中，仅当前经办人可结案。' }}
        </p>
        <template v-else>
          <h3>{{ current.report.resolution }} · 决定 #{{ current.report.decision?.decisionId }}</h3>
          <p>{{ current.report.decision?.reason }}</p>
          <small v-if="current.report.decision">{{ dateText(current.report.decision.decidedAt) }}</small>
        </template>
      </article>
    </div>
    <dialog ref="confirmation" aria-labelledby="confirm-action" @cancel="busy && $event.preventDefault()">
      <div v-if="proposal">
        <h2 id="confirm-action">确认{{ proposal.title }}？</h2>
        <p>{{ proposal.object }}</p>
        <p v-if="proposal.action==='delete'" class="error">删除后不能通过版务恢复。请核对帖子编号。</p>
        <p v-if="proposal.action==='feature'">以下理由会向读者公开。</p>
        <blockquote>{{ proposal.reason }}</blockquote>
        <p v-if="failure" class="error" role="alert">{{ failure }}</p>
        <div class="controls">
          <button autofocus :disabled="busy" @click="confirmation?.close()">取消</button>
          <button :class="destructive.includes(proposal.action)?'danger':'primary'" :disabled="busy" @click="confirm">
            {{ busy?'处理中…':'确认'+proposal.title }}
          </button>
        </div>
      </div>
    </dialog>
  </main>
</template>

<style scoped>
.workbench { max-width: 1080px; margin: 24px auto 64px; overflow-wrap: anywhere }
header, nav, .line, .controls { display: flex; align-items: center; gap: 14px; flex-wrap: wrap }
header { font-size: 14px }
h1 { margin-right: auto }
nav { border-bottom: 1px solid var(--line); margin: 14px 0 20px; gap: 26px }
nav button { background: none; color: var(--muted); border: 0; border-bottom: 3px solid transparent; border-radius: 0; font-weight: 600; padding: 10px 0 }
nav button[aria-pressed=true] { color: var(--blue); border-color: var(--blue) }
nav span { font-size: 13px; margin-left: 3px }
.workspace { display: grid; grid-template-columns: minmax(280px, 32%) minmax(0,1fr); gap: 20px; align-items: start }
.queue { overflow: auto; max-height: calc(100dvh - 115px) }
.queue > .line { padding: 16px 20px }
.queue h2 { font-size: 16px }
.plain { color: var(--blue); font-size: 14px }
.line { justify-content: space-between; gap: 6px }
.case { display: grid; width: 100%; text-align: left; gap: 6px; padding: 16px 20px; border: 0; border-top: 1px solid var(--line); border-radius: 0; font-size: 14px; overflow-wrap: anywhere }
.case b { font-weight: 500 }
.case:hover, .case[aria-current=true] { background: var(--soft); box-shadow: inset 3px 0 var(--blue) }
.case:focus-visible { outline-offset: -4px }
.case[aria-current=true] strong { color: var(--blue) }
small { display: block; color: var(--muted); font-size: 13px }
.case small { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; min-width: 0 }
em { font-size: 12px; background: #fff3db; color: #885113; padding: 2px 9px; font-style: normal; border-radius: 6px; flex-shrink: 0 }
em.closed { background: #e1f5ec; color: #166343 }
.detail, .manual { padding: clamp(18px, 3vw, 30px) }
.manual { max-width: 640px }
.forward { margin-bottom: 16px; color: var(--muted); font-size: 14px }
.forward summary { cursor: pointer; color: var(--blue); width: fit-content }
.subject { color: var(--muted); font-size: 14px; margin: 8px 0 20px; padding-bottom: 18px; border-bottom: 1px solid var(--line) }
.subject a { margin-left: 12px }
label, h3 { display: grid; gap: 8px; margin: 18px 0 6px; font-size: 14px; font-weight: 600 }
p, blockquote { color: var(--text); white-space: pre-wrap }
blockquote { margin: 8px 0 16px; background: #f5f7fb; border-left: 3px solid #cdd9ee; border-radius: 4px 8px 8px 4px; padding: 14px; overflow: auto; max-height: 28dvh }
textarea, input, select { font-weight: 400; width: 100% }
.controls { justify-content: end; margin-top: 18px; gap: 10px }
button.danger { background: var(--danger); color: white; border-color: transparent }
button.danger:hover:not(:disabled) { background: #901b20; color: white }
dialog { border: 0; width: min(440px,92vw); padding: 24px; border-radius: 14px; color: var(--ink); overflow-wrap: anywhere }
dialog p { margin-top: 14px }
dialog::backdrop { background: #12243b66 }
.back { display: none }
@media(max-width:760px) {
  .workspace { display: block }
  .queue { max-height: none }
  .opened .queue, .workspace:not(.opened) .detail { display: none }
  .back { display: block; margin-bottom: 16px }
  header, nav { gap: 14px }
  h1 { font-size: 21px }
}
</style>
