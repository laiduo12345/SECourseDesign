// Run only against a disposable local Compose project.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const { randomUUID } = require('node:crypto')
const { execFileSync } = require('node:child_process')
const origin = 'https://localhost'
const compose = (...args) => execFileSync('docker', ['compose', ...args], { stdio: 'inherit' })
const payload = '<script>window.ran=1</script><img src=x onerror="window.ran=1">'

async function member(browser) {
  const page = await browser.newPage({ ignoreHTTPSErrors: true, viewport: {width: 1220, height: 960} })
  page.setDefaultTimeout(12000)
  const login = 'qa' + randomUUID().slice(0, 8)
  const password = randomUUID()
  await page.goto(origin + '/register')
  for (const target of ['/login', '/']) {
    await page.locator('form input').first().fill(login)
    await page.locator('input[type=password]').fill(password)
    await page.locator('form button').click()
    await page.waitForURL(origin + target)
  }
  await page.getByRole('button', {name:'账号菜单'}).waitFor()
  return page
}

async function write(page, path, body, key = randomUUID(), headers = {}) {
  const api = origin + '/api/v1'
  const session = await (await page.request.get(api + '/session')).json()
  const response = await page.request.post(api + path, {
    headers: { Origin: origin, 'X-CSRF-Token': session.csrfToken, 'Idempotency-Key': key, ...headers },
    data: body
  })
  assert(response.ok(), path + ' ' + response.status())
  return response.json()
}

async function verify(browser) {
  const anonymous = await browser.newPage({ignoreHTTPSErrors:true})
  const session = await (await anonymous.request.get(origin + '/api/v1/session')).json()
  assert(session.csrfToken && !session.memberId)
  await anonymous.close()
  const owner = await member(browser)
  const a = await member(browser)
  const b = await member(browser)
  const { draftId, version } = await write(owner, '/drafts', {
    kind: 'question', boardId: '1', title: '如何避免重复发布？',
    bodyMarkdown: '网络超时时，客户端会再次发送请求。怎样避免生成两条记录？'
  })
  const { postId } = await write(owner, '/drafts/' + draftId + '/publication', undefined, randomUUID(), {
    'X-Draft-Version': String(version)
  })
  const path = '/posts/' + postId
  async function twice(page, endpoint, data) {
    const key = randomUUID()
    const first = await write(page, path + endpoint, data, key)
    assert.deepEqual(await write(page, path + endpoint, data, key), first)
    return first
  }
  const { commentId } = await twice(a, '/comments', {body: '重试时会保留请求键吗？'})
  await write(owner, path + '/comments', {parentId: commentId, body: '会。以下样本应按文本显示：' + payload})
  await twice(a, '/answers', {body: '同一次操作重用请求键，服务端返回已保存的回执。'})
  await twice(b, '/answers', {body: '建立唯一约束，并把业务写入和回执保存放进同一事务。'})
  const discussion = owner.locator('section[aria-label="讨论"]')
  const rows = discussion.locator('#comments article')
  const answers = discussion.locator('#answers article')
  await owner.goto(origin + path)
  await owner.reload()
  await answers.nth(1).waitFor()
  assert.equal(await rows.count(), 2)
  assert.equal(await answers.count(), 2)
  assert((await rows.nth(1).innerText()).includes(payload))
  assert((await rows.nth(1).boundingBox()).x > (await rows.first().boundingBox()).x)
  assert.equal(await discussion.locator('script,img').count(), 0)
  assert.equal(await owner.evaluate(() => window.ran), undefined)
  assert.equal(await discussion.getByText('采纳此答案').count(), 2)
  for (const index of [0, 1]) {
    const row = answers.nth(index)
    assert.match(await row.innerText(), new RegExp('答案 ' + (index + 1)))
    await row.getByText('采纳此答案').click()
    await row.locator('mark').waitFor()
    assert.equal(await discussion.locator('mark').count(), 1)
    if (index === 0) await owner.screenshot({path:'first-answer.png', fullPage:true})
  }
  await owner.screenshot({path:'discussion.png', fullPage:true})
  console.log('PASS registration, login, refresh, tree, escaping, replay, adoption and switch')
  if (process.argv.includes('--recreate')) {
    assert.equal(process.env.COMPOSE_PROJECT_NAME, 'devforum2453356i1')
    compose('stop', 'api')
    try {
      const failed = await owner.request.get(origin + '/api/v1/session', {timeout: 10000})
      assert.equal(failed.status(), 503)
      assert.equal((await failed.json()).code, 'UNAVAILABLE')
    } finally {
      compose('up', '-d', '--force-recreate', '--wait', 'api', 'web')
    }
    console.log('PASS API offline returns JSON 503')
  }
  await owner.reload()
  await answers.nth(1).locator('mark').waitFor()
  assert.equal(await discussion.locator('mark').count(), 1)
  const missing = await owner.request.get(origin + '/api/v1/missing')
  assert.equal(missing.status(), 404)
  assert.match(missing.headers()['content-type'], /json/)
  await owner.getByRole('button', {name:'账号菜单'}).click()
  await owner.getByText('退出', {exact:true}).click()
  await owner.getByText('登录', {exact:true}).waitFor()
  assert(!(await (await owner.request.get(origin + '/api/v1/session')).json()).memberId)
  console.log('PASS persisted answer, JSON 404, logout')
}

async function main() {
  const browser = await chromium.launch({channel: process.env.BROWSER_CHANNEL})
  try { await verify(browser) } finally { await browser.close() }
}
main().catch(error => { console.error(error.message.split('\n')[0], error.stack.split('\n').find(s => s.includes('smoke.cjs:'))); process.exitCode = 1 })
