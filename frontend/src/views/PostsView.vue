<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { apiRequest, explain, type Schema } from '../api/client'
import '../reading.css'
import { dateText, kindName, position } from '../posts'

const route = useRoute()
const router = useRouter()
const entries = {latest: '最新', board: '板块', questions: '问答'}
const defaults = {entry:'latest', q:'', boardId:'', tag:'', kind:'', sort:'latest', quality:'', source:'', authorId:''}
type Filters = typeof defaults
const form = reactive({...defaults})
const catalog = ref<Schema['Catalog']>({boards:[], tags:[], sources:[]})
const catalogError = ref('')
const items = ref<Schema['PostSummary'][]>([])
const busy = ref(false)
const error = ref('')
const cursor = ref('')
let current = 0
let pages = 0
const applied = reactive({...defaults})
const advanced = ref(false)
const hasChanges = computed(() => JSON.stringify(form) !== JSON.stringify(applied))
const boardNames = computed(() => Object.fromEntries(catalog.value.boards.map(b => [b.id,b.name])))

function query(filters: Filters) {
  return Object.fromEntries(Object.entries(filters).filter(([,value]) => value !== ''))
}
async function catalogLoad() {
  catalogError.value = ''
  try {
    catalog.value = await apiRequest('/catalog')
  } catch (e) {
    catalogError.value = explain(e)
  }
}
async function page(token: number) {
  const params = new URLSearchParams(query(applied))
  if (cursor.value) params.set('cursor', cursor.value)
  const result = await apiRequest<Schema['PostPage']>('/posts?' + params)
  if (token !== current) return
  items.value.push(...result.items)
  cursor.value = result.nextCursor || ''
  pages++
}
async function load(append = false) {
  if (append && (busy.value || !cursor.value || hasChanges.value)) return
  const token = ++current
  const restore = !append && position.url === route.fullPath
  const count = restore ? position.pages : 1
  if (!append) {
    items.value = []
    cursor.value = ''
    pages = 0
  }
  busy.value = true
  error.value = ''
  try {
    for (let i = 0; i < count; i++) {
      await page(token)
      if (current !== token || !cursor.value) break
    }
    if (restore && current === token) {
      await nextTick()
      document.getElementById(position.focus)?.focus({preventScroll: true})
      window.scrollTo(0, position.scroll)
    }
  } catch (e) {
    if (current === token) error.value = explain(e)
  } finally {
    if (current === token) {
      busy.value = false
      if (restore) position.url = ''
    }
  }
}

function apply(entry = form.entry) {
  form.q = form.q.trim()
  form.entry = entry
  if (entry === 'questions') form.kind = ''
  if (entry === 'board' && !form.boardId) form.boardId = catalog.value.boards[0]?.id || ''
  const target = {path:'/', query:query(form)}
  if (router.resolve(target).fullPath === route.fullPath) void load()
  else void router.push(target)
}
function clear() {
  Object.assign(form, defaults)
  advanced.value = false
  apply()
}
function switchEntry(entry: string) {
  if (form.entry === 'board' && entry !== 'board') form.boardId = ''
  apply(entry)
}
watch(() => route.fullPath, () => {
  const next = {...defaults}
  for (const key of Object.keys(next) as (keyof Filters)[]) {
    const value = route.query[key]
    if (typeof value === 'string') next[key] = value
  }
  Object.assign(form, next)
  Object.assign(applied, next)
  advanced.value = !!(form.quality || form.source || form.authorId)
  void load()
}, {immediate:true})
onBeforeRouteLeave(to => {
  if (to.name === 'post') {
    Object.assign(position, {url:route.fullPath, pages:Math.max(pages,1), scroll:window.scrollY, focus:'post-' + to.params.postId})
  }
})
onBeforeUnmount(() => { ++current })
void catalogLoad()
</script>

<template>
  <main class="feed">
    <div class="heading">
      <h1>技术讨论</h1>
      <form class="search" role="search" @submit.prevent="apply()">
        <svg viewBox="0 0 24 24" width="20" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="10" cy="10" r="7"/><path d="m15 15 6 6"/></svg>
        <input v-model="form.q" type="search" aria-label="搜索关键词" placeholder="搜索标题、正文或标签" />
        <button class="primary">搜索</button>
      </form>
    </div>
    <div class="feed-grid">
      <div class="panel stream">
        <nav class="tabs" aria-label="阅读入口">
          <button v-for="(name, key) in entries" :key="key" :aria-pressed="form.entry===key" @click="switchEntry(key)">{{ name }}</button>
        </nav>
        <ul class="results">
          <li v-for="item in items" :key="item.id">
            <div class="meta">
              <span class="kind" :class="item.kind">{{ kindName[item.kind] }}</span>
              <span>{{ boardNames[item.boardId] }}</span>
              <span>{{ item.authorName || item.source || '社区收录' }}</span>
              <time :datetime="item.publishedAt">{{ dateText(item.publishedAt) }}</time>
            </div>
            <h2>
              <RouterLink :id="'post-'+item.id" :to="{ name:'post', params:{postId:item.id}, state:{fromPosts:true} }">{{ item.title }}</RouterLink>
            </h2>
            <p v-if="item.excerpt" class="excerpt">{{ item.excerpt.split(/\n\s*\n/)[0] }}</p>
            <div class="tags" v-if="item.tags.length">
              <button v-for="tag in item.tags" :key="tag" @click="form.tag=tag; apply()">{{ tag }}</button>
            </div>
          </li>
        </ul>
        <div class="message" aria-live="polite">
          <p v-if="busy" role="status">正在加载…</p>
          <p v-else-if="error" role="alert">{{ error }} <button @click="load(!!cursor && !hasChanges)">重试</button></p>
          <button v-else-if="hasChanges" @click="apply()">应用新条件</button>
          <p v-else-if="!items.length">没有找到匹配的帖子 <button class="plain" @click="clear">清除筛选</button></p>
          <button v-else-if="cursor" @click="load(true)">下一页</button>
          <p v-else>已显示全部 {{ items.length }} 篇帖子</p>
        </div>
      </div>
      <aside class="panel filters">
        <div class="filter-title"><h2>筛选条件</h2><button class="plain" @click="clear">重置</button></div>
        <p v-if="catalogError" class="error" role="alert">{{ catalogError }} <button @click="catalogLoad">重试目录</button></p>
        <form @submit.prevent="apply()">
          <label>板块<select v-model="form.boardId" aria-label="板块"><option value="">全部板块</option>
            <option v-for="board in catalog.boards" :key="board.id" :value="board.id">{{ board.name }}</option>
          </select></label>
          <label>类型<select v-model="form.kind" aria-label="类型" :disabled="form.entry === 'questions'"><option value="">{{ form.entry==='questions' ? '仅问答' : '全部类型' }}</option>
            <option v-for="(label, value) in kindName" :key="value" :value="value">{{ label }}</option>
          </select></label>
          <label>标签<select v-model="form.tag" aria-label="标签"><option value="">全部标签</option>
            <option v-for="t in catalog.tags" :key="t.id" :value="t.name">{{ t.name }}</option>
          </select></label>
          <label>排序<select v-model="form.sort" aria-label="排序"><option value="latest">最新发布</option><option value="updated">最近更新</option></select></label>
          <button type="button" class="plain expand" :aria-expanded="advanced" @click="advanced=!advanced">{{ advanced ? '收起更多条件 −' : '更多条件 ＋' }}</button>
          <template v-if="advanced">
            <label>质量状态<select v-model="form.quality">
              <option value="">全部状态</option><option value="normal">普通</option><option value="candidate">候选</option><option value="featured">精选</option><option value="downranked">降权</option>
            </select></label>
            <label>来源<input v-model.trim="form.source" list="sources" placeholder="来源名称" /></label>
            <datalist id="sources"><option v-for="s in catalog.sources" :key="s.id" :value="s.name" /></datalist>
            <label>作者编号<input v-model.trim="form.authorId" inputmode="numeric" pattern="[1-9][0-9]*" /></label>
          </template>
          <button class="primary">应用筛选</button>
        </form>
      </aside>
    </div>
  </main>
</template>
