// Starts an isolated Vite instance. Pass a cached Playwright module as argv[2] if needed.
const { chromium } = require(process.argv[2] || 'playwright')
const { execFileSync } = require('node:child_process')
const { join } = require('node:path')
const assert = require('node:assert/strict')
const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
const fixtures = JSON.parse(execFileSync(python, ['tests/subscription_responses.py']))
let origin
const pause = ms => new Promise(resolve => setTimeout(resolve, ms))

async function verify(browser, width) {
  const context = await browser.newContext({ viewport: { width, height: width === 768 ? 1024 : 850 } })
  const p = await context.newPage()
  p.setDefaultTimeout(10000)
  const errors = []
  p.on('pageerror', e => errors.push(e.message))
  const calls = []
  let failure, appleGate, billingExample, analyzeGate
  await p.route('**/*', async route => {
    const req = route.request()
    const url = new URL(req.url())
    if (!url.pathname.startsWith('/api/')) return url.origin === origin ? route.continue() : route.abort()
    const name = url.pathname.split('/').pop()
    if (name === 'health') return route.fulfill({json:{status:'ok'}})
    if (name === 'explanation' && req.postDataJSON()?.operation === 'clear') return route.fulfill({status:204})
    calls.push(name)
    let result = fixtures[name]
    if (name === 'analyze' && analyzeGate) await analyzeGate
    if (name === 'analyze' && failure === 'timeout') return route.fulfill({status:504,
      json:{error:{code:'sarvam_poll_timeout',message:'Processing',details:{resume_job_id:'mock-job'}}}})
    if (name === 'analyze' && failure === 'empty') {
      assert.ok(req.postData().includes('mock-job'))
      result = {...result, analysis:{...result.analysis, candidates:[], likely_count:0, uncertain_count:0,
        normalized_monthly:'0.00', projected_annual:'0.00', total_observed:'0.00', observed_by_month:{}},
      recommendations:{...result.recommendations, recommendations:[], one_time_opportunities:[], alerts:[]}}
    }
    if (name === 'analyze' && failure === 'partial') result = fixtures.partial
    if (name === 'cancellation-assistance') {
      const b = req.postDataJSON()
      assert.deepEqual(Object.keys(b).sort(), ['analysis_id','billing_channel','subscription_id'])
      if (failure === 'network') return route.abort()
      if (failure === 'malformed') return route.fulfill({json:b})
      if (failure === 'invalid_list') {
        const original = fixtures[[b.analysis_id,b.subscription_id,b.billing_channel].join('|')]
        return route.fulfill({json:{...original,guidance:{...original.guidance,instructions:[{}]}}})
      }
      if (failure && failure !== 'long') return route.fulfill({status: failure.startsWith('unknown') ? 404 : failure === 'offline' ? 503 : 422,
        json:{error:{code:failure,message:'Unavailable',details:null}}})
      result = fixtures[[b.analysis_id,b.subscription_id,b.billing_channel].join('|')]
      if (billingExample) result = {...result,...billingExample}
      if (failure === 'long') result = {...result,cancellation_request:result.cancellation_request.repeat(20)}
      if (appleGate && b.billing_channel === 'apple') await appleGate
    }
    if (name === 'recalculate') {
      const b = req.postDataJSON()
      assert.equal(b.statements[2].transactions[8].amount,'499.00')
      if (b.analysis_id === fixtures.recalculate.analysis_id) result = fixtures.changed
    }
    if (name === 'simulate') assert.deepEqual(req.postDataJSON().selected_ids,['software:canva pro'])
    assert.ok(result, name)
    await route.fulfill({json:result})
  })
  await p.addInitScript(() => {
    Object.defineProperty(navigator,'clipboard',{value:{writeText: async text => {
      if (window.failCopy) throw Error()
      window.copied = text
    }}})
  })
  const loc = s => p.locator(s)
  const btn = name => p.getByRole('button',{name,exact:true})
  const text = (el, fragment) => el.getByText(fragment,{exact:false}).first().waitFor()
  const has = async (el,...values) => {
    const content = await el.innerText()
    for (const value of values) assert.ok(content.includes(value),value+' missing in '+content.slice(0,350))
  }
  const dialog = loc('dialog')
  const overview = loc('.overview')
  const summary = loc('[aria-label="Cancellation tracking"]')
  const channel = loc('#billing-channel')
  const status = dialog.getByRole('combobox',{name:'Your cancellation status'})
  const action = name => btn('Help me cancel '+name).first()
  const close = async () => { await btn('Close').click(); await dialog.waitFor({state:'detached'}) }
  const open = async (name, prefix='Help me cancel') => {
    await btn(prefix+' '+name).first().click()
    await text(dialog,'General cancellation guidance')
    assert.equal(await channel.inputValue(),'unknown')
  }
  const direct = async title => { await channel.selectOption('direct'); await text(dialog,title) }
  const size = async () => assert.ok(await p.evaluate(() => [document.documentElement,...document.querySelectorAll('dialog')]
    .every(e => e.scrollWidth <= e.clientWidth+1)))
  const capture = async name => {
    if (process.argv[3] && [320, 1440].includes(width)) await p.screenshot({path:join(process.argv[3], name+'-'+width+'.png')})
  }
  const review = async () => {
    await loc('input[type=file]').setInputFiles(['06','07','08'].map(m =>
      'audits/sarvam/fixtures/fixture_c_subscription_2025-'+m+'.pdf'))
    await btn('Review recurring payments').click()
    await overview.waitFor()
    assert.equal(await summary.count(),0)
    assert.ok(await action('Gym Membership').isVisible())
  }
  try {
    await p.goto(origin+'/#/subscriptions',{waitUntil:'networkidle',timeout:60000})
    const submitUpload = btn('Review recurring payments')
    const picker = p.getByLabel('Select statements')
    const longName = 'statement-' + 'with-a-long-name-'.repeat(8) + '.pdf'
    assert.ok(await submitUpload.isDisabled())
    await size()
    await capture('subscriptions-upload')
    await picker.setInputFiles([
      {name:'invalid.pdf',mimeType:'application/pdf',buffer:Buffer.from('invalid')},
      {name:longName,mimeType:'application/pdf',buffer:Buffer.from('%PDF fixture')},
    ])
    await text(p.getByRole('alert'), 'The contents do not match the file type')
    const removeFile = btn('Remove '+longName)
    await removeFile.focus()
    await size()
    await removeFile.press('Enter')
    assert.ok(await btn('Choose files').evaluate(el => el === document.activeElement))
    assert.ok(await submitUpload.isDisabled())
    await picker.setInputFiles({name:'statement.pdf',mimeType:'application/pdf',buffer:Buffer.from('%PDF fixture')})
    let releaseAnalysis
    analyzeGate = new Promise(resolve => { releaseAnalysis = resolve })
    failure = 'timeout'
    await submitUpload.click()
    try {
      await text(p.getByRole('status').filter({hasText:'Please keep this page open'}), 'Reviewing statements')
      assert.ok(await btn('Reviewing statements…').isDisabled())
      assert.ok(await btn('Choose files').isDisabled())
      await size()
    } finally { releaseAnalysis() }
    await text(p.getByRole('alert'), 'Resume this review')
    await p.waitForFunction(() => document.activeElement?.id === 'review-error')
    failure = 'empty'
    await btn('Resume analysis').click()
    await text(p, 'No recurring payments could be identified')
    await has(overview, '0 likely subscriptions', '₹0.00')
    await size()
    await btn('Start a new review').click()
    await btn('Clear').click()
    failure = undefined
    calls.length = 0
    await review()
    await has(overview,'35 transactions','5 likely subscriptions','₹2,215.00','₹26,580.00','₹6,445.00')
    await size()
    await capture('subscriptions-review')
    const search = p.getByRole('searchbox',{name:'Search merchants'})
    await search.fill('canva')
    const charge = loc('.history').filter({hasText:'Canva Pro'})
    await has(charge,'Detected cycle: monthly','Latest payment')
    await charge.locator('summary').press('Enter')
    await text(charge,'Payment history')
    await size()
    await charge.locator('summary').press('Enter')
    await search.clear()
    for (const [frequency,payment,monthly,annual] of [
      ['quarterly','1200.00','400.00','4800.00'],['annual','1200.00','100.00','1200.00'],
      ['monthly','0.00','0.00','0.00'],
    ]) {
      billingExample = {billing_frequency:frequency,current_observed_payment:payment,
        normalized_monthly_expenditure:monthly,annualized_expenditure:annual,
        potential_monthly_savings:monthly,potential_annual_savings:annual}
      await open('Canva Pro')
      if (frequency==='monthly') await has(dialog,'Current monthly cost','₹0.00')
      else await has(dialog,'Latest payment · '+frequency,'₹1,200.00','Monthly equivalent','₹'+monthly,'No refund is implied.')
      await dialog.getByText('Financial breakdown').click()
      await has(dialog,'Potential monthly savings','₹'+monthly,'Annual projection')
      await size()
      await close()
    }
    billingExample={current_observed_payment:null}
    await action('Canva Pro').click()
    await dialog.getByRole('alert').waitFor()
    assert.equal(await dialog.locator('dl').count(),0)
    await close()
    billingExample=undefined
    const pref = name => loc('#plan-editor').getByLabel(name+' preference')
    for (const value of ['essential','protected']) {
      await pref('Canva Pro').selectOption(value)
      assert.equal(await action('Canva Pro').count(),0)
      await text(p,'Canva Pro is '+value)
    }
    for (const name of ['Canva Pro','Amazon Prime']) await pref(name).selectOption('rarely_used')
    await loc('.target input').fill('800')
    await btn('Generate my savings plan').click()
    await has(loc('.plan-output'),'₹898.00','₹10,776.00','₹1,317.00','₹15,804.00')
    await loc('.plan-output').getByText('Help me cancel Canva Pro').click()
    await text(dialog,'General cancellation guidance')
    await p.keyboard.press('Tab')
    assert.ok(await dialog.evaluate(d=>d.contains(document.activeElement)))
    await p.keyboard.press('Escape')
    await dialog.waitFor({state:'detached'})
    assert.ok(await loc('.plan-output button:focus').count())
    await p.getByText('Customize your savings plan').click()
    await loc('.manual').filter({hasText:'Amazon Prime'}).locator('input').uncheck()
    await text(loc('details.panel').filter({hasText:'Customize your savings plan'}),'₹7,188.00')
    await p.getByText('Compare alternatives').first().click()
    await loc('.check-line').getByText('Help me cancel Amazon Prime').first().click()
    await direct('Official support guidance')
    await has(dialog,'₹299.00','₹3,588.00','Customer Service')
    assert.equal(await dialog.locator('a').count(),1)
    assert.ok((await dialog.locator('a').getAttribute('href')).startsWith('https://www.aboutamazon.in/'))
    await close()
    console.log(width,'overview, preferences, plan, simulation, focus, Amazon passed')
    await loc('.history summary').filter({hasText:'Canva Pro'}).click()
    await loc('.history').getByText('Help me cancel Canva Pro').click()
    await direct('Verified instructions')
    await has(dialog,'₹599.00','₹7,188.00','Settings, then Billing','16 September 2025','date has passed')
    assert.equal(await dialog.getByText('Monthly equivalent').isVisible(),false)
    await has(dialog,'Current monthly cost','Potential annual savings')
    assert.equal((await dialog.innerText()).split('₹599.00').length,2)
    const breakdown=dialog.getByText('Financial breakdown')
    await breakdown.focus()
    await p.keyboard.press('Enter')
    await has(dialog,'Monthly equivalent','Annual projection','Potential monthly savings')
    await p.keyboard.press('Enter')
    assert.equal(await p.evaluate(()=>getComputedStyle(document.documentElement).overflow),'hidden')
    assert.ok(await p.getByRole('dialog',{name:'Canva Pro cancellation help'}).count())
    assert.equal(await dialog.evaluate(d=>d.scrollWidth<=d.clientWidth),true)
    if (process.argv[3]) await p.screenshot({path:process.argv[3]+'/drawer'+width+'.png'})
    await size()
    assert.equal(await dialog.locator('a').getAttribute('href'),'https://www.canva.com/help/cancel-canva-plan/')
    assert.equal(await dialog.locator('a').getAttribute('rel'),'noopener noreferrer')
    // Exercise the click handler while cancelling the browser's external navigation.
    await dialog.locator('a').evaluate(a=>a.addEventListener('click',e=>e.preventDefault(),{once:true}))
    await dialog.locator('a').click()
    assert.equal(await status.inputValue(),'')
    await dialog.getByText('Cancellation request',{exact:true}).click()
    await btn('Copy request').click()
    await text(dialog,'Request copied.')
    assert.ok((await p.evaluate(()=>window.copied)).includes('₹599.00.\n\n'))
    await p.evaluate(()=>window.failCopy=true)
    await btn('Copy request').click()
    await text(dialog,'Clipboard unavailable')
    assert.ok(await dialog.locator('textarea').evaluate(t=>t.selectionEnd===t.value.length))
    for (failure of ['malformed','invalid_list']) {
      await channel.selectOption('apple')
      await dialog.getByRole('alert').waitFor()
      assert.equal(await dialog.locator('a,textarea,ol').count(),0)
      assert.equal(await overview.count(),1)
      if (process.argv[3]) await p.screenshot({path:process.argv[3]+'/after-malformed'+width+'.png'})
      failure = undefined
      await btn('Try again').click()
      await text(dialog,'On iPhone')
      await direct('Verified instructions')
    }
    for (const [value,step] of [['google_play','Google Account'],['apple','On iPhone'],['third_party','billing organization'],['unknown','Check your receipt, subscription']]) {
      await channel.selectOption(value)
      await text(dialog,step)
      const expected = fixtures[[fixtures.analyze.analysis_id,'software:canva pro',value].join('|')].guidance
      assert.deepEqual(await dialog.locator('a').evaluateAll(links=>links.map(a=>a.href)),
        [expected.official_help_url,expected.management_url].filter(Boolean))
    }
    // Hold the older response until the newer selection is visible.
    for (const switchMerchant of [false, true]) {
      let release
      appleGate = new Promise(resolve => { release = resolve })
      const appleRequest = req => req.url().endsWith('/cancellation-assistance') &&
        req.method() === 'POST' && req.postDataJSON().billing_channel === 'apple'
      const pending = p.waitForRequest(appleRequest)
      await channel.selectOption('apple')
      await pending
      await text(dialog,'Loading guidance')
      if (switchMerchant) {
        await close()
        await open('Gym Membership')
      } else {
        await channel.selectOption('google_play')
        await text(dialog,'Google Account')
      }
      const finished = p.waitForResponse(response => appleRequest(response.request()))
      release()
      await (await finished).finished()
      await p.evaluate(() => new Promise(done => requestAnimationFrame(() => requestAnimationFrame(done))))
      if (switchMerchant) {
        await has(dialog,'₹999.00','General cancellation guidance')
        await close()
        await open('Canva Pro')
      } else await has(dialog,'Google Account')
    }
    assert.equal(await status.inputValue(),'')
    const announcement=dialog.locator('section [role=status]')
    assert.ok(await announcement.evaluate(e=>e.offsetWidth<=1 && e.textContent==='No cancellation reported'))
    const checkActions = async (prefix,badge,state) => {
      const buttons=loc('.cancel-action button').filter({hasText:'Canva Pro'})
      assert.ok(await buttons.count()>=3)
      for (const label of await buttons.allTextContents()) assert.equal(label.trim(),prefix+' Canva Pro')
      const badges=loc('.cancel-action').filter({hasText:'Canva Pro'}).locator('.report-badge')
      assert.equal(await badges.count(),await buttons.count())
      for (const label of await badges.allTextContents()) assert.equal(label,badge)
      assert.equal(await summary.locator('.report-badge').getAttribute('data-status'),state)
      assert.equal(await announcement.textContent(),badge)
    }
    await status.selectOption('planned')
    await checkActions('Continue cancellation for','Cancellation planned','planned')
    await has(summary,'Cancellation planned (1)','₹599.00')
    await status.selectOption('requested')
    await checkActions('Manage cancellation for','Cancellation requested','requested')
    await status.selectOption('completed')
    await btn('Go back').click()
    assert.equal(await status.inputValue(),'requested')
    await has(summary,'Cancellation requested (1)','₹599.00')
    const complete = async () => {
      await status.selectOption('completed')
      await has(dialog,'Have you already cancelled this subscription with your provider?')
      await btn("Yes, I've cancelled it").click()
      if ((await dialog.locator('h2').innerText()).includes('Canva'))
        await checkActions('View or update status for','Cancellation reported as completed','completed')
      await close()
    }
    await complete()
    await has(summary,'completed (1)','₹599.00')
    await open('Canva Pro','View or update status for')
    assert.equal(await status.inputValue(),'completed')
    await status.selectOption('requested')
    await complete()
    await has(summary,'completed (1)','₹599.00')
    failure='long'
    await open('Gym Membership')
    await direct('membership agreement')
    await has(dialog,'₹999.00','₹11,988.00')
    await dialog.getByText('Cancellation request',{exact:true}).click()
    assert.ok((await dialog.locator('textarea').inputValue()).includes('my gym membership'))
    await size()
    await p.evaluate(()=>window.failCopy=false)
    await btn('Copy request').click()
    await text(dialog,'Request copied.')
    assert.equal(await p.evaluate(()=>window.copied),await dialog.locator('textarea').inputValue())
    failure=undefined
    await status.selectOption('completed')
    await close()
    await has(summary,'completed (1)','₹599.00')
    await open('Amazon Prime')
    await complete()
    await has(summary,'completed (2)','₹898.00','₹10,776.00','Actual savings are unverified')
    const sibling = await p.context().newPage()
    try {
      await sibling.route('**/*',r=>{
        const url=new URL(r.request().url())
        if (url.pathname==='/api/health') return r.fulfill({json:{status:'ok'}})
        return url.origin===origin && !url.pathname.startsWith('/api/') ? r.continue() : r.abort()
      })
      await sibling.goto(origin+'/#/subscriptions')
      await sibling.getByRole('button',{name:'Review recurring payments'}).waitFor()
      assert.equal(await sibling.locator('.overview,[aria-label="Cancellation tracking"]').count(),0)
    } finally { await sibling.close() }
    await has(loc('.insights .check-line').filter({hasText:'discontinue Amazon Prime'}).first(),
      'View or update status for Amazon Prime')
    await has(overview,'₹2,215.00','₹26,580.00','₹6,445.00')
    await has(loc('.plan-output'),'₹898.00','₹10,776.00')
    await btn('Undo status for Amazon Prime').click()
    assert.ok(await action('Amazon Prime').isVisible())
    assert.equal(await btn('View or update status for Amazon Prime').count(),0)
    await has(summary,'completed (1)','₹599.00','₹7,188.00')
    console.log(width,'channels, clipboard, gym, tracking and undo passed')
    const correct = async (field,value) => {
      await p.getByText('Review and correct transactions').click()
      const row = loc('form details').filter({hasText:'DM250816'})
      await row.locator('summary').click()
      await row.getByLabel(field).fill(value)
      await btn('Recalculate').click()
    }
    await correct('Amount','499.00')
    await text(overview,'₹2,115.00')
    await has(overview,'₹25,380.00','₹6,345.00')
    await has(summary,'₹499.00','₹5,988.00')
    const evidence = loc('section').filter({has: p.getByText('Original evidence',{exact:true})}).last()
    await evidence.locator('summary').last().click()
    await has(evidence,'599.00')
    await open('Canva Pro','View or update status for')
    await has(dialog,'₹499.00')
    await close()
    await correct('Merchant','Different subscription')
    await text(p,'reports were cleared')
    assert.equal(await summary.count(),0)
    assert.equal(calls.filter(n=>n==='analyze').length,1)
    await open('Gym Membership')
    await status.selectOption('planned')
    await close()
    await btn('Start a new review').click()
    await btn('Cancel').click()
    await has(summary,'Cancellation planned (1)')
    await btn('Start a new review').click()
    await btn('Clear').click()
    await review()
    for (failure of ['network','offline','invalid_selection','incomplete_review','unknown_analysis','unknown_session']) {
      const count = calls.length
      await action('Canva Pro').click()
      if (failure.startsWith('unknown')) {
        await text(p,'review has expired')
        assert.ok(await action('Canva Pro').isDisabled())
        await btn('Start a new review').click()
        await btn('Clear').click()
        if (failure==='unknown_analysis') await review()
      } else {
        await dialog.getByRole('alert').waitFor()
        await pause(100)
        assert.equal(calls.length,count+1)
        await close()
      }
    }
    failure='partial'
    await loc('input[type=file]').setInputFiles('audits/sarvam/fixtures/fixture_c_subscription_2025-06.pdf')
    await btn('Review recurring payments').click()
    await text(p,'We need more information')
    assert.equal(await overview.count(),0)
    assert.equal(await action('Canva Pro').count(),0)
    for (const route of ['offers','bills']) {
      await p.evaluate(r=>location.hash='#/'+r,route)
      await p.getByText(route==='offers'?'Offer Intelligence':'Bill Intelligence',{exact:true}).filter({visible:true}).first().waitFor()
    }
    assert.deepEqual(errors,[])
    console.log(width,'correction, evidence, clear, expiry, failures and navigation passed',calls.length,'mock calls')
  } catch(e) {
    console.log((await loc('body').innerText()).slice(0,400),calls.slice(-5))
    throw e
  } finally { await context.close() }
}

;(async () => {
  const vite = await (await import('vite')).createServer({
    envFile:false, server:{host:'127.0.0.1',port:5198,hmr:false},
  })
  let browser
  try {
    await vite.listen()
    origin = new URL(vite.resolvedUrls.local[0]).origin
    browser = await chromium.launch({channel:'chrome'})
    for (const width of [320,390,768,1024,1440]) await verify(browser,width)
  } finally {
    await browser?.close()
    await vite.close()
  }
})().catch(e=>{ console.error(e); process.exitCode=1 })
