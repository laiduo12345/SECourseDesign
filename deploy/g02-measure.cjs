const assert = require('node:assert/strict')
const fs = require('node:fs')
const { isDeepStrictEqual } = require('node:util')

const header = 'mode,event,submitted_utc,visible_utc,ms,unread_before,unread_after,result,observation,replay\n'
const iso = t => new Date(t).toISOString()
const count = (box,id) => box.items.filter(item=>item.eventKey===id).length

// Only persist controlled codes. Request errors may include headers or other private data.
function failure(error) {
  if (Number.isInteger(error?.status)) return 'http_'+error.status
  return error?.name==='TimeoutError' ? 'timeout' : 'request_failed'
}

function measurements(file) {
  fs.writeFileSync(file,header,{flag:'wx'})
  const events = new Map()

  // Snapshot all 60 rows synchronously so concurrent events cannot overwrite each other.
  function save() {
    let csv = header
    for (const [id,entry] of events) {
      const {start,before,after,replay} = entry
      for (const mode of ['auto','active']) {
        const {end,observation} = entry[mode]
        const result = observation==='pass' && replay!=='pass'
          ? (replay==='pending' ? 'pending' : 'replay_failed') : observation
        csv += [mode,id,iso(start),end==null?'':iso(end),end==null?'':end-start,
          before,after,result,observation,replay].join(',')+'\n'
      }
    }
    fs.writeFileSync(file,csv)
  }

  async function measure({submit,event,inbox,visible,foreground}) {
    const ack = await submit()
    const start = Date.now()
    const id = event(ack)
    assert.match(id,/^(reply|adoption|closed)\/[1-9]\d*$/)
    assert(!events.has(id),'duplicate sample '+id)
    const entry = {start,auto:{observation:'pending'},active:{observation:'pending'},replay:'pending'}
    events.set(id,entry)
    save()

    async function observe(mode) {
      const row = entry[mode]
      try {
        const found = mode==='auto' ? await visible(id) : count(await inbox(),id)===1
        if (!found) row.observation = 'not_visible'
        else {
          row.end = Date.now()
          row.observation = row.end-start>10000 ? 'timeout' : 'pass'
          if (mode==='auto' && !await foreground()) row.observation = 'background'
        }
      } catch (e) {
        row.observation = failure(e)
      }
      save()
    }
    await Promise.all([observe('auto'),observe('active')])

    const errors = []
    async function snapshot(stage) {
      try {
        const box = await inbox()
        entry[stage] = box.unread
        if (count(box,id)!==1) errors.push(stage+'_count')
      } catch (e) {
        errors.push(stage+'_'+failure(e))
      }
    }
    await snapshot('before')
    try {
      if (!isDeepStrictEqual(ack,await submit())) errors.push('receipt_changed')
    } catch (e) {
      errors.push(failure(e))
    }
    await snapshot('after')
    if (entry.before!=null && entry.after!=null && entry.before!==entry.after) errors.push('unread_changed')
    entry.replay = errors.join('|') || 'pass'
    save()
    return id
  }

  function verify() {
    for (const [id,entry] of events) {
      for (const stage of ['auto','active']) assert.equal(entry[stage].observation,'pass',id+' '+stage)
      assert.equal(entry.replay,'pass',id+' replay')
    }
    for (const kind of ['reply','adoption','closed']) {
      assert.equal([...events.keys()].filter(id=>id.startsWith(kind+'/')).length,10,kind)
    }
  }
  return {measure,verify}
}

// An initial write failure must not close the browser while other samples are still running.
async function finishRound(tasks) {
  const results = await Promise.allSettled(tasks)
  const failed = results.find(r=>r.status==='rejected')
  if (failed) throw failed.reason
  return results.map(r=>r.value)
}

module.exports = { measurements, finishRound }
