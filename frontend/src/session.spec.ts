import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { apiRequest, getCsrfToken, setCsrfToken, writeOptions } from './api/client'
import { useSession } from './session'

const mock = vi.fn()
const guest = {csrfToken: 'visitor'}
const member = {csrfToken: 'rotated', memberId: '9007199254740993'}
function respond(data: unknown, status = 200) {
  mock.mockResolvedValueOnce(new Response(status === 204 ? null : JSON.stringify(data), {status}))
}
beforeEach(() => {
  setActivePinia(createPinia())
  mock.mockReset()
  setCsrfToken(null)
  vi.stubGlobal('fetch', mock)
})
afterEach(() => { vi.unstubAllGlobals() })

it('initializes before writing, rotates CSRF, retains idempotency keys and restores guest after logout', async () => {
  const store = useSession()
  respond(guest)
  respond({memberId: member.memberId}, 201)
  respond(member)
  respond({draftId: '1'}, 201)
  respond(null, 204)
  respond(guest)
  const credentials = {login: 'tester', password: 'example'}
  await store.authenticate(true, credentials)
  expect(store.memberId).toBeUndefined()
  await store.authenticate(false, credentials)
  expect(store.memberId).toBe(member.memberId)
  await apiRequest('/drafts', writeOptions('POST', {kind:'article'}, 'repeat'))
  await store.logout()
  expect(store.memberId).toBeUndefined()
  expect(getCsrfToken()).toBe('visitor')
  expect(mock.mock.calls.map(([path,opt]) => [path,opt.method || 'GET',opt.headers.get('X-CSRF-Token')])).toEqual([
    ['/api/v1/session','GET',null],['/api/v1/members','POST','visitor'],
    ['/api/v1/session','POST','visitor'],['/api/v1/drafts','POST','rotated'],
    ['/api/v1/session','DELETE','rotated'],['/api/v1/session','GET',null],
  ])
  expect(mock.mock.calls[3][1].headers.get('Idempotency-Key')).toBe('repeat')
})

it('restores a member and removes it on expiry', async () => {
  const store = useSession()
  respond(member)
  await Promise.all([store.restore(),store.restore()])
  expect(mock).toHaveBeenCalledOnce()
  expect(store.memberId).toBe(member.memberId)
  respond({code:'SESSION_EXPIRED', message:'过期'},401)
  respond(guest)
  await expect(apiRequest('/drafts')).rejects.toThrow('过期')
  expect(store.memberId).toBeUndefined()
  await store.restore()
  expect(store.notice).toContain('重新登录')
})

it.each([401,403,409,422])('reports %i without signing in or replaying a write', async status => {
  const store = useSession()
  respond(guest)
  respond({code:status===401?'INVALID_CREDENTIALS':'INVALID_INPUT',message:'操作失败'},status)
  if (status === 403) respond(guest)
  await expect(store.authenticate(status === 409,{login:'alice',password:'example'})).rejects.toThrow('操作失败')
  expect(store.memberId).toBeUndefined()
  expect(mock.mock.calls.filter(([,opts])=>opts.method==='POST')).toHaveLength(1)
})

it('pauses writes on a transient outage and drops the retained identity on denial', async () => {
  const store = useSession()
  respond(member)
  await store.restore()
  respond({},503)
  await store.restore()
  expect(store.suspended).toBe(true)
  expect(store.ready).toBe(false)
  expect(getCsrfToken()).toBeNull()
  await expect(apiRequest('/drafts', {method:'POST'})).rejects.toThrow()
  expect(mock).toHaveBeenCalledTimes(2)
  respond({},403)
  await store.restore()
  expect(store.suspended).toBe(false)
  expect(store.memberId).toBeUndefined()
})
