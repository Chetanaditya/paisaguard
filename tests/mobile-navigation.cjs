const assert = require('node:assert/strict')

module.exports = async function mobileAudit({page, submit, has, path}) {
  const p = await page('offers', 320)
  try {
    for (const file of ['a_smartphone_quotation', 'b_smartphone_quotation'])
      await p.locator('input[type=file]').first().setInputFiles(path + file + '.pdf')
    await submit(p, 'Compare my offers', 'analyze')
    await p.evaluate(() => { location.hash = '#/' })
    const dashboard = p.locator('.pg-dashboard')
    await has(dashboard, '₹1,199.00')
    const clearAll = p.getByRole('button', {name:'Clear all financial reviews'})
    const nav = p.getByRole('navigation', {name:'Primary mobile'})
    // Keyboard focus uses the browser's own scrolling behavior here.
    const covered = []
    for (const [width, height] of [[320,700],[375,850],[390,844],[412,915],[768,1024]]) {
      await p.setViewportSize({width,height})
      await p.evaluate(() => { scrollTo(0,0); document.getElementById('main-content').focus({preventScroll:true}) })
      assert.equal((await nav.boundingBox()).y + (await nav.boundingBox()).height, height)
      let reachedFooter = false
      const blocked = []
      for (let i = 0; i < 24; i++) {
        await p.keyboard.press('Tab')
        const focused = await p.evaluate(async () => {
          await new Promise(requestAnimationFrame)
          const el = document.activeElement
          const bounds = el.getBoundingClientRect()
          const bar = document.querySelector('nav[aria-label="Primary mobile"]').getBoundingClientRect()
          const header = document.querySelector('[data-app-header]').getBoundingClientRect()
          return { text: el.textContent.trim(), covered: bounds.bottom > bar.top + 1 || bounds.top < header.bottom - 1,
            content: !!el.closest('main, footer') }
        })
        if (focused.content && focused.covered) blocked.push(focused.text)
        if (focused.text === 'Clear all financial reviews') { reachedFooter = true; break }
      }
      assert.ok(reachedFooter, 'footer is in the keyboard sequence')
      // Independently prove the controls are usable after explicit scrolling.
      await clearAll.evaluate(el => el.scrollIntoView({block:'center',behavior:'instant'}))
      await clearAll.click()
      await p.getByRole('dialog').getByRole('button', {name:'Cancel'}).click()
      await p.getByRole('dialog').waitFor({state:'hidden'})
      await p.getByRole('button', {name:/menu/i}).first().click()
      const drawer = p.getByRole('navigation', {name:'Mobile', exact:true})
      await drawer.waitFor()
      await p.getByRole('button', {name:'Close navigation menu', exact:true}).last().click()
      await drawer.waitFor({state:'hidden'})
      assert.ok(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
      covered.push({width,height,blocked})
    }
    console.log('Mobile viewport audit:', JSON.stringify(covered))
    if (process.env.PG_MOBILE_EXPECT_CLEAR === '1') {
      assert.ok(covered.every(result => result.blocked.length === 0), 'keyboard focus is obscured by bottom navigation')
      await p.setViewportSize({width:320,height:700})
      const initialHeight = (await nav.boundingBox()).height
      await nav.evaluate(node => { node.style.paddingBottom = '24px' })
      await p.waitForFunction(height => {
        const nav = document.querySelector('[data-app-bottom-nav]')
        return nav.getBoundingClientRect().height >= height + 24 &&
          getComputedStyle(document.documentElement).getPropertyValue('--app-nav-height') === nav.getBoundingClientRect().height + 'px'
      }, initialHeight)
      await p.evaluate(() => scrollTo(0,document.documentElement.scrollHeight))
      assert.ok((await clearAll.boundingBox()).y + (await clearAll.boundingBox()).height < (await nav.boundingBox()).y)
      await clearAll.click()
      await p.getByRole('dialog').getByRole('button',{name:'Cancel'}).click()
      console.log('Mobile viewport audit: simulated 24 px bottom inset measured and footer control reachable')
    }
  } finally {
    await p.close()
  }
}
