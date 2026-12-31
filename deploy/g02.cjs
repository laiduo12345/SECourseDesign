// Run only against a disposable local Compose project.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const { randomUUID } = require('node:crypto')
const { execFileSync } = require('node:child_process')
const origin = 'https://localhost'
const { measurements, finishRound } = require('./g02-measure.cjs')
const sql = query => execFileSync('docker', [
  'compose','exec','-T','db','psql','-XAt','-U','postgres','devforum','-v','ON_ERROR_STOP=1','-c',query
],{encoding:'utf8'}).trim()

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
  await page.getByRole('button',{name:'账号菜单'}).waitFor()
  return page
}

function checkStatus(res,expected) {
  if (expected ? res.status()!==expected : !res.ok()) {
    throw Object.assign(new Error('HTTP '+res.status()),{status:res.status()})
  }
}
const api = origin + '/api/v1'
const get = async (page,path) => {
  const res=await page.request.get(api+path)
  checkStatus(res,200)
  return res.json()
}
async function write(page,path,data,key=randomUUID(),status) {
  const token=(await get(page,'/session')).csrfToken
  const res=await page.request.fetch(api+path,{
    method:path.endsWith('/adoption') || path.endsWith('/handling') ? 'PUT' : 'POST',
    headers:{...(path.endsWith('/publication')?{'X-Draft-Version':'1'}:{}),Origin:origin,'X-CSRF-Token':token,'Idempotency-Key':key},data
  })
  checkStatus(res,status)
  return res.json()
}

async function checkThirdParty({owner,a,b,mod,post,postId,adopt,chosenEvents}) {
  assert(/^[1-9][0-9]*$/.test(postId))
  async function snapshot() {
    const answers = (await get(owner,post+'/answers')).items
    const boxes = await Promise.all([a,b].map(page=>get(page,'/inbox?limit=100')))
    const counts = JSON.parse(sql(`SELECT json_build_array(
      (SELECT count(*) FROM adoptions WHERE question_id=${postId}),
      (SELECT count(*) FROM adoption_requests WHERE question_id=${postId}),
      (SELECT count(*) FROM notification_events WHERE kind='adoption'
        AND object_key IN (SELECT id::text FROM adoptions WHERE question_id=${postId})))`))
    return {
      selected: answers.filter(x=>x.adopted).map(x=>x.answerNo),
      counts,
      unread: boxes.map(box=>box.unread),
      events: boxes.map(box=>box.items.filter(x=>x.kind==='adoption').map(x=>x.eventKey))
    }
  }
  const before = await snapshot()
  assert.deepEqual(before.selected,[2])
  assert.deepEqual(before.counts,[2,2,2])
  assert.deepEqual(before.events,chosenEvents.map(id=>[id]))
  await write(mod,adopt,{answerNo:1},randomUUID(),403)
  assert.deepEqual(await snapshot(),before)
  console.log('AT-05 after A then B: third party 403, unchanged',JSON.stringify(before))
}

async function run(browser) {
  assert.equal(process.env.COMPOSE_PROJECT_NAME,'devforum2453356g02')
  const samples = measurements('notifications.csv')
  function measure(actor,path,data,receiver,event) {
    const key = randomUUID()
    return samples.measure({
      submit: ()=>write(actor,path,data,key),
      event,
      inbox: ()=>get(receiver,'/inbox?limit=100'),
      visible: async id=>{
        await receiver.locator('[data-event="'+id+'"]').waitFor({state:'visible',timeout:12000})
        return true
      },
      foreground: ()=>receiver.evaluate(()=>!document.hidden)
    })
  }
  console.log(browser.version())
  const [owner,a,b,mod]=await Promise.all(Array.from({length:4},()=>member(browser)))
  const mid=(await get(mod,'/session')).memberId
  assert(/^[1-9][0-9]*$/.test(mid))
  sql("INSERT INTO member_roles VALUES ("+mid+",'moderator'); INSERT INTO board_grants VALUES ("+mid+",1)")
  const {draftId}=await write(owner,'/drafts',{kind:'question',boardId:'1',title:'怎样排查请求超时？',bodyMarkdown:'测试网络请求的重试与延迟。'})
  const {postId}=await write(owner,'/drafts/'+draftId+'/publication')
  const post='/posts/'+postId
  const adopt='/questions/'+postId+'/adoption'
  for(const page of [a,b]) await write(page,post+'/answers',{body:'建议检查连接超时 '+randomUUID()})
  const chosenEvents=[]
  for(const page of [owner,a,b]) {
    await page.goto(origin+'/inbox')
    await page.getByRole('heading',{name:/收件箱/}).first().waitFor()
  }
  const detail=await browser.newPage({ignoreHTTPSErrors:true})
  for(let i=0;i<10;i++){
    const reporter=i%2?a:b
    const {reportId}=await write(reporter,'/reports',{postId,category:'其他',description:'复核样本 '+i})
    // Alternate direct closure with the K09 verification path. Only closure starts the timer.
    if (i%2) {
      const verified = await write(mod,'/reports/'+reportId+'/handling',{action:'verify'})
      assert.equal(verified.status,'verifying')
      assert.equal(verified.handlerId,mid)
    }
    const chosen=i%2?b:a
    const [,adoptionEvent]=await finishRound([
      measure(a,post+'/comments',{body:'追问 '+i},owner,x=>'reply/'+x.commentId),
      measure(owner,adopt,{answerNo:i%2+1},chosen,x=>'adoption/'+x.adoptionId),
      measure(mod,'/reports/'+reportId+'/closure',{action:'dismiss',reason:'样本核实无违规'},reporter,()=> 'closed/'+reportId)
    ])
    chosenEvents.push(adoptionEvent)
    if(i===1) await checkThirdParty({owner,a,b,mod,post,postId,adopt,chosenEvents})
    const rows=(await get(owner,post+'/answers')).items.filter(x=>x.adopted)
    assert.deepEqual(rows.map(x=>x.answerNo),[i%2+1])
    await detail.goto(origin+post)
    await detail.locator('#answer-'+(i%2+1)+' mark').waitFor({timeout:10000})
    assert.equal(await detail.locator('#answers article mark').count(),1)
    console.log('round',i+1,'single mark on answer',i%2+1)
  }
  for(const [index,page] of [a,b].entries()) {
    const box = await get(page,'/inbox?limit=100')
    const received = box.items.filter(x=>x.kind==='adoption').map(x=>x.eventKey)
    assert.deepEqual(received.sort(),chosenEvents.filter((_,i)=>i%2===index).sort())
  }
  samples.verify()
  console.log('QT-06 passed: 30 unique events, 60 observations, 30 replays')
}
;(async()=>{
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL})
  try {await run(browser)} finally {await browser.close()}
})().catch(e=>{
  console.error(e.message.split('\n')[0],e.stack.split('\n').find(l=>l.includes('g02.cjs:')))
  process.exitCode=1
})
