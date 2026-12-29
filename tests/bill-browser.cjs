const assert = require('node:assert/strict')
const { execFileSync } = require('node:child_process')

module.exports = async function billBrowser({page,addBillFiles,has,capture}) {
  const p = await page('bills',320)
  const pageErrors = []
  p.on('pageerror', error => pageErrors.push(error.message))
  const bill = p.locator('.bill-page')
  const check = p.getByTestId('analyze-bill-button')
  const agreement = p.getByLabel('Service agreement',{exact:true})
  const invoice = p.getByLabel('Current invoice',{exact:true})
  const agreementButton = p.getByRole('button',{name:'Choose file for service agreement'})
  const invoiceButton = p.getByRole('button',{name:'Choose file for current invoice'})
  const widths = [320,390,768,1024,1440]

  async function checkLayout(stage) {
    for (const width of widths) {
      await p.setViewportSize({width,height:850})
      const overflow = await bill.evaluate(node => ({
        document: document.documentElement.scrollWidth - document.documentElement.clientWidth,
        page: node.scrollWidth - node.clientWidth,
        panels: [...node.querySelectorAll('.bill-panel,.bill-upload-slot')]
          .filter(panel => panel.scrollWidth > panel.clientWidth + 1)
          .map(panel => panel.getAttribute('aria-labelledby') || panel.className),
      }))
      assert.ok(overflow.document <= 1 && overflow.page <= 1 && overflow.panels.length === 0,
        `${stage} at ${width}px: ${JSON.stringify(overflow)}`)
      const target = stage === 'results' ? p.locator('#bill-summary-heading') : check
      const box = await target.boundingBox()
      assert.ok(box.x >= 0 && box.x + box.width <= width, `${stage} target at ${width}px`)
      if (width === 320 || width === 1440) {
        if (stage === 'results') await target.evaluate(heading => heading.scrollIntoView({block:'start'}))
        await capture(p,`bill-${stage}-${width}`)
      }
      console.log(`PASS bill ${stage} at ${width}px`)
    }
  }

  try {
    await p.emulateMedia({reducedMotion:'reduce'})
    await p.getByRole('heading',{name:'Make sure your bill matches what you agreed.'}).waitFor()
    assert.ok(await check.isDisabled())
    await checkLayout('upload')
    await p.setViewportSize({width:320,height:850})
    await bill.getByRole('link',{name:'Back to overview'}).focus()
    await p.keyboard.press('Tab')
    assert.ok(await agreementButton.evaluate(button =>
      button === document.activeElement && getComputedStyle(button).outlineStyle === 'solid'))
    const chooser = p.waitForEvent('filechooser')
    await p.keyboard.press('Enter')
    await (await chooser).setFiles({name:'notes.txt',mimeType:'text/plain',buffer:Buffer.from('invalid')})
    await has(bill.getByRole('alert'),'Unsupported file type')
    assert.equal(await agreement.getAttribute('aria-invalid'),'true')
    await agreement.setInputFiles({name:'empty.pdf',mimeType:'application/pdf',buffer:Buffer.alloc(0)})
    await has(bill.getByRole('alert'),'This file is empty')
    await agreement.setInputFiles({name:'large.pdf',mimeType:'application/pdf',buffer:Buffer.alloc(10 * 1024 * 1024 + 1)})
    await has(bill.getByRole('alert'),'This file exceeds 10 MB. Choose a smaller file.')
    await invoice.setInputFiles({name:`invoice-${'long'.repeat(45)}.pdf`,mimeType:'application/pdf',buffer:Buffer.from('%PDF fixture')})
    await has(bill.locator('#bill-check-status'),'Add your service agreement')
    assert.ok(await check.isDisabled())
    await checkLayout('validation')
    await p.setViewportSize({width:320,height:850})
    await p.getByRole('button',{name:'Remove current invoice file'}).click()
    assert.ok(await invoiceButton.evaluate(button => button === document.activeElement))
    await addBillFiles(p)
    assert.ok(await check.isEnabled())
    assert.equal(await bill.getByRole('alert').count(),0)

    let release
    const gate = new Promise(resolve => {release = resolve})
    const endpoint = '**/api/bills/analyze'
    await p.route(endpoint,async route => {
      await gate
      await route.fulfill({status:503,json:{detail:'Fixture failure'}})
    }, {times:1})
    await check.click()
    await p.getByRole('button',{name:'Checking your bill…'}).waitFor()
    assert.ok(await check.isDisabled())
    assert.ok(await agreement.isDisabled())
    assert.ok(await invoice.isDisabled())
    assert.equal(await p.getByRole('button',{name:/Remove .* file/}).count(),2)
    assert.ok(await p.getByRole('button',{name:'Remove current invoice file'}).isDisabled())
    await has(bill.locator('#bill-check-status'),'Reading your documents and comparing charges')
    try { await checkLayout('loading') } finally { release() }
    await bill.getByTestId('bill-error').waitFor()
    await has(bill.getByTestId('bill-error'),'Check your files and connection before trying again')
    assert.ok(await check.isEnabled())
    await checkLayout('error')

    await check.click()
    const summary = bill.getByRole('region',{name:'Billed versus expected'})
    await summary.waitFor()
    await has(summary,'₹1,354.64','₹942.82','Potentially disputed amount','₹411.82','Confirmed arithmetic overcharge','₹0.00')
    await has(bill.getByRole('region',{name:'Findings'}),'Conditional','Evidence')
    await p.getByRole('heading',{name:'Explain this result'}).waitFor()
    await bill.getByText('Original agreement figures',{exact:true}).click()
    await has(bill.getByRole('region',{name:'Supporting document evidence'}),'Fiber 100 Mbps plan','₹799.00')
    await checkLayout('results')

    await p.setViewportSize({width:320,height:850})
    const chargeTable = bill.locator('.bill-table-scroll')
    await chargeTable.focus()
    await p.keyboard.press('ArrowRight')
    await p.waitForFunction(() => document.activeElement.scrollLeft > 0)

    const python = process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python'
    const fixtures = JSON.parse(execFileSync(python,['tests/dashboard_responses.py'],{encoding:'utf8'}))
    async function checkFixture(fixture) {
      await p.getByRole('button',{name:'Clear bill review'}).click()
      await p.getByRole('dialog').getByRole('button',{name:'Clear',exact:true}).click()
      await addBillFiles(p)
      await p.route(endpoint,route => route.fulfill({json:fixture}),{times:1})
      await check.click()
      await summary.waitFor()
    }
    await checkFixture(fixtures.combined)
    await has(summary,'Confirmed arithmetic overcharge','The net difference already includes invoice errors.')
    await checkFixture(fixtures.mismatch)
    await has(summary,'Comparison unavailable')
    assert.equal(await summary.getByText('Potentially disputed amount',{exact:true}).count(),0)
    await checkFixture(fixtures.missing)
    await has(bill.getByRole('region',{name:'Findings'}),'Uncertain')
    assert.deepEqual(pageErrors,[])
  } finally {
    await p.close()
  }
}
