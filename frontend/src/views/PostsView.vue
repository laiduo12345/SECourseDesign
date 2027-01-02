<script setup lang="ts">
import { computed, inject, nextTick, onBeforeUnmount, reactive, ref, watch, type Ref } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { usePostFilters } from '../components/usePostFilters'
import { apiRequest, explain, type Schema } from '../api/client'
import { useSession } from '../session'
import Avatar from '../components/Avatar.vue'
import PageNav from '../components/PageNav.vue'
import FeedFilters from '../components/FeedFilters.vue'
import SearchBox from '../components/SearchBox.vue'
import PostStatus from '../components/PostStatus.vue'
import { boardColor, dateText, defaultFilters, excerpt, kindName, position, qualities, shortDate, type Filters } from '../posts'
import '../reading.css'

const route = useRoute()
const router = useRouter()
const session = useSession()
const searchHost = inject<Ref<HTMLElement | undefined> | undefined>('searchHost', undefined)
const drawer = ref<InstanceType<typeof FeedFilters>>()
const form = reactive({ ...defaultFilters })
const library = computed(() => form.entry === 'library')
const entries = computed(() => [
  ['latest','最新'], ['featured','精选'], ...(session.memberId ? [['following','关注']] : []),
  ['questions','问答'], ['external','外链'],
])
const activeTab = computed(() => {
  if (form.entry === 'latest' || form.entry === 'board') return form.kind === 'external' ? 'external' : 'latest'
  return form.entry
})
const catalog = ref<Schema['Catalog']>({boards:[], tags:[], sources:[]})
const catalogError = ref('')
const items = ref<Schema['PostSummary'][]>([])
const busy = ref(false)
const error = ref('')
const sizes = [10, 20, 50]
const size = ref(10)
const page = ref(1)
const total = ref(0)
const results = ref<HTMLElement>()
let focusPage = false
let current = 0
let correcting: { token: number; path: string } | undefined
const applied = reactive({...defaultFilters})
const hasChanges = computed(() => form.q !== applied.q)
const boardNames = computed(() => Object.fromEntries(catalog.value.boards.map(b => [b.id,b.name])))

const chips = computed(() => {
  const labels = {
    boardId: boardNames.value[form.boardId] || '板块 ' + form.boardId, tag: '# ' + form.tag,
    q: '“' + applied.q + '”', quality: qualities[form.quality], source: form.source,
    authorId: '作者 ' + form.authorId, kind: kindName[form.kind as keyof typeof kindName],
  }
  return (Object.keys(labels) as (keyof typeof labels)[])
    .filter(key => applied[key]).map(key => ({ key, label: labels[key] || applied[key] }))
})
const shownTags = computed(() => {
  const tags = new Set(items.value.slice(0, 20).flatMap(item => item.tags))
  for (const tag of catalog.value.tags) tags.add(tag.name)
  return [...tags].slice(0, 12)
})
const emptyTitle = computed(() => {
  if (chips.value.length) return '没有找到匹配的帖子'
  if (library.value) return '知识库还没有收录帖子'
  if (form.entry === 'featured') return '本期还没有精选帖子'
  if (form.entry === 'following') return '关注的作者、标签和来源暂无更新'
  return '没有找到匹配的帖子'
})
function query(filters: Filters) {
  const params = Object.fromEntries(Object.entries(filters).filter(([,value]) => value !== ''))
  // Board pins apply to the main feed only, including bookmarked board filters.
  if (params.entry === 'latest' || params.entry === 'board') {
    params.entry = params.boardId ? 'board' : 'latest'
  }
  return params
}
async function catalogLoad() {
  catalogError.value = ''
  try {
    catalog.value = await apiRequest('/catalog')
  } catch (e) {
    catalogError.value = explain(e)
  }
}
function pageQuery(n: number, limit: number) {
  return { ...(n > 1 && {page:String(n)}), ...(limit !== sizes[0] && {limit:String(limit)}) }
}
function go(n: number, limit = size.value) {
  if (busy.value || hasChanges.value) return
  focusPage = true
  void router.push({ path:'/', query:{...query(applied), ...pageQuery(n, limit)} })
}
async function load() {
  const token = ++current
  const restore = position.url === route.fullPath && position.member === (session.memberId || '')
  items.value = []
  total.value = 0
  busy.value = true
  error.value = ''
  try {
    const params = new URLSearchParams({...query(applied), page:String(page.value), limit:String(size.value)})
    const result = await apiRequest<Schema['PostPage']>('/posts?' + params)
    if (current !== token) return
    total.value = result.total ?? result.items.length
    const last = Math.max(1, Math.ceil(total.value / size.value))
    if (page.value > last) {
      // The server already clamped this response to its last visible page.
      // Only normalize the URL. A second read could see a different snapshot.
      const target = {path:'/', query:{...query(applied), ...pageQuery(last, size.value)}}
      correcting = { token, path: router.resolve(target).fullPath }
      try {
        await router.replace(target)
      } finally {
        if (correcting?.token === token) correcting = undefined
      }
      if (token !== current) return
      page.value = last
    }
    items.value = result.items
    busy.value = false
    await nextTick()
    if (current !== token) return
    if (restore) {
      const link = document.getElementById(position.focus)
      if (link) {
        link.focus({preventScroll: true})
        window.scrollTo(0, position.scroll)
      } else results.value?.focus()
    } else if (focusPage) {
      results.value?.focus({preventScroll: true})
    }
    position.url = ''
    focusPage = false
  } catch (e) {
    if (current === token) error.value = explain(e)
  } finally {
    if (current === token) busy.value = false
  }
}

function apply(changes: Partial<Filters> = {}) {
  const filters = { ...form, ...changes, q: (changes.q ?? form.q).trim() }
  if (filters.entry === 'questions') filters.kind = filters.source = ''
  if (filters.entry === 'featured') {
    filters.sort = 'rank'
    filters.quality = ''
  } else if (filters.sort === 'rank') filters.sort = 'latest'
  const target = { path:'/', query:{...query(filters), ...pageQuery(1, size.value)} }
  if (router.resolve(target).fullPath === route.fullPath) {
    Object.assign(form, filters)
    void load()
  } else void router.push(target)
}
function clear() {
  apply({ ...defaultFilters, entry: library.value ? 'library' : 'latest' })
}
function toggle(key: 'tag' | 'boardId' | 'source', value: string) {
  apply({ [key]: form[key] === value ? '' : value })
}
const { undoIds, pendingId, filterError, setIgnored } = usePostFilters(() => {
  // Only refresh the current query. An old list must never navigate away from a detail page.
  if (route.name === 'home' && ['featured', 'following'].includes(applied.entry)) void load()
})
function switchEntry(entry: string) {
  const external = entry === 'external'
  apply({ entry: external ? 'latest' : entry, kind: external ? 'external' : '', source: '', sort: 'latest' })
}
watch(() => route.fullPath, path => {
  if (correcting?.token === current && correcting.path === path) return
  const next = {...defaultFilters}
  for (const key of Object.keys(next) as (keyof Filters)[]) {
    const value = route.query[key]
    if (typeof value === 'string') next[key] = value
  }
  if (route.name !== 'home') return
  if (next.entry === 'following' && !session.memberId) {
    void router.replace({ path: '/', query: { ...route.query, page:undefined, entry: 'latest' } })
    return
  }
  Object.assign(form, next)
  Object.assign(applied, next)
  const n = Number(route.query.page)
  page.value = Number.isInteger(n) && n > 0 && n <= 2147483647 ? n : 1
  size.value = sizes.find(v => String(v) === route.query.limit) ?? sizes[0]
  void load()
}, {immediate:true})
onBeforeRouteLeave(to => {
  if (to.name === 'post') {
    Object.assign(position, {url:route.fullPath, member:session.memberId || '', scroll:window.scrollY, focus:'post-' + to.params.postId})
  }
})
onBeforeUnmount(() => { ++current })
void catalogLoad()
</script>

<template>
  <main class="feed">
    <Teleport :to="searchHost || 'body'" :disabled="!searchHost">
      <SearchBox v-model="form.q" @search="apply()" />
    </Teleport>
    <div class="heading">
      <h1>{{ library ? '知识库' : form.entry === 'questions' ? '技术问答' : '社区' }}</h1>
      <button class="filter-trigger" @click="drawer?.open()" aria-haspopup="dialog">
        <svg width="16" height="16" viewBox="0 0 24 24" stroke="currentColor" fill="none" stroke-width="2" aria-hidden="true">
          <path d="M3 7h4m5 0h9M3 17h10m5 0h3"/><circle cx="9.5" cy="7" r="2.5"/><circle cx="15.5" cy="17" r="2.5"/>
        </svg>筛选
      </button>
    </div>
    <FeedFilters ref="drawer" :filters="form" :catalog="catalog" @apply="apply" />
    <p v-if="catalogError" class="error" role="alert">{{ catalogError }} <button @click="catalogLoad">重试目录</button></p>
    <div class="feed-grid">
      <section class="panel stream" aria-label="帖子列表">
        <div class="toolbar">
          <strong v-if="library">收录的帖子</strong>
          <nav v-else class="tabs" aria-label="阅读入口">
            <button v-for="[key, label] in entries" :key="key" :aria-pressed="activeTab===key"
              @click="switchEntry(key)">{{ label }}</button>
          </nav>
          <span v-if="form.entry === 'featured'" class="muted">按榜单排序</span>
          <select v-else aria-label="排序" :value="form.sort" @change="apply({sort: ($event.target as HTMLSelectElement).value})">
            <option value="latest">{{ library ? '最新收录' : '最新发布' }}</option>
            <option value="updated">最近更新</option>
          </select>
        </div>
        <div v-if="chips.length" class="chips">
          <button v-for="chip in chips" :key="chip.key" :aria-label="'移除筛选 ' + chip.label" @click="apply({[chip.key]: ''})">
            {{ chip.label }} <span aria-hidden="true">×</span>
          </button>
          <button class="plain" @click="clear">清除全部</button>
        </div>
        <div v-if="session.memberId && form.entry === 'featured'" aria-live="polite">
          <div v-for="id in undoIds" :key="id" class="chips">
            已从你的推荐中移除帖子 #{{ id }}
            <button type="button" class="plain undo" :disabled="!!pendingId" @click="setIgnored(id, false)">
              {{ pendingId === id ? '正在撤销…' : '撤销' }}
            </button>
          </div>
          <p v-if="filterError" class="chips error" role="alert">{{ filterError }}</p>
        </div>
        <ul ref="results" class="results" tabindex="-1" :aria-label="'帖子列表第 ' + page + ' 页'">
          <li v-for="item in items" :key="item.id">
            <RouterLink v-if="item.authorId" :to="'/members/' + item.authorId" tabindex="-1" aria-hidden="true">
              <Avatar :seed="item.authorId" />
            </RouterLink>
            <Avatar v-else :seed="item.source || item.id" />
            <div class="summary">
              <h2>
                <PostStatus :item="item" />
                <RouterLink :id="'post-'+item.id" :to="{ name:'post', params:{postId:item.id}, state:{fromPosts:true} }">{{ item.title }}</RouterLink>
              </h2>
              <div class="meta">
                <span class="kind" :class="item.kind">{{ kindName[item.kind] }}</span>
                <button v-if="boardNames[item.boardId]" class="plain board" @click="toggle('boardId', item.boardId)">
                  <i :style="{background: boardColor(item.boardId)}"></i>{{ boardNames[item.boardId] }}
                </button>
                <RouterLink v-if="item.authorId" :to="'/members/' + item.authorId">{{ item.authorName || '成员 ' + item.authorId }}</RouterLink>
                <span v-else>{{ item.authorName || '社区收录' }}</span>
                <button v-if="item.source" class="plain origin" @click="toggle('source', item.source)">{{ item.source }}</button>
                <time :datetime="item.publishedAt" :title="dateText(item.publishedAt)">{{ shortDate(item.publishedAt) }}</time>
              </div>
              <p v-if="item.excerpt" class="excerpt">{{ excerpt(item.excerpt) }}</p>
              <template v-if="form.entry === 'featured'">
                <p v-if="item.featureReason" class="reason">入选理由　{{ item.featureReason }}</p>
                <button v-if="session.memberId && !undoIds.includes(item.id)" class="plain ignore" type="button"
                  :disabled="!!pendingId" @click="setIgnored(item.id, true)">
                  {{ pendingId === item.id ? '正在移除…' : '不感兴趣' }}
                </button>
              </template>
              <div class="tags" v-if="item.tags.length">
                <button v-for="tag in item.tags" :key="tag" :aria-pressed="form.tag === tag" @click="toggle('tag', tag)"># {{ tag }}</button>
              </div>
            </div>
            <span v-if="item.positiveVotes != null" class="votes"><strong>{{ item.positiveVotes }}</strong>有价值</span>
          </li>
        </ul>
        <div class="message" aria-live="polite">
          <p v-if="busy" role="status">正在加载…</p>
          <p v-else-if="error" role="alert">{{ error }} <button @click="load()">重试</button></p>
          <button v-else-if="hasChanges" @click="apply()">应用新条件</button>
          <div v-else-if="!items.length" class="empty">
            <h2>{{ emptyTitle }}</h2>
            <button v-if="chips.length" @click="clear">清除筛选</button>
            <RouterLink v-else-if="library || form.entry !== 'latest'" to="/">浏览最新帖子 →</RouterLink>
          </div>
          <PageNav v-else-if="total > sizes[0] || size !== sizes[0]" label="帖子" :page="page" :size="size" :total="total"
            :sizes="sizes" @go="go" @resize="go(1, $event)" />
          <p v-else>已显示全部 {{ items.length }} 篇帖子</p>
        </div>
      </section>
      <aside class="sidebar" aria-label="快捷筛选">
        <section v-if="catalog.boards.length" class="panel side-card">
          <h2>板块 <button v-if="form.boardId" class="plain" @click="apply({boardId:''})">全部板块</button></h2>
          <button v-for="board in catalog.boards" :key="board.id" class="plain board" :aria-pressed="form.boardId===board.id"
            @click="toggle('boardId', board.id)">
            <i :style="{background: boardColor(board.id)}"></i>{{ board.name }}
          </button>
        </section>
        <section v-if="shownTags.length" class="panel side-card">
          <h2>标签 <button class="plain" @click="drawer?.open()">全部标签</button></h2>
          <div class="tags">
            <button v-for="tag in shownTags" :key="tag" :aria-pressed="form.tag===tag" @click="toggle('tag', tag)"># {{ tag }}</button>
          </div>
        </section>
        <section v-if="catalog.sources.length && form.entry !== 'questions' && (!form.kind || form.kind==='external')" class="panel side-card">
          <h2>内容源</h2>
          <div class="tags">
            <button v-for="source in catalog.sources" :key="source.id" :aria-pressed="form.source===source.name"
              @click="toggle('source', source.name)">{{ source.name }}</button>
          </div>
        </section>
      </aside>
    </div>
  </main>
</template>

<style scoped>
.reason { margin-top: 8px; color: var(--text); font-size: 14px }
.ignore { margin-top: 6px; color: var(--muted); font-size: 13px }
.undo { color: var(--blue) }
</style>
