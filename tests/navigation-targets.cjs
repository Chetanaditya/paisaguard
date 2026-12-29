const assert = require('node:assert/strict')
const path = require('node:path')

module.exports = function navigationTargets(page, width, shots, has) {
  const dashboard = page.locator('.pg-dashboard')
  const priorities = dashboard.locator('#priority-actions')
  async function capture(name, locator) {
    if (!shots) return
    const options = {path:path.join(shots,name+'.png'), animations:'disabled'}
    if (locator) await locator.screenshot(options)
    else await page.screenshot(options)
  }
  async function focused(target) {
    await target.and(page.locator(':focus')).waitFor()
    assert.ok(await target.evaluate(node => {
      const bounds = node.getBoundingClientRect()
      const header = document.querySelector('[data-app-header]').getBoundingClientRect()
      const bar = document.querySelector('[data-app-bottom-nav]').getBoundingClientRect()
      const bottom = bar.height ? bar.top : innerHeight
      return bounds.top >= header.bottom - 1 && Math.min(bounds.bottom, bounds.top + 40) <= bottom + 1
    }), 'Destination focus is outside the unobstructed viewport')
  }
  async function visit(link, target, {shot, headerReturn = false, repeat = false} = {}) {
    const posts = []
    const post = request => { if (request.method() === 'POST') posts.push(new URL(request.url()).pathname) }
    page.on('request',post)
    try {
      await link.evaluate(node => node.scrollIntoView({block:'center',behavior:'instant'}))
      await link.evaluate(node => {
        node.addEventListener('click', () => { window.dashboardActivationScroll = scrollY }, {once:true})
      })
      if (repeat) await link.evaluate(node => { node.click(); node.click() })
      else await link.click()
      await focused(target)
      const scroll = await page.evaluate(() => window.dashboardActivationScroll)
      assert.match(new URL(page.url()).hash, /^#\/(offers|bills|subscriptions)$/)
      if (shot) await capture(shot)
      if (headerReturn) await page.getByRole('link',{name:'Back to overview'}).click()
      else await page.goBack()
      await focused(link)
      const restored = await page.evaluate(() => scrollY)
      assert.ok(Math.abs(restored - scroll) < 30, `Dashboard scroll for ${await link.innerText()} was ${restored}, expected ${scroll}`)
      assert.deepEqual(posts,[], 'navigating caused an API POST')
    } finally {
      page.off('request',post)
    }
  }
  const priority = name => priorities.getByRole('link',{name,exact:true})
  async function all() {
    const price = priority('Investigate price increase for Canva Pro')
    const priceSummary = page.locator('.history summary').filter({hasText:'Canva Pro'})
    await has(priorities,'Offer B costs ₹1,199.00 less','₹411.82 in charges requires clarification',
      'Your Canva Pro payment increased from ₹499.00 to ₹599.00, a 20.04% increase.',
      'reduce monthly subscription spending by ₹898.00')
    const trend = dashboard.locator('[aria-labelledby="trend-heading"]')
    await has(trend,'increased by ₹100.00 (4.73%)','Your Canva Pro payment increased by ₹100.00 during the same period.')
    if (width === 1366) {
      await capture('01-dashboard-actions', dashboard.locator('[aria-labelledby="priority-heading"]'))
      await capture('06-spending-trend-explanation',trend)
    }
    if (width === 375) await capture('09-mobile-dashboard')
    if (width === 768) await capture('11-tablet-dashboard')
    await visit(priority('Compare total costs'),page.locator('#offer-summary-heading'),
      {shot:width===1366 ? '02-offer-target-navigation' : null, repeat:true})
    await visit(priority('Review disputed charges'),page.locator('#bill-findings-heading'),
      {shot:width===1366 ? '03-bill-target-navigation' : null})
    await page.evaluate(() => {
      const links = [...document.querySelectorAll('#priority-actions a')]
      links.find(link => link.textContent.trim() === 'Compare total costs').click()
      links.find(link => link.textContent.trim() === 'Review disputed charges').click()
    })
    await focused(page.locator('#bill-findings-heading'))
    await page.goBack()
    await focused(priority('Review disputed charges'))
    await visit(price,priceSummary,{shot:width===1366 ? '04-price-increase-navigation' :
      width===375 ? '10-mobile-navigation' : null, headerReturn:true})
    await price.click()
    await focused(priceSummary)
    assert.ok(await priceSummary.evaluate(node => node.parentElement.open))
    await has(priceSummary.locator('..'),'Payment changed from ₹499.00 to ₹599.00')
    await page.goBack()
    await focused(price)
    await visit(priority('View savings plan for Amazon Prime and Canva Pro'),page.locator('#plan-result'),
      {shot:width===1366 ? '05-savings-plan-navigation' : null})
    await dashboard.getByRole('button',{name:'View all actions'}).click()
    const overlap = priorities.getByRole('link',{name:/Compare alternatives for/})
    await has(priorities,'₹498.00 per month together')
    const alternatives = page.locator('.insights summary').filter({hasText:'Compare alternatives'})
    await visit(overlap,alternatives)
    assert.equal(await dashboard.getByRole('button',{name:'Show fewer actions'}).getAttribute('aria-expanded'),'true')
    await dashboard.getByRole('button',{name:'Show fewer actions'}).click()
  }
  async function tracking() {
    const tracking = dashboard.locator('[aria-labelledby="tracking-heading"]')
    await has(tracking,'Amazon Prime','Canva Pro','₹898.00 monthly','₹10,776.00 annualized')
    if (width === 1366) await capture('07-cancellation-tracking',tracking)
    await visit(tracking.getByRole('link',{name:'Manage cancellation tracking'}),page.locator('#subscription-tracking'))
  }
  async function corrected() {
    await has(priorities,'Offer B costs ₹2,399.00 less','₹293.82 in charges requires clarification')
    const trend = dashboard.locator('[aria-labelledby="trend-heading"]')
    await has(trend,'Subscription spending stayed the same')
    assert.ok(!(await trend.innerText()).includes('4.73%'))
    await has(dashboard.locator('[aria-labelledby="tracking-heading"]'),'Canva Pro','₹499.00 monthly','₹5,988.00 annualized')
    if (width === 1366) {
      await capture('08-corrected-dashboard',dashboard)
    }
  }
  return {all, tracking, corrected, capture, priority, focused, visit}
}
