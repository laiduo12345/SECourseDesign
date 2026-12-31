// Run only against a disposable local Compose project.
const { chromium } = require('playwright')
const assert = require('node:assert/strict')
const { randomUUID } = require('node:crypto')
const { execFileSync } = require('node:child_process')
const origin = 'https://localhost'
const compose = (...args) => execFileSync('docker', ['compose', ...args], { stdio: 'inherit' })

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

const fs = require('node:fs')
const api = origin + '/api/v1'
const get = async (page,path) => {
  const res=await page.request.get(api+path)
  assert.equal(res.status(),200,path)
  return res.json()
}
async function write(page,path,data,key=randomUUID(),status) {
  const token=(await get(page,'/session')).csrfToken
  const res=await page.request.fetch(api+path,{
    method:path.endsWith('/adoption')?'PUT':'POST',
    headers:{...(path.endsWith('/publication')?{'X-Draft-Version':'1'}:{}),Origin:origin,'X-CSRF-Token':token,'Idempotency-Key':key},data
  })
  if(status) assert.equal(res.status(),status)
  else assert(res.ok(),path+' '+res.status())
  return res.json()
}

const csv='notifications.csv'
const iso=t=>new Date(t).toISOString()
async function measure(actor,path,data,receiver,event) {
  const key=randomUUID()
  const ack=await write(actor,path,data,key)
  const start=Date.now()
  const id=event(ack)
  const visible=receiver.locator('[data-event="'+id+'"]').waitFor({state:'visible',timeout:12000})
    .then(()=>Date.now(),()=>null)
  const inbox=()=>get(receiver,'/inbox?limit=100')
  const first=await inbox()
  const active=Date.now()
  const end=await visible
  const before=await inbox()
  const replay=await write(actor,path,data,key)
  const after=await inbox()
  const count=box=>box.items.filter(x=>x.eventKey===id).length
  const stable=JSON.stringify(ack)===JSON.stringify(replay) && count(before)===1 &&
    count(after)===1 && before.unread===after.unread
  const foreground=await receiver.evaluate(()=>!document.hidden)
  for(const [mode,t] of [['auto',end],['active',count(first)===1?active:null]]) {
    const result=!t?'not_visible':!foreground?'background':!stable?'replay_failed':t-start>10000?'timeout':'pass'
    fs.appendFileSync(csv,[mode,id,iso(start),t?iso(t):'',t?t-start:'',before.unread,after.unread,result].join(',')+'\n')
    if(result!=='pass') process.exitCode=1
  }
}
async function run(browser) {
  assert.equal(process.env.COMPOSE_PROJECT_NAME,'devforum2453356g02')
  console.log(browser.version())
  const [owner,a,b,mod]=await Promise.all(Array.from({length:4},()=>member(browser)))
  const mid=(await get(mod,'/session')).memberId
  assert(/^[1-9][0-9]*$/.test(mid))
  compose('exec','-T','db','psql','-U','postgres','devforum','-v','ON_ERROR_STOP=1','-c',
    "INSERT INTO member_roles VALUES ("+mid+",'moderator'); INSERT INTO board_grants VALUES ("+mid+",1)")
  const {draftId}=await write(owner,'/drafts',{kind:'question',boardId:'1',title:'怎样排查请求超时？',bodyMarkdown:'测试网络请求的重试与延迟。'})
  const {postId}=await write(owner,'/drafts/'+draftId+'/publication')
  const post='/posts/'+postId
  const adopt='/questions/'+postId+'/adoption'
  for(const page of [a,b]) await write(page,post+'/answers',{body:'建议检查连接超时 '+randomUUID()})
  await write(mod,adopt,{answerNo:1},randomUUID(),403)
  for(const page of [owner,a,b]) {
    await page.goto(origin+'/inbox')
    await page.getByRole('heading',{name:/收件箱/}).first().waitFor()
  }
  fs.writeFileSync(csv,'mode,event,submitted_utc,visible_utc,ms,unread_before,unread_after,result\n',{flag:'wx'})
  const detail=await browser.newPage({ignoreHTTPSErrors:true})
  for(let i=0;i<10;i++){
    const reporter=i%2?a:b
    const {reportId}=await write(reporter,'/reports',{postId,category:'其他',description:'复核样本 '+i})
    const chosen=i%2?b:a
    await Promise.all([
      measure(a,post+'/comments',{body:'追问 '+i},owner,x=>'reply/'+x.commentId),
      measure(owner,adopt,{answerNo:i%2+1},chosen,x=>'adoption/'+x.adoptionId),
      measure(mod,'/reports/'+reportId+'/closure',{action:'dismiss',reason:'样本核实无违规'},reporter,()=> 'closed/'+reportId)
    ])
    const rows=(await get(owner,post+'/answers')).items.filter(x=>x.adopted)
    assert.deepEqual(rows.map(x=>x.answerNo),[i%2+1])
    await detail.goto(origin+post)
    await detail.locator('#answer-'+(i%2+1)+' mark').waitFor({timeout:10000})
    assert.equal(await detail.locator('#answers article mark').count(),1)
    console.log('round',i+1,'single mark on answer',i%2+1)
  }
  for(const page of [a,b])assert.equal((await get(page,'/inbox?limit=100')).items.filter(x=>x.kind==='adoption').length,5)
}
;(async()=>{
  const browser=await chromium.launch({channel:process.env.BROWSER_CHANNEL})
  try {await run(browser)} finally {await browser.close()}
})().catch(e=>{console.error(e.message.split('\n')[0],e.stack.split('\n').find(l=>l.includes('g02.cjs:')));process.exitCode=1})
