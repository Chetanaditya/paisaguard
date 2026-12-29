// node tests/integration.cjs [path to installed playwright] [optional screenshot directory]
const { chromium } = require(process.argv[2] || 'playwright')
const assert = require('node:assert/strict')
const { spawn } = require('node:child_process')
const { once } = require('node:events')
const { join } = require('node:path')
const frontendPort = Number(process.argv[5] ?? 5197)
const origin = 'http://127.0.0.1:' + frontendPort
const path = 'audits/sarvam/fixtures/fixture_'
const shots = process.argv[3]
const capture = async (p, name) => {
  if (shots) await p.screenshot({path:join(shots,name+'.png')})
}

async function run() {
  const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
  const server = spawn(python,['tests/qa_server.py', origin], {stdio:['ignore','pipe','inherit']})
  let vite, browser
  try {
    const port = await Promise.race([once(server.stdout,'data').then(([d])=>Number(d.toString())),
      once(server,'exit').then(()=>{ throw Error('QA server stopped') })])
    const api = 'http://127.0.0.1:'+port
    vite = await (await import('vite')).createServer({
      envFile:false, define:{'import.meta.env.VITE_API_URL':JSON.stringify(api)},
      server:{host:'127.0.0.1',port:frontendPort,strictPort:true,hmr:false},
    })
    await vite.listen()
    browser = await chromium.launch({channel:'chrome'})
    async function page(route, width=1366) {
      const height = {320:700, 390:844, 412:915, 768:1024}[width] ?? 850
      const p = await browser.newPage({viewport:{width,height}})
      p.setDefaultTimeout(8000)
      await p.context().route('**/*',r => [api,origin].includes(new URL(r.request().url()).origin)
        ? r.continue() : r.abort())
      await p.addInitScript(()=>Object.defineProperty(navigator,'clipboard',{value:{
        writeText:async value=>{ window.copied=value },
      }}))
      p.on('pageerror', e=>console.error('UI ERROR',e.message))
      await p.goto(origin+'/#/'+route,{waitUntil:'networkidle',timeout:40000})
      return p
    }
    const failures = []
    async function check(label, test) {
      try { await test(); console.log('PASS',label) }
      catch(e) { console.error('FAIL',label,e.message.slice(0,500),e.stack.split('\n').find(x=>x.includes('integration.cjs:'))); failures.push(label) }
    }
    const counts = () => fetch(api+'/qa/counts').then(r=>r.json())
    if (process.argv[4] === 'bill-browser') {
      await require('./bill-browser.cjs')({page,addBillFiles,has,capture})
      return
    }
    if (process.argv[4] === 'mobile-audit') {
      await require('./mobile-navigation.cjs')({page,submit,has,path,shots})
      console.log('Mobile audit fake SDK counters:', await counts())
      return
    }
    const isolated = process.argv[4] === 'dashboard'
    const navigationOnly = process.argv[4] === 'navigation'
    const serviceChecks = process.argv[4] === 'services'
    const singleWidth = Number(process.argv[4])
    if (!singleWidth && !isolated && !navigationOnly) {
      await check('offers',()=>otherService(page,'offers'))
      await check('bills',()=>otherService(page,'bills'))
      await check('subscriptions',()=>subscriptions(page,api,counts))
    }
    if (!singleWidth && !navigationOnly) {
      await check('dashboard isolated',()=>require('./dashboard-browser.cjs').isolated({page,submit,upload,has,path,shots,addBillFiles}))
    }
    const widths = navigationOnly ? [375,320,1366,768] : [1366,768,375,320]
    for (const width of isolated || serviceChecks ? [] : singleWidth ? [singleWidth] : widths) {
      await check('review navigation '+width,()=>require('./review-navigation.cjs')(
        {page,button,submit,upload,has,path,shots,counts,addBillFiles},width))
    }
    console.log('Final FastAPI fake SDK counters:', await counts())
    if (failures.length) throw Error('Failed: '+failures.join(', '))
  } finally {
    await browser?.close()
    await vite?.close()
    server.kill()
  }
}

const button = (p,name) => p.getByRole('button',{name,exact:true})
const has = async (l,...values) => {
  const data = (await l.innerText()).replace(/\s+/g,' ')
  for (const value of values) assert.ok(data.includes(value), 'Missing '+value+' in '+data.slice(0,320))
}
async function submit(p, label, endpoint) {
  const promise = p.waitForResponse(r=>r.url().endsWith('/'+endpoint) && r.request().method()==='POST')
  await button(p,label).click()
  const r = await promise
  assert.equal(r.status(),200,(await r.text()).slice(0,160))
  return r.json()
}
async function addBillFiles(p) {
  await p.getByLabel('Service agreement', {exact:true}).setInputFiles(path+'b_discrepancy_agreement.pdf')
  await p.getByLabel('Current invoice', {exact:true}).setInputFiles(path+'b_discrepancy_invoice.pdf')
}

async function otherService(page,route) {
  const p=await page(route)
  const offer=route==='offers'
  if (offer) {
    for (const file of ['a_smartphone_quotation','b_smartphone_quotation'])
      await p.locator('input[type=file]').first().setInputFiles(path+file+'.pdf')
  } else {
    await addBillFiles(p)
  }
  const result=await submit(p,offer?'Compare my offers':'Check my bill','analyze')
  if (offer) {
    assert.equal(result.comparison.total_difference,'1199.00')
    await button(p,'Recalculate totals').waitFor()
    await has(p.locator('body'),'32,498','31,299','1,199')
    await p.getByLabel(/Monthly EMI/).first().fill('2600')
    const edited=await submit(p,'Recalculate totals','recalculate')
    assert.equal(edited.offer_a.calculation.total_payable,'33698.00')
  } else {
    assert.equal(result.summary.potentially_disputed_amount,'411.82')
    await button(p,'Copy Message').click()
    assert.ok((await p.evaluate(()=>window.copied)).includes('411.82'))
    await has(p.locator('body'),'1,354.64','942.82','411.82','206.64','143.82','GST','Entertainment')
    await p.locator('#corr-invoice-total').fill('1355.64')
    const edited=await submit(p,'Recalculate','recalculate')
    assert.ok(edited.based_on_user_corrections)
    assert.equal(edited.summary.actual_billed_amount,'1355.64')
  }
  const label=offer?'Clear offer review':'Clear bill review'
  await button(p,label).click()
  await button(p,'Cancel').click()
  await button(p,label).click()
  await button(p,'Clear').click()
  assert.ok(await button(p,offer?'Compare my offers':'Check my bill').isDisabled())
  await p.close()
}

async function upload(p) {
  await p.locator('input[type=file]').setInputFiles(['06','07','08'].map(m=>path+'c_subscription_2025-'+m+'.pdf'))
  return submit(p,'Review recurring payments','analyze')
}
async function subscriptions(page,api,counts) {
  const p=await page('subscriptions')
  const review=await upload(p)
  const before=await counts()
  const rows=review.documents.flatMap(d=>d.transactions)
  const a=review.analysis
  assert.deepEqual([rows.length,rows.filter(t=>t.direction==='debit').length,rows.filter(t=>t.direction==='credit').length],[35,31,4])
  assert.deepEqual([a.likely_count,a.uncertain_count,a.normalized_monthly,a.projected_annual,a.total_observed],
    [5,0,'2215.00','26580.00','6445.00'])
  assert.deepEqual(Object.values(a.observed_by_month),['2115.00','2115.00','2215.00'])
  const [change]=a.findings.observed_changes
  assert.deepEqual([change.previous,change.current,change.difference,change.percentage,change.projected_annual_impact],
    ['499.00','599.00','100.00','20.04','1200.00'])
  const eligible=a.candidates.filter(c=>!a.excluded_ids.includes(c.subscription_id))
  console.log('Merchants',eligible.map(c=>c.subscription_id),'excluded',a.excluded_ids)
  console.log('Fake SDK counts',before)
  await auditReview(p,api,counts,before,review,eligible)
}
async function auditReview(p,api,counts,before,review,eligible) {
  const dialog=p.locator('dialog')
  const panel=p.locator('[aria-label="Cancellation tracking"]')
  const status=dialog.getByLabel('Your cancellation status')
  const close=()=>button(p,'Close').click()
  const open=async (name,action='Help me cancel')=>{
    await button(p,action+' '+name).first().click()
    await status.waitFor()
    assert.equal(await dialog.locator('#billing-channel').inputValue(),'unknown')
  }
  const completed=async name=>{
    await open(name)
    await status.selectOption('completed')
    await button(p,"Yes, I've cancelled it").click()
    await close()
  }
  const pref=name=>p.locator('#plan-editor').getByLabel(name+' preference')
  const names=['Netflix','Spotify','Amazon Prime','Canva Pro','Gym Membership']
  const ids=['netflix','spotify_premium','amazon_prime_india','canva_pro','gym_membership']
  const amounts=['199.00','119.00','299.00','599.00','999.00']
  const cookie=(await p.context().cookies()).find(c=>c.name==='pg_subscription_review')
  assert.ok(cookie?.httpOnly && cookie.sameSite==='Strict' && cookie.path==='/api/subscriptions')
  const endpoint=api+'/api/subscriptions/cancellation-assistance'
  const data={analysis_id:review.analysis_id,subscription_id:'software:canva pro'}
  assert.equal((await fetch(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})).status,404)
  assert.equal((await p.request.post(endpoint,{data:{...data,analysis_id:'invalid'}})).status(),404)
  assert.deepEqual(eligible.map(c=>c.subscription_id.split(':')[1]).sort(),names.map(n=>n.toLowerCase()).sort())
  await p.locator('details.insights summary').first().click()
  assert.doesNotMatch(await p.locator('body').innerText(),/may renew on|upcoming renewal/i)
  for(const [i,name] of names.entries()){
    const id=eligible.find(c=>c.subscription_id.endsWith(':'+name.toLowerCase())).subscription_id
    const history=p.locator('.history').filter({hasText:name}).first()
    await history.locator('summary').click()
    await history.getByRole('button').first().click()
    await status.waitFor()
    const pending=p.waitForResponse(r=>r.url()===endpoint && r.request().method()==='POST')
    await dialog.locator('#billing-channel').selectOption('direct')
    const result=await (await pending).json()
    assert.deepEqual([result.subscription_id,result.provider_id,result.current_observed_payment,result.billing_frequency,
      result.potential_monthly_savings,result.potential_annual_savings,result.guidance.verification_status],
      [id,ids[i],amounts[i],'monthly',amounts[i],eligible.find(c=>c.subscription_id===id).annual_projection,
      ['verified','verified','support_only','verified','general'][i]])
    await status.waitFor()
    assert.ok(result.disclaimer.includes('Guidance only'))
    await has(dialog,result.display_name,result.guidance.instructions[0],
      'PaisaGuard provides guidance only. It does not cancel subscriptions or change payment mandates.')
    assert.ok(result.cancellation_request.includes(amounts[i]))
    assert.equal(await dialog.locator('textarea').inputValue(),result.cancellation_request)
    assert.deepEqual(await dialog.locator('a').evaluateAll(links=>links.map(l=>l.href)),
      [result.guidance.official_help_url,result.guidance.management_url].filter(Boolean))
    await close()
  }
  console.log('PASS provider identities, payments, instructions, drafts, links and cookie isolation')
  for (const name of ['Spotify','Gym Membership']) await pref(name).selectOption('essential')
  for (const name of ['Amazon Prime','Canva Pro']) await pref(name).selectOption('rarely_used')
  await p.locator('.target input').fill('800')
  const plan=(await submit(p,'Generate my savings plan','recommendations')).plan
  assert.deepEqual([plan.potential_monthly_savings,plan.potential_annual_savings,plan.revised_monthly,
    plan.revised_annual,plan.target_progress_percent,plan.monthly_excess,plan.reduction_percent],
    ['898.00','10776.00','1317.00','15804.00','112.25','98.00','40.54'])
  await completed('Canva Pro')
  await has(panel,'₹599.00','₹7,188.00')
  await completed('Amazon Prime')
  await has(panel,'completed (2)','₹898.00','₹10,776.00')
  await has(p.locator('.overview'),'₹2,215.00','₹26,580.00','₹6,445.00')
  await has(p.locator('.plan-output'),'112.25%','40.54%','₹898.00','₹10,776.00')
  assert.doesNotMatch(await p.locator('body').innerText(),/₹1,796\.00|₹21,552\.00/)
  await p.getByText('Customize your savings plan').click()
  await p.locator('.manual').filter({hasText:'Netflix'}).locator('input').check()
  const sim=p.locator('.simulation-result .savings-comparison')
  await has(sim,'₹1,097.00','₹13,164.00','₹1,118.00','₹13,416.00','49.53%')
  await has(panel,'₹898.00','₹10,776.00')
  for (const name of ['Amazon Prime','Canva Pro']) await button(p,'Undo status for '+name).click()
  assert.equal(await panel.count(),0)
  await has(p.locator('.overview'),'₹2,215.00','₹26,580.00','₹6,445.00')
  console.log('PASS plan, report and manual simulation isolation, undo')
  for(const item of ['planned','requested','completed']) {
    await open('Canva Pro')
    await status.selectOption(item)
    if (item==='completed') await button(p,"Yes, I've cancelled it").click()
    await close()
    await pref('Canva Pro').selectOption('protected')
    assert.equal(await button(p,'Help me cancel Canva Pro').count(),0)
    await has(panel,'₹599.00')
    await button(p,'View or update status for Canva Pro').first().click()
    assert.equal(await status.inputValue(),item)
    assert.equal(await dialog.locator('ol, a, textarea, #billing-channel').count(),0)
    await close()
    await pref('Canva Pro').selectOption('undecided')
    await open('Canva Pro', {planned:'Continue cancellation for',requested:'Manage cancellation for',
      completed:'View or update status for'}[item])
    assert.equal(await status.inputValue(),item)
    await button(p,'Undo status').click()
    assert.equal(await panel.count(),0)
    await close()
  }
  for(const name of names) await pref(name).selectOption('protected')
  for(const choice of ['protected','undecided']){
    for(const name of names) await pref(name).selectOption(choice)
    const result=(await submit(p,'Generate my savings plan','recommendations')).plan
    assert.equal(result.selected_ids.length,0)
    assert.equal(result.target_achieved,false)
    if (choice==='protected') assert.equal(await p.locator('.manual input:disabled').count(),5)
  }
  console.log('PASS status retention, protection, unmet target')
  const correct=async (field,value,all=false)=>{
    await p.getByText('Review and correct transactions').click()
    const rows=p.locator('form details').filter({hasText:all?/CANVA/i:'DM250816'})
    const n=await rows.count()
    assert.equal(n,all?3:1)
    for(let i=0;i<n;i++){
      const row=rows.nth(i)
      if (!await row.evaluate(el=>el.open)) await row.locator('summary').click()
      const input=row.getByLabel(field)
      if(field==='Direction') await input.selectOption(value)
      else await input.fill(value)
    }
    const updated=await submit(p,'Recalculate','recalculate')
    await p.locator('details.panel:not([open]) > summary').filter({hasText:'Review and correct'}).waitFor()
    return updated
  }
  await completed('Canva Pro')
  let release
  const gate=new Promise(resolve=>{release=resolve})
  await p.route(endpoint,async r=>{
    const response=await r.fetch()
    await gate
    await r.fulfill({response})
  },{times:1})
  const pending=p.waitForRequest(r=>r.url()===endpoint && r.method()==='POST')
  await button(p,'View or update status for Canva Pro').first().click()
  await pending
  await close()
  const corrected=await correct('Amount','499.00')
  const done=p.waitForResponse(r=>r.url()===endpoint)
  release()
  await (await done).finished()
  assert.equal(await dialog.count(),0)
  assert.equal(corrected.analysis.findings.observed_changes.length,0)
  await has(p.locator('.overview'),'₹2,115.00','₹25,380.00','₹6,345.00')
  await has(panel,'₹499.00','₹5,988.00')
  await has(p.locator('.insights').first(),'47.23%')
  const evidence=p.locator('section').filter({has:p.getByText('Original evidence',{exact:true})}).last()
  await evidence.locator('summary').last().click()
  await has(evidence,'2025-08-16 CANVA DM250816 599.00 DEBIT')
  await p.getByText('Review and correct transactions').click()
  await p.locator('form details').filter({hasText:'DM250816'}).locator('summary').click()
  await has(p.locator('form details').filter({hasText:'DM250816'}),'You changed this amount from ₹599.00 to ₹499.00.')
  await p.getByText('Review and correct transactions').click()
  await correct('Amount','599.00')
  await has(panel,'₹599.00','₹7,188.00')
  await correct('Transaction date','2025-08-17')
  await has(panel,'₹599.00')
  await correct('Direction','credit')
  assert.equal(await panel.count(),0)
  await correct('Direction','debit')
  assert.equal(await panel.count(),0)
  await completed('Canva Pro')
  const long='Independent M'+'embership'.repeat(90)+' Subscription'
  await correct('Merchant',long,true)
  assert.equal(await panel.count(),0)
  const longHistory=p.locator('.history').filter({hasText:long})
  await longHistory.locator('summary').click()
  await open(long)
  await p.locator('#billing-channel').selectOption('direct')
  await status.waitFor()
  await has(dialog,'General cancellation guidance')
  assert.equal(await dialog.locator('a').count(),0)
  await p.setViewportSize({width:375,height:850})
  await dialog.locator('textarea').evaluate(t=>t.closest('details').open=true)
  await button(p,'Copy request').scrollIntoViewIfNeeded()
  await capture(p,'after-long-merchant')
  assert.ok(await dialog.locator('.cancel-heading').evaluate(el=>el.clientHeight < innerHeight/3))
  await button(p,'Copy request').click({timeout:3000})
  assert.ok(await dialog.evaluate(d=>d.scrollWidth<=d.clientWidth && d.scrollTop>0))
  await close()
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  assert.deepEqual(await counts(),before)
  console.log('PASS recalculation, stale response, evidence, unknown provider, unchanged SDK counts')
  await completed('Gym Membership')
  assert.deepEqual(await p.evaluate(()=>[localStorage.length,sessionStorage.length]),[0,0])
  await p.reload({waitUntil:'networkidle'})
  assert.equal(await panel.count(),0)
  await button(p,'Review recurring payments').waitFor()
  await upload(p)
  await completed('Gym Membership')
  await p.evaluate(()=>location.hash='#/offers')
  await button(p,'Compare my offers').waitFor()
  await p.evaluate(()=>location.hash='#/subscriptions')
  await has(panel,'completed (1)','₹999.00')
  assert.equal(await button(p,'Review recurring payments').count(),0)
  assert.deepEqual(await counts(),before)
  console.log('PASS storage, refresh and navigation')
}
run().catch(e=>{console.error(e.message);process.exitCode=1})
