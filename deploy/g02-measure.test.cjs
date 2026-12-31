const { test } = require('node:test')
const assert = require('node:assert/strict')
const { mkdtempSync, readFileSync, rmSync } = require('node:fs')
const { tmpdir } = require('node:os')
const { join } = require('node:path')
const { measurements, finishRound } = require('./g02-measure.cjs')

function fixture(t) {
  const dir = mkdtempSync(join(tmpdir(),'g02-'))
  t.after(()=>rmSync(dir,{recursive:true,force:true}))
  const path = join(dir,'events.csv')
  const samples = measurements(path)
  function rows() {
    const [header,...lines] = readFileSync(path,'utf8').trim().split('\n')
    return lines.map(line=>{
      const cells = line.split(',')
      return Object.fromEntries(header.split(',').map((key,i)=>[key,cells[i]]))
    })
  }
  function record(overrides={}) {
    return samples.measure({
      submit: async()=>({commentId:'42'}),
      event: ack=>'reply/'+ack.commentId,
      inbox: async()=>({items:[{eventKey:'reply/42'}],unread:1}),
      visible: async()=>true,
      foreground: async()=>true,
      ...overrides
    })
  }
  return {rows,record,verify:samples.verify}
}

test('a DOM timeout survives replay HTTP 503, including the successful active observation',async t=>{
  const {record,rows,verify} = fixture(t)
  let calls=0
  await record({
    visible: async()=>{
      assert.deepEqual(rows().map(row=>row.result),['pending','pending'])
      throw Object.assign(new Error('wait expired'),{name:'TimeoutError'})
    },
    submit: async()=>{
      if (++calls===1) return {commentId:'42'}
      throw Object.assign(new Error('unlogged response body'),{status:503})
    }
  })
  const [auto,active] = rows()
  assert.equal(auto.event,'reply/42')
  assert.equal(auto.submitted_utc,active.submitted_utc)
  assert.equal(auto.result,'timeout')
  assert.equal(auto.visible_utc,'')
  assert.equal(auto.ms,'')
  assert.ok(active.visible_utc)
  assert.equal(active.observation,'pass')
  assert.equal(active.result,'replay_failed')
  for (const row of rows()) assert.equal(row.replay,'http_503')
  assert.throws(verify,/reply\/42 auto/)
})

test('failed active and pre-replay reads do not discard the DOM time or the final unread count',async t=>{
  const {record,rows,verify} = fixture(t)
  let reads=0
  await record({inbox:async()=>{
    if (++reads<3) throw new Error('offline')
    return {items:[{eventKey:'reply/42'}],unread:2}
  }})
  const [auto,active] = rows()
  assert.ok(auto.visible_utc)
  assert.equal(auto.observation,'pass')
  assert.equal(active.result,'request_failed')
  assert.equal(active.unread_before,'')
  assert.equal(active.unread_after,'2')
  assert.equal(active.replay,'before_request_failed')
  assert.throws(verify,/reply\/42 active/)
})

test('one failed write waits for the other observations in the same round',async t=>{
  const {record,rows} = fixture(t)
  await assert.rejects(finishRound([
    Promise.reject(new Error('write failed')),record({visible:async()=>{
      await new Promise(resolve=>setImmediate(resolve))
      return true
    }})
  ]),/write failed/)
  assert.deepEqual(rows().map(row=>row.result),['pass','pass'])
})

test('replay changes and duplicate sample IDs cannot pass',async t=>{
  const {record,rows,verify} = fixture(t)
  let calls=0
  await record({inbox:async()=>({items:[{eventKey:'reply/42'}],unread:++calls})})
  assert.equal(rows()[0].replay,'unread_changed')
  await assert.rejects(record(),/duplicate sample/)
  assert.equal(rows().length,2)
  assert.throws(verify,/reply\/42 replay/)
})
