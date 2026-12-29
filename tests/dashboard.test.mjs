import test from 'node:test'
import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { initialReviews, reviewReducer } from '../src/features/reviews/reviewState.ts'
import { buildFinancialOverview as build, financialSummary } from '../src/features/dashboard/financialOverview.ts'
import { money, formatINR, difference, sumCosts, nonNegative } from '../src/features/dashboard/money.ts'
import { actionExplanation } from '../src/features/dashboard/actionCopy.ts'
import { displaySubscription, subscriptionReferences } from '../src/features/dashboard/merchantIdentity.ts'
import { effectiveReport } from '../src/features/dashboard/subscriptions.ts'

const data = JSON.parse(execFileSync('python', ['tests/dashboard_responses.py'], {encoding:'utf8', maxBuffer: 4_000_000}))
const canva = 'software:canva pro', prime = 'entertainment:amazon prime'
const intents = overview => overview.actions.map(item => item.navigation.intent)
function all() {
  const state = initialReviews()
  state.offers.result = data.offer
  state.bills.result = data.bill
  Object.assign(state.subscriptions, { result:data.analyze, custom:data.recommendations, target:'800',
    choices:{[canva]:'rarely_used',[prime]:'rarely_used'},
    simulator:{selected:data.manual.selected_ids, value:data.manual} })
  return structuredClone(state)
}
function check(row, expected) {
  for (const [key,value] of Object.entries(expected)) assert.deepEqual(row[key],value,key)
}
function only(service,result) {
  const state = initialReviews()
  state[service].result = result
  return build(state)
}
function reported() {
  const state = all()
  for (const id of [canva,prime]) state.subscriptions.reports.set(id,'completed')
  return state
}

test('Stage 7D verified explanations and normalized merchant names', () => {
  const overview = build(all())
  const explain = intent => actionExplanation(overview.actions.find(x => x.navigation.intent === intent), overview)
  assert.equal(explain('compareOffers'), 'Offer B costs ₹1,199.00 less after financing and additional charges.')
  assert.equal(explain('clarifyCharges'), '₹411.82 in charges requires clarification from your provider.')
  assert.equal(explain('reviewIncrease'), 'Your Canva Pro payment increased from ₹499.00 to ₹599.00, a 20.04% increase.')
  assert.ok(explain('compareOverlap').includes('₹498.00 per month together'))
  assert.ok(explain('continuePlan').includes('monthly subscription spending by ₹898.00'))
  assert.deepEqual(build(reported()).subscription.tracking.completed.subjects, ['amazon prime', 'canva pro'])
  assert.equal(displaySubscription('UPI statement text'), 'Recurring payment')
  assert.equal(displaySubscription('record-3'), 'Recurring payment 4')
  assert.ok(!/canva|amazon/i.test(JSON.stringify(financialSummary(build(reported())))))
})

test('Stage 7D fixture variance and correction use observed months', () => {
  const { subscription } = build(all())
  check(subscription.trend, {previous:'2025-07', latest:'2025-08', direction:'increased', amount:'100.00',
    percent:'4.73', observations:[{subject:'canva pro', amount:'100.00'}]})
  const { subscription: corrected } = only('subscriptions', data.recalculate)
  check(corrected.trend, {direction:'unchanged', amount:'0.00', percent:'0.00', observations:[]})
  assert.equal(only('subscriptions', data.partial).subscription, null)
})

test('01 empty', () => check(build(initialReviews()), {
  facts:[], actions:[], offer:null, bill:null, subscription:null, verifiedRealizedSavings:null,
}))
test('02 effective cost comparison', () => {
  const {offer} = only('offers',data.offer)
  check(offer,{opportunity:'1199.00',lowerCost:'B'})
  assert.deepEqual(offer.options.map(x=>x.effectiveCost),['32498.00','31299.00'])
})
test('03 conditional bill', () => {
  const {bill} = only('bills',data.bill)
  check(bill,{billed:'1354.64',expected:'942.82',disputed:'411.82',confirmed:'0.00',conditional:'411.82'})
  assert.equal(bill.tax.conditional,'62.82')
})
test('04 subscription without personalized plan', () => {
  const {subscription:s} = only('subscriptions',data.analyze)
  check(s,{monthly:'2215.00',annual:'26580.00',historical:'6445.00',likely:5,uncertain:0,plan:null,manual:null})
  assert.equal(s.coverage.length,3)
  assert.ok(s.recommendations.some(item=>item.category==='high_cost'))
  assert.deepEqual(s.observed.map(x=>x.amount),['2115.00','2115.00','2215.00'])
})
test('05 separate periods and classifications', () => {
  const o = build(all())
  assert.equal(o.offer.opportunity,'1199.00')
  assert.equal(o.bill.conditional,'411.82')
  assert.equal(o.subscription.plan.annualSavings,'10776.00')
  assert.ok(!('total' in o))
  assert.equal(o.facts.find(x=>x.classification==='increase').amount,'100.00')
  assert.equal(new Set(o.facts.map(x=>x.id)).size,o.facts.length)
})
test('06 personalized projection', () => {
  const s = build(all()).subscription
  assert.equal(s.target,'800.00')
  check(s.plan,{monthlySavings:'898.00',annualSavings:'10776.00',revisedMonthly:'1317.00',revisedAnnual:'15804.00',
    progressPercent:'112.25',reductionPercent:'40.54'})
})
test('07 manual hypothetical', () => {
  const s = build(all()).subscription
  check(s.manual,{monthlySavings:'1097.00',annualSavings:'13164.00'})
  assert.equal(s.plan.monthlySavings,'898.00')
})
test('08 reported costs do not change plan or become realized', () => {
  const o = build(reported())
  check(o.subscription.tracking.completed,{count:2,monthly:'898.00',annual:'10776.00',verification:'user_reported'})
  assert.equal(o.subscription.plan.monthlySavings,'898.00')
  assert.equal(o.verifiedRealizedSavings,null)
  assert.ok(!intents(o).includes('continuePlan'))
})
test('09 undo', () => {
  const state = reported()
  state.subscriptions.reports.delete(prime)
  check(build(state).subscription.tracking.completed,{monthly:'599.00',annual:'7188.00'})
})
test('10 correction invalidates stale scenarios, preserves compatible tracking', () => {
  const state = reported()
  state.subscriptions.reports.delete(prime)
  state.subscriptions.result = data.recalculate
  const o = build(state)
  check(o.subscription,{monthly:'2115.00',annual:'25380.00',historical:'6345.00',plan:null,manual:null,changes:[]})
  check(o.subscription.tracking.completed,{monthly:'499.00',annual:'5988.00'})
  assert.ok(o.reviews[2].corrected)
})
test('11 corrected bill', () => {
  const o = only('bills',data.editedBill)
  check(o.bill,{expected:'1060.82',disputed:'293.82',confirmed:'0.00'})
  assert.equal(o.bill.tax.conditional,'44.82')
  assert.ok(o.reviews[1].corrected)
})
test('12 corrected offer replaces earlier amount', () => {
  const state = all()
  state.offers.original = data.offer
  state.offers.result = data.editedOffer
  const o = build(state)
  assert.equal(o.offer.options[0].effectiveCost,'33698.00')
  assert.deepEqual(o.facts.filter(f=>f.classification==='purchase').map(f=>f.amount),['2399.00'])
  assert.ok(o.reviews[0].corrected)
})
test('13 expired snapshot', () => {
  const state = all()
  state.subscriptions.expired = true
  const o = build(state)
  assert.ok(o.reviews[2].snapshot)
  check(o.subscription,{monthly:'2215.00',plan:null,manual:null})
  assert.deepEqual(intents(o),['clarifyCharges','compareOffers'])
})
test('14 incomplete review', () => {
  const o = only('subscriptions',data.partial)
  assert.deepEqual(o.facts,[])
  assert.deepEqual(intents(o),['correctInformation'])
})
const clear = (state,service)=>reviewReducer(state,{type:'clear',service,fresh:initialReviews()})
test('15 individual clear', () => {
  const o = build(clear(reported(),'subscriptions'))
  assert.equal(o.subscription,null)
  assert.ok(o.offer && o.bill && !o.facts.some(f=>f.service==='subscriptions'))
})
test('16 global clear', () => check(build(clear(reported(),'all')),{facts:[],actions:[]}))
test('17 exact paise, missing and malformed inputs', () => {
  assert.equal(formatINR('0'),'₹0.00')
  assert.equal(formatINR('123456.78'),'₹1,23,456.78')
  assert.equal(difference('0.01','1.00'),'-0.99')
  assert.equal(sumCosts(['999999999999999999.99','0.01']),'1000000000000000000.00')
  for (const value of [null,undefined,0,NaN,{},'1.001','1e2','',' 0','0.00x']) {
    assert.equal(money(value),null)
    assert.equal(sumCosts(['1',value]),null)
  }
})
test('18 deterministic order with historical renewals suppressed', () => {
  const state = all(), options = {referenceDate:'2026-12-28'}
  const o = build(state,options)
  assert.deepEqual(o,build(state,options))
  assert.ok(!intents(o).includes('reviewRenewal'))
  assert.ok(intents(o).includes('reviewIncrease'))
  assert.ok(o.actions.every((a,i)=>a.reason && (!i || o.actions[i-1].priority<=a.priority)))
  console.log('Fixture actions',intents(o))
})
test('19 no document, credential, narration or backend identifiers in JSON', () => {
  const state = all(), secret = 'PRIVATE-DO-NOT-RELEASE'
  state.offers.result.offer_a.extracted.provider = secret
  state.bills.result.summary.warnings.push(secret)
  const sub = state.subscriptions
  sub.result.analysis_id = secret
  sub.result.analysis.candidates[0].merchant.key = secret
  sub.result.documents[0].transactions[0].narration = secret
  sub.custom.recommendations[0].title = secret
  const json = JSON.stringify(build(state))
  for (const text of [secret,'ACC-1001','Mehta','DM250816','source_excerpt','transaction_id','analysis_id'])
    assert.ok(!json.includes(text))
})
test('20 aggregation is immutable and output detached', () => {
  const state = reported(), before = structuredClone(state)
  const o = build(state)
  assert.deepEqual(o,JSON.parse(JSON.stringify(o)))
  o.subscription.records.length=0
  o.bill.charges.length=0
  assert.deepEqual(state,before)
  assert.deepEqual(build(state),build(before))
})
test('21 pure GST arithmetic', () => {
  const o = only('bills',data.gst)
  check(o.bill.tax,{billed:'200.00',correct:'143.82',conditional:'0.00'})
  check(o.bill,{confirmed:'56.18',conditional:'0.00'})
  assert.deepEqual(intents(o),['checkArithmetic'])
})
test('22 combined arithmetic already included', () => {
  const o = only('bills',data.combined)
  check(o.bill,{confirmed:'43.36',conditional:'411.82',disputed:'455.18'})
  assert.deepEqual(intents(o),['checkArithmetic','clarifyCharges'])
  assert.ok(!JSON.stringify(o).includes('498.54'))
})
test('23 missing price and provider conflict', () => {
  for (const result of [data.missing,data.mismatch]) {
    const o = only('bills',result)
    check(o.bill,{expected:null,disputed:null,conditional:null})
    assert.deepEqual(intents(o),['correctInformation'])
  }
  assert.ok(only('bills',data.mismatch).bill.warnings.providerMismatch)
})
test('24 independent statuses and stale identities', () => {
  const state=all()
  state.subscriptions.reports=new Map([[canva,'planned'],[prime,'requested'],['gone','completed']])
  const o=build(state), t=o.subscription.tracking
  check(t.planned,{monthly:'599.00',annual:'7188.00'})
  check(t.requested,{monthly:'299.00',annual:'3588.00'})
  check(t.completed,{count:0,monthly:null})
  assert.ok(intents(o).includes('manageRequest'))
})
test('25 processing and failed reviews cannot advise from old values', () => {
  for (const busy of ['upload','edit','plan','']) {
    const state=all()
    Object.assign(state.subscriptions,{busy,error:busy?'':'failure'})
    const o=build(state)
    assert.ok(o.reviews[2].snapshot)
    assert.equal(o.subscription.plan,null)
    assert.ok(o.actions.every(a=>a.navigation.service!=='subscriptions'))
  }
})
test('26 invalid response shape and malformed money isolate the affected service', () => {
  const state=all()
  state.bills.result.charge_comparison=null
  state.offers.result.offer_a.calculation.total_payable='100.001'
  const o=build(state)
  assert.equal(o.offer.opportunity,null)
  assert.equal(o.bill,null)
  assert.ok(o.reviews[1].invalid)
  assert.ok(!intents(o).includes('clarifyCharges'))
  assert.equal(o.subscription.plan.monthlySavings,'898.00')
})
test('27 duplicate events are distinct from annual projections and deduplicated by event', () => {
  const state=all()
  const sub=state.subscriptions
  sub.custom=undefined
  sub.result.analysis=data.duplicate
  const report=structuredClone(data.duplicateReport)
  report.one_time_opportunities.push(report.one_time_opportunities[0])
  sub.result.recommendations=report
  const o=build(state)
  const events=o.facts.filter(f=>f.classification==='duplicate')
  assert.equal(events.length,1)
  check(events[0],{amount:'100.00',period:'once',verification:'possible'})
  assert.equal(o.subscription.annual,'1200.00')
  assert.equal(intents(o).filter(x=>x==='checkDuplicate').length,1)
})
test('28 protected, essential and dismissed actions', () => {
  const state=all()
  const sub=state.subscriptions
  sub.dismissed=sub.custom.recommendations.filter(x=>['price_increase','rarely_used'].includes(x.category))
  assert.ok(!intents(build(state)).includes('reviewIncrease'))
  assert.ok(!intents(build(state)).includes('continuePlan'))
  sub.dismissed=[]
  sub.choices[prime]='essential'
  sub.choices[canva]='protected'
  const o=build(state)
  assert.equal(o.subscription.plan,null)
  assert.deepEqual(intents(o),['clarifyCharges','compareOffers'])
})
test('29 upcoming alerts require a valid reference date and a near-term estimate', () => {
  const state=all()
  const item=state.subscriptions.custom.alerts.find(x=>x.category==='upcoming_renewal')
  const due=item.estimated_renewal
  for (const referenceDate of [undefined,'2025-02-30','2025-01-01','2026-12-28'])
    assert.ok(!intents(build(state,{referenceDate})).includes('reviewRenewal'))
  assert.ok(intents(build(state,{referenceDate:due})).includes('reviewRenewal'))
})
test('30 overlap alternatives stay in one comparison and do not change the plan', () => {
  const state=all()
  const o=build(state)
  const overlap=o.subscription.recommendations.find(x=>x.category==='overlap')
  assert.equal(overlap.alternatives.length,2)
  assert.ok(overlap.alternatives.every(x=>x.mutuallyExclusive))
  assert.equal(intents(o).filter(x=>x==='compareOverlap').length,1)
  assert.equal(o.subscription.plan.monthlySavings,'898.00')
  state.subscriptions.reports.set(prime,'completed')
  assert.ok(!intents(build(state)).includes('compareOverlap'))
})
test('31 negative comparison and missing tracked costs cannot become positive opportunities', () => {
  const state=reported()
  state.offers.result.comparison.total_difference='-1199.00'
  state.subscriptions.result.analysis.candidates.find(c=>c.subscription_id===prime).normalized_monthly_estimate=null
  const o=build(state)
  check(o.offer,{difference:'-1199.00',opportunity:null,lowerCost:null})
  check(o.subscription.tracking.completed,{monthly:null,annual:'10776.00'})
})
test('32 minimal explanation summary omits local identifiers and retains limitations', () => {
  const state=reported()
  const summary=financialSummary(build(state))
  const json=JSON.stringify(summary)
  for (const value of [state.subscriptions.id,state.bills.id,state.offers.id,'canva','prime','transaction'])
    assert.ok(!json.includes(value))
  assert.ok(summary.facts.every(f=>f.limitation && f.verification && f.availability))
  assert.equal(summary.verifiedRealizedSavings,null)
  assert.deepEqual(financialSummary(build(clear(state,'all'))).facts,[])
})
test('33 stale plan derives recommendations from the same report the page renders', () => {
  const state = all()
  state.subscriptions.target = '900' // custom plan was generated for target 800
  const o = build(state)
  assert.equal(o.subscription.plan, null)
  assert.ok(o.subscription.warnings.planUnavailable)
  assert.equal(effectiveReport(state.subscriptions), state.subscriptions.custom)
  assert.ok(o.subscription.recommendations.some(item => item.category === 'rarely_used'))
})
test('34 offer headline gap must agree with the effective costs', () => {
  const state = all()
  state.offers.result.comparison.total_difference = '100.00'
  state.offers.result.comparison.potential_savings = '100.00'
  const o = build(state)
  assert.equal(o.offer.opportunity, null)
  assert.deepEqual(o.facts.filter(f => f.classification === 'purchase'), [])
  assert.ok(intents(o).includes('correctInformation'))
  assert.ok(!intents(o).includes('compareOffers'))
})
test('35 malformed negative totals become unavailable, never published amounts', () => {
  const billState = all()
  billState.bills.result.summary.confirmed_arithmetic_overcharge = '-1.00'
  const billOverview = build(billState)
  assert.equal(billOverview.bill.confirmed, null)
  assert.equal(billOverview.bill.conditional, null)
  assert.ok(!billOverview.facts.some(f => f.service === 'bills' && f.amount?.startsWith('-')))
  const subState = all()
  subState.subscriptions.result.analysis.normalized_monthly = '-2215.00'
  const subOverview = build(subState)
  assert.equal(subOverview.subscription.monthly, null)
  assert.equal(subOverview.facts.find(f => f.classification === 'current').availability, 'unavailable')
  assert.equal(nonNegative('-0.01'), null)
  assert.equal(nonNegative('0.00'), '0.00')
  assert.equal(nonNegative('411.82'), '411.82')
})
test('36 same-subject same-date increases keep unique fact ids', () => {
  const state = all()
  const changes = state.subscriptions.result.analysis.findings.observed_changes
  const extra = structuredClone(changes[0])
  extra.current = '700.00'
  changes.push(extra)
  const increases = build(state).facts.filter(f => f.classification === 'increase')
  assert.equal(increases.length, 2)
  assert.deepEqual(increases.map(f => f.amount), ['100.00', '201.00'])
  assert.equal(new Set(increases.map(f => f.id)).size, 2)
})
test('37 unnamed records number sequentially from the first unknown payment', () => {
  const cand = (id, key, category) => ({subscription_id: id, merchant: {key, category}, confidence: 'strong',
    annual_projection: '1200.00', normalized_monthly_estimate: '100.00', observations: [], frequency: 'monthly', renewal: null})
  const refs = subscriptionReferences({candidates: [
    cand('video:netflix', 'netflix', 'video'),
    cand('x:aaa unknown', 'aaa unknown', 'x'),
    cand('y:zzz unknown', 'zzz unknown', 'y')], excluded_ids: []})
  assert.equal(refs.get('video:netflix').ref, 'netflix')
  assert.equal(displaySubscription(refs.get('x:aaa unknown').ref), 'Recurring payment 1')
  assert.equal(displaySubscription(refs.get('y:zzz unknown').ref), 'Recurring payment 2')
})
test('38 zero purchase/arithmetic/conditional amounts publish no facts', () => {
  const tieResult = structuredClone(data.offer)
  tieResult.offer_a.calculation.total_payable = '31299.00'
  tieResult.comparison.total_difference = '0.00'
  tieResult.comparison.potential_savings = '0.00'
  tieResult.comparison.cheaper_offer = null
  const tie = only('offers', tieResult)
  assert.equal(tie.offer.opportunity, '0.00')
  assert.deepEqual(tie.facts, [])
  assert.deepEqual(only('bills', data.gst).facts.map(f => f.classification), ['arithmetic'])
  assert.deepEqual(only('bills', data.bill).facts.filter(f => f.service === 'bills').map(f => f.classification), ['conditional'])
})
