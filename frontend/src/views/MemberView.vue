<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ApiError, apiRequest, explain, writeOptions, type Schema } from '../api/client'
import { dateText, excerpt, kindName } from '../posts'
import Avatar from '../components/Avatar.vue'
import { useSession } from '../session'

const props = defineProps<{ memberId: string }>()
const session = useSession()
const mine = computed(() => session.memberId === props.memberId)
const profile = ref<Schema['Profile']>()
const profileLoading = ref(false)
const profileError = ref('')
const items = ref<Schema['PostSummary'][]>([])
const cursor = ref('')
const worksLoading = ref(false)
const worksError = ref('')
const form = ref<Schema['ProfileInput']>()
const errors = ref<Partial<Record<'nickname' | 'avatarUrl', string>>>({})
const saving = ref(false)
const saveError = ref('')
const notice = ref('')
let pageVersion = 0
let failedAppend = false
let pending: { payload: string; key: string } | undefined

function isWebUrl(value: string) {
  try {
    return ['http:', 'https:'].includes(new URL(value).protocol)
  } catch {
    return false
  }
}

const avatar = computed(() => {
  const value = profile.value?.profile.avatarUrl
  return value && isWebUrl(value) ? value : undefined
})

async function loadProfile() {
  const version = pageVersion
  profileLoading.value = true
  profileError.value = ''
  try {
    const value = await apiRequest<Schema['Profile']>('/members/' + props.memberId)
    if (version === pageVersion) profile.value = value
  } catch (e) {
    if (version === pageVersion) profileError.value = explain(e)
  } finally {
    if (version === pageVersion) profileLoading.value = false
  }
}

async function loadWorks(append = false) {
  if (worksLoading.value) return
  const version = pageVersion
  const query = new URLSearchParams({ authorId: props.memberId, entry: 'latest' })
  if (append && cursor.value) query.set('cursor', cursor.value)
  worksLoading.value = true
  worksError.value = ''
  failedAppend = append
  try {
    const page = await apiRequest<Schema['PostPage']>('/posts?' + query)
    if (version !== pageVersion) return
    items.value = append
      ? [...items.value, ...page.items.filter(item => !items.value.some(existing => existing.id === item.id))]
      : page.items
    cursor.value = page.nextCursor ?? ''
  } catch (e) {
    if (version === pageVersion) worksError.value = explain(e)
  } finally {
    if (version === pageVersion) worksLoading.value = false
  }
}

watch(() => props.memberId, async () => {
  const version = ++pageVersion
  profile.value = undefined
  form.value = undefined
  pending = undefined
  saving.value = false
  saveError.value = ''
  notice.value = ''
  items.value = []
  cursor.value = ''
  worksLoading.value = false
  worksError.value = ''
  await loadProfile()
  if (version === pageVersion && profile.value) await loadWorks()
}, { immediate: true })

function startEdit() {
  if (!mine.value || !profile.value) return
  form.value = { ...profile.value.profile }
  errors.value = {}
  saveError.value = ''
  notice.value = ''
  pending = undefined
}

async function save() {
  if (!mine.value || !form.value || saving.value) return
  errors.value = {}
  saveError.value = ''
  const data = {
    nickname: form.value.nickname.trim(),
    avatarUrl: form.value.avatarUrl?.trim() || undefined,
    bio: form.value.bio?.trim() || undefined,
    techStack: form.value.techStack?.trim() || undefined,
  }
  if (!data.nickname) errors.value.nickname = '请输入昵称。'
  if (data.avatarUrl && !isWebUrl(data.avatarUrl)) errors.value.avatarUrl = '请输入 HTTP 或 HTTPS 地址。'
  const first = Object.keys(errors.value)[0]
  if (first) {
    await nextTick()
    document.getElementById('profile-' + first)?.focus()
    return
  }
  const version = pageVersion
  const payload = JSON.stringify(data)
  if (pending?.payload !== payload) pending = { payload, key: crypto.randomUUID() }
  saving.value = true
  try {
    const updated = await apiRequest<Schema['Profile']>('/me/profile', writeOptions('PUT', data, pending.key))
    if (version !== pageVersion || !mine.value) return
    profile.value = updated
    form.value = undefined
    pending = undefined
    notice.value = '个人资料已保存。'
  } catch (e) {
    if (version !== pageVersion) return
    if (e instanceof ApiError && e.status === 422) {
      saveError.value = '资料格式不符合要求，请检查昵称和头像地址。'
    } else saveError.value = explain(e)
  } finally {
    if (version === pageVersion) saving.value = false
  }
}
</script>

<template>
  <main class="panel composer member-page">
    <RouterLink to="/">← 返回讨论</RouterLink>
    <p v-if="profileLoading" role="status">正在加载成员资料…</p>
    <p v-else-if="profileError" role="alert" class="error">
      {{ profileError }}
      <button type="button" @click="async () => { await loadProfile(); if (profile) await loadWorks() }">重试</button>
    </p>
    <template v-else-if="profile">
      <header class="profile-heading">
        <img v-if="avatar" :src="avatar" alt="" width="64" height="64" referrerpolicy="no-referrer" />
        <Avatar v-else :seed="memberId" :size="60" />
        <div>
          <h1>{{ profile.profile.nickname }}</h1>
          <p class="muted">{{ profile.publicCount }} 项公开贡献</p>
        </div>
        <button v-if="mine && !form" type="button" @click="startEdit">编辑资料</button>
      </header>
      <p v-if="profile.profile.bio" class="profile-bio">{{ profile.profile.bio }}</p>
      <p v-if="profile.profile.techStack"><strong>技术栈</strong> {{ profile.profile.techStack }}</p>
      <p v-if="notice" role="status">{{ notice }}</p>
      <form v-if="mine && form" class="profile-form" novalidate @submit.prevent="save">
        <label>
          昵称
          <input id="profile-nickname" v-model="form.nickname" :disabled="saving" required
            :aria-invalid="!!errors.nickname" :aria-describedby="errors.nickname ? 'profile-nickname-error' : undefined" />
          <span v-if="errors.nickname" id="profile-nickname-error" role="alert" class="error">{{ errors.nickname }}</span>
        </label>
        <label>
          头像地址
          <input id="profile-avatarUrl" v-model="form.avatarUrl" type="url" :disabled="saving"
            :aria-invalid="!!errors.avatarUrl" :aria-describedby="errors.avatarUrl ? 'profile-avatar-error' : undefined" />
          <span v-if="errors.avatarUrl" id="profile-avatar-error" role="alert" class="error">{{ errors.avatarUrl }}</span>
        </label>
        <label>简介<textarea v-model="form.bio" rows="4" :disabled="saving"></textarea></label>
        <label>技术栈<input v-model="form.techStack" :disabled="saving" /></label>
        <p v-if="saveError" role="alert" class="error">{{ saveError }}</p>
        <div class="profile-actions">
          <button type="submit" class="primary" :disabled="saving">{{ saving ? '正在保存…' : '保存资料' }}</button>
          <button type="button" :disabled="saving" @click="form = undefined">取消</button>
        </div>
      </form>
      <section class="profile-works" aria-labelledby="member-works-title">
        <h2 id="member-works-title">公开贡献</h2>
        <p v-if="worksLoading" role="status">正在加载公开作品…</p>
        <p v-if="worksError" role="alert" class="error">
          {{ worksError }} <button type="button" @click="loadWorks(failedAppend)">重试</button>
        </p>
        <p v-if="!worksLoading && !worksError && !items.length" class="muted">暂无公开贡献。</p>
        <ul v-if="items.length">
          <li v-for="item in items" :key="item.id">
            <RouterLink :to="{ name: 'post', params: { postId: item.id } }">{{ item.title }}</RouterLink>
            <p class="muted">{{ kindName[item.kind] }} · {{ dateText(item.publishedAt) }}</p>
            <p v-if="item.excerpt" class="excerpt">{{ excerpt(item.excerpt) }}</p>
          </li>
        </ul>
        <button v-if="cursor" type="button" :disabled="worksLoading" @click="loadWorks(true)">加载更多</button>
      </section>
    </template>
  </main>
</template>

<style scoped>
.member-page { overflow-wrap: anywhere }
.profile-heading { display: flex; align-items: center; flex-wrap: wrap; gap: 12px; margin-block: 24px 18px }
.profile-heading h1, .profile-heading p { margin: 0 }
.profile-heading img { border-radius: 50%; object-fit: cover }
.profile-heading button { margin-inline-start: auto }
.profile-bio { white-space: pre-wrap }
.profile-form, .profile-works { border-top: 1px solid var(--line); margin-top: 24px; padding-top: 16px }
.profile-actions { display: flex; flex-wrap: wrap; gap: 10px }
.profile-works ul { list-style: none; padding: 0 }
.profile-works li { border-top: 1px solid var(--line); padding: 12px 0 }
.profile-works li p { margin: 4px 0 0 }
.profile-works li > a { color: var(--ink); font-weight: 600; font-size: 17px }
.profile-works .muted { font-size: 13px }
</style>
