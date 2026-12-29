import { defineStore } from 'pinia'
import { computed, ref } from 'vue'
import { ApiError, apiRequest, explain, onSessionInvalid, setCsrfToken, type Schema } from './api/client'

export const useSession = defineStore('session', () => {
  const memberId = ref<string>()
  const unread = ref(0)
  const roles = ref<string[]>([])
  const grantedBoards = ref<string[]>([])
  const staff = computed(() => roles.value.includes('admin') || roles.value.includes('moderator'))
  function canModerate(boardId: string) {
    return roles.value.includes('admin') ||
      (roles.value.includes('moderator') && grantedBoards.value.includes(boardId))
  }
  const ready = ref(false)
  const suspended = ref(false)
  const notice = ref('')
  const failure = ref('')
  let generation = 0
  let timer: ReturnType<typeof setTimeout> | undefined
  let pending: Promise<void> | undefined

  function accept(value?: Schema['Session']) {
    suspended.value = false
    clearTimeout(timer)
    setCsrfToken(value?.csrfToken || null)
    if (memberId.value !== value?.memberId) unread.value = 0
    memberId.value = value?.memberId
    roles.value = value?.roles ?? []
    grantedBoards.value = value?.grantedBoards ?? []
    ready.value = !!value?.csrfToken
    if (value?.expiresAt) {
      const delay = Math.max(1000, Date.parse(value.expiresAt) - Date.now())
      timer = setTimeout(() => void restore(), Math.min(delay, 2147483647))
    }
  }

  function restore() {
    if (pending) return pending
    const current = ++generation
    failure.value = ''
    pending = apiRequest<Schema['Session']>('/session').then(value => {
      if (generation !== current) return
      if (!value.csrfToken) throw new Error()
      if (memberId.value && !value.memberId) notice.value = '会话已过期，请重新登录。'
      accept(value)
    }).catch(e => {
      if (generation !== current) return
      // Keep this account's keyed view mounted only while identity is uncertain.
      if (memberId.value && !(e instanceof ApiError && [401, 403].includes(e.status))) {
        clearTimeout(timer)
        setCsrfToken(null, true)
        suspended.value = true
        ready.value = false
      } else accept()
      failure.value = explain(e)
    }).finally(() => { pending = undefined })
    return pending
  }

  onSessionInvalid(expired => {
    if (expired) {
      accept()
      notice.value = '会话已过期，请重新登录。'
    }
    void restore()
  })

  async function authenticate(register: boolean, credentials: Schema['Credentials']) {
    if (!ready.value || pending) await restore()
    if (!ready.value) throw new Error()
    const options = { method: 'POST', body: JSON.stringify(credentials) }
    if (register) {
      await apiRequest('/members', options)
      notice.value = '注册成功，请使用新账号登录。'
    } else {
      const value = await apiRequest<Schema['Session']>('/session', options)
      if (!value.memberId || !value.csrfToken) throw new Error()
      ++generation
      accept(value)
      notice.value = ''
    }
  }

  async function logout() {
    await apiRequest('/session', {method: 'DELETE'})
    ++generation
    accept()
    notice.value = '已退出登录，当前为游客。'
    await pending
    await restore()
  }

  return { staff, roles, grantedBoards, canModerate, memberId, unread, ready, suspended, notice, failure, restore, authenticate, logout }
})
