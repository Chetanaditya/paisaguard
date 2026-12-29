const assert = require('node:assert/strict')
const path = require('node:path')

module.exports = function dashboardBrowser(page, has, width, shots) {
  const dashboard = page.locator('.pg-dashboard')
  const filenames = {
    empty: '01-empty-dashboard', offer: '02-offer-only', bill: '03-bill-only',
    subscription: '04-subscription-only', plan: '05-all-services-dashboard',
    tracking: '09-cancellation-tracking', corrected: '10-corrected-dashboard',
    expired: '13-expired-review',
  }
  async function capture(name, locator) {
    if (!shots) return
    const options = { path: path.join(shots, name + '.png'), animations: 'disabled' }
    if (locator) await locator.screenshot(options)
    else await page.screenshot({ ...options, fullPage: true })
  }
  async function verify(stage, values = []) {
    const requests = []
    const count = request => {
      if (request.method() === 'POST' && request.url().endsWith('/analyze')) requests.push(request)
    }
    page.on('request', count)
    try {
      await check(stage, values)
      assert.equal(requests.length, 0, 'unexpected analysis while viewing ' + stage)
    } finally {
      page.off('request', count)
    }
  }
  async function check(stage, values) {
    if (stage === 'empty') {
      await page.getByTestId('active-reviews-empty').waitFor()
      assert.equal(await page.locator('[data-testid^="service-card-"]').count(), 3)
      await page.getByRole('heading', { name: 'Every rupee deserves a second look.' }).waitFor()
      await page.getByRole('heading', { name: 'Your financial clarity starts here.' }).waitFor()
      await page.getByRole('button', { name: 'Start a review' }).waitFor()
      await has(dashboard, 'Compare offers, uncover unnecessary charges and take control of recurring expenses.',
        'Illustrative example', 'Not based on your documents', 'PDF, PNG, JPG or WEBP', 'Two quotations',
        'agreement or plan confirmation', 'Bank or card statements')
      for (const [label, route] of [['Compare offers', 'offers'], ['Check a bill', 'bills'],
        ['Review subscriptions', 'subscriptions']]) {
        assert.equal(await dashboard.getByRole('link', { name: label }).getAttribute('href'), '#/' + route)
      }
      assert.equal(await dashboard.locator('.pg-chart').count(), 0)
      assert.ok(!(await page.locator('main').innerText()).includes('₹0.00'))
    } else {
      await dashboard.getByRole('heading', { name: 'Your financial overview' }).waitFor()
      await has(dashboard, ...values)
      assert.ok(!/DM250816|ACC-1001|Money saved|498\.54/.test(await dashboard.innerText()))
    }
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth
      ? Array.from(document.querySelectorAll('body *')).filter(node => node.getBoundingClientRect().right > innerWidth + 1)
        .slice(0, 8).map(node => [node.tagName, String(node.className), Math.round(node.getBoundingClientRect().right)])
      : null)
    assert.equal(overflow, null, stage + ' overflow ' + JSON.stringify(overflow))
    const cards = await dashboard.locator('.pg-highlights article').evaluateAll(nodes => nodes.map(node => {
      const {left, right, top, bottom} = node.getBoundingClientRect()
      return {left, right, top, bottom, clipped: node.scrollWidth > node.clientWidth + 1}
    }))
    for (const [index, card] of cards.entries()) {
      assert.equal(card.clipped, false, 'clipped card in ' + stage)
      assert.ok(cards.slice(index + 1).every(other =>
        card.right <= other.left + 1 || card.left >= other.right - 1 ||
        card.bottom <= other.top + 1 || card.top >= other.bottom - 1), 'overlapping cards in ' + stage)
    }
    if (width === 1366 && filenames[stage]) await capture(filenames[stage])
    if (stage === 'plan') {
      if (width === 375) await capture('11-mobile-dashboard')
      if (width === 768) await capture('12-tablet-dashboard')
      if (width === 1366) {
        await capture('06-priority-actions', dashboard.locator('[aria-labelledby="priority-heading"]'))
        await capture('07-personalized-savings', dashboard.locator('.pg-plan'))
        await capture('08-spending-trend', dashboard.locator('[aria-labelledby="trend-heading"]'))
      }
    }
  }
  async function keyboardAndLayout() {
    const expand = dashboard.getByRole('button', { name: 'View all actions' })
    await expand.focus()
    await page.keyboard.press('Space')
    const collapse = dashboard.getByRole('button', { name: 'Show fewer actions' })
    assert.equal(await collapse.getAttribute('aria-expanded'), 'true')
    assert.equal(await collapse.evaluate(node => node.matches(':focus-visible')), true)
    await page.keyboard.press('Enter')
    assert.equal(await expand.getAttribute('aria-expanded'), 'false')
    assert.equal(await dashboard.locator('h1').count(), 1)
    const link = dashboard.locator('#priority-actions').getByRole('link', { name: 'Review disputed charges' })
    assert.equal(await link.evaluate(node => getComputedStyle(node).gridColumnStart), width >= 640 ? '4' : '2')
    await link.focus()
    await page.keyboard.press('Enter')
    await page.locator('#bill-findings-heading:focus').waitFor()
    await page.goBack()
    await dashboard.waitFor()
    assert.ok(await link.evaluate(node => document.activeElement === node))
    await page.goForward()
    await page.locator('#bill-findings-heading:focus').waitFor()
    await page.goBack()
    await dashboard.waitFor()
  }
  return { verify, keyboardAndLayout, dashboard }
}

module.exports.isolated = async function isolated({page,submit,upload,has,path,shots}) {
  const { execFileSync } = require('node:child_process')
  const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
  const responses = JSON.parse(execFileSync(python, ['tests/dashboard_responses.py'], {encoding:'utf8'}))
  const p = await page('bills')
  const dash = module.exports(p,has,1366,shots)
  let result = responses.bill
  let status = 200
  let calls = 0
  await p.route('**/api/**/analyze', async route => {
    if (route.request().method() !== 'POST') return route.continue()
    calls++
    await route.fulfill({status, json:result})
  })
  const open = route => p.evaluate(route => { location.hash = '#/' + route },route)
  async function bill() {
    for (const file of ['b_discrepancy_agreement','b_discrepancy_invoice'])
      await p.locator('input[type=file]').first().setInputFiles(path+file+'.pdf')
    await submit(p,'Analyze Bill','analyze')
    await open('')
  }
  async function clear(label, remaining = false) {
    await p.getByRole('button',{name:label,exact:true}).click()
    await p.getByRole('dialog').getByRole('button',{name:'Clear',exact:true}).click()
    const route = label.includes('subscription') ? 'subscriptions' : label.includes('offer') ? 'offers' : 'bills'
    await p.waitForURL('**/#/' + route)
    await open('')
    if (remaining) await dash.dashboard.getByRole('heading', {name:'Your financial overview'}).waitFor()
    else await p.getByTestId('active-reviews-empty').waitFor()
  }
  try {
    await bill()
    await dash.verify('bill',['₹1,354.64','₹942.82','₹411.82','₹0.00'])
    assert.equal(await dash.dashboard.locator('.pg-highlights article').count(),1)
    await clear('Start a new bill review')
    result = responses.combined
    await open('bills')
    await bill()
    await dash.verify('combined',['₹455.18','₹43.36','₹411.82'])
    const targets = require('./navigation-targets.cjs')(p,1366,undefined,has)
    await targets.visit(targets.priority('Check billing error'),p.locator('#bill-tax-heading'))
    await targets.visit(targets.priority('Review disputed charges'),p.locator('#bill-findings-heading'))
    await targets.priority('Check billing error').click()
    await p.locator('#bill-tax-heading:focus').waitFor()
    await p.getByRole('button',{name:'Clear bill review',exact:true}).click()
    await p.getByRole('dialog').getByRole('button',{name:'Clear',exact:true}).click()
    await p.goBack()
    await p.getByRole('heading',{name:'Every rupee deserves a second look.'}).and(p.locator(':focus')).waitFor()
    await p.goForward()
    await p.getByText('That finding is no longer available here.',{exact:false}).waitFor()
    assert.equal(await p.locator('#bill-tax-heading').count(),0)
    await p.goBack()
    result = responses.partial
    await open('subscriptions')
    await upload(p)
    await open('')
    await dash.verify('incomplete',['Details needed','Fill in missing review details'])
    assert.equal(await dash.dashboard.locator('.pg-highlights article').count(),0)
    await clear('Start a new subscription review')
    result = responses.analyze
    await open('subscriptions')
    await upload(p)
    await open('')
    await dash.verify('subscription',['35 transactions','₹2,215.00','₹26,580.00','₹6,445.00'])
    assert.equal(await dash.dashboard.locator('.pg-highlights article').count(),1)
    await p.reload()
    await dash.verify('empty')
    assert.equal(calls,4)
    await p.setViewportSize({width:320,height:700})
    for (const observed of [
      {'2025-02':'0.00'},
      {'2025-02':'0.00', '2025-04':'20.00'},
      Object.fromEntries(Array.from({length:12},(_,i) =>
        ['2025-' + String(i+1).padStart(2,'0'), i===1 ? '1000000000000000.00' : '0.00'])),
    ]) {
      result = structuredClone(responses.analyze)
      result.analysis.observed_by_month = observed
      if (Object.keys(observed).length === 12) result.analysis.normalized_monthly = '1000000000000000.00'
      await open('subscriptions')
      await upload(p)
      await open('')
      await dash.verify('chart-edges',['₹0.00'])
      const rows = dash.dashboard.locator('.pg-chart li')
      assert.equal(await rows.count(),Object.keys(observed).length)
      if (Object.keys(observed).length === 12) {
        await has(dash.dashboard.locator('.pg-highlights strong'),'₹1,00,00,00,00,00,00,000.00')
        await has(rows.nth(1),'Feb 2025','₹1,00,00,00,00,00,00,000.00')
        await has(rows.first(),'Jan 2025','₹0.00')
      } else if (Object.keys(observed).length === 2) {
        assert.ok(!(await dash.dashboard.locator('.pg-chart').innerText()).includes('Mar 2025'))
      } else {
        assert.equal(await rows.locator('.pg-track').count(),0)
      }
      await clear('Start a new subscription review')
    }
    assert.equal(calls,7)
    result = responses.analyze
    await open('subscriptions')
    await upload(p)
    result = responses.bill
    await open('bills')
    await bill()
    await dash.verify('bill-and-subscription',['₹411.82','₹2,215.00'])
    assert.equal(await dash.dashboard.locator('.pg-highlights article').count(),2)
    await clear('Start a new bill review',true)
    result = responses.offer
    await open('offers')
    for (const file of ['a_smartphone_quotation','b_smartphone_quotation'])
      await p.locator('input[type=file]').first().setInputFiles(path+file+'.pdf')
    await submit(p,'Compare Offers','analyze')
    await open('')
    await dash.verify('offer-and-subscription',['₹1,199.00','₹2,215.00'])
    assert.equal(await dash.dashboard.locator('.pg-highlights article').count(),2)
    await open('bills')
    status = 503
    result = {detail:'Synthetic request failure'}
    for (const file of ['b_discrepancy_agreement','b_discrepancy_invoice'])
      await p.locator('input[type=file]').first().setInputFiles(path+file+'.pdf')
    const rejected = p.waitForResponse(response => response.url().endsWith('/bills/analyze') && response.status() === 503)
    await p.getByRole('button',{name:'Analyze Bill',exact:true}).click()
    await rejected
    await open('')
    await p.getByText('Unable to finish the last update').waitFor()
    await dash.verify('failed-bill',['₹1,199.00','₹2,215.00'])
    assert.equal(await dash.dashboard.getByRole('heading',{name:'Bill amount in question'}).count(),0)
    await p.emulateMedia({reducedMotion:'reduce'})
    const price = targets.priority('Investigate price increase for Canva Pro')
    const exactPrice = p.locator('.history summary').filter({hasText:'Canva Pro'})
    await price.click()
    await exactPrice.and(p.locator(':focus')).waitFor()
    assert.equal(await exactPrice.evaluate(node => node.getAnimations().length),0)
    await p.locator('#plan-editor').getByLabel('Canva Pro preference',{exact:true}).selectOption('protected')
    await p.goBack()
    await p.getByRole('heading',{name:'Your financial overview'}).and(p.locator(':focus')).waitFor()
    assert.equal(await price.count(),0)
    await p.goForward()
    await p.getByText('That finding is no longer available here.',{exact:false}).waitFor()
    assert.equal(await exactPrice.and(p.locator(':focus')).count(),0)
    assert.equal(calls,11)
    console.log('PASS dashboard isolated financial states, individual clearing and refresh. Intercepted analysis requests:', calls)
  } finally { await p.close() }
}
