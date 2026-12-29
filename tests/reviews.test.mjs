import test from 'node:test'
import assert from 'node:assert/strict'
import { initialReviews, reviewReducer } from '../src/features/reviews/reviewState.ts'
import { getReviewStatus, getAvailableReviews, getCancellationTracking, getReviewLastUpdated } from '../src/features/reviews/reviewSelectors.ts'

test('independent, empty per-tab state with no authorization assumptions', () => {
  const state = initialReviews()
  assert.deepEqual(getAvailableReviews(state), [])
  assert.equal(getReviewStatus(state,'offers').status,'empty')
  assert.equal(getReviewStatus(state,'subscriptions').authorization,'none')
  assert.equal(getReviewLastUpdated(state,'bills'),null)
  assert.notEqual(state.offers.id,initialReviews().offers.id)
  assert.notEqual(getCancellationTracking(state),getCancellationTracking(initialReviews()))
})

test('clearing scopes and rejects delayed analysis and correction updates', () => {
  const state = initialReviews()
  const pending = {
    type:'update', service:'subscriptions', id:state.subscriptions.id,
    apply: prev=>({...prev,subscriptions:{...prev.subscriptions,busy:'edit'}}),
  }
  const editing=reviewReducer(state,pending)
  assert.equal(getReviewStatus(editing,'subscriptions').status,'recalculating')
  const cleared=reviewReducer(editing,{type:'clear',service:'subscriptions',fresh:initialReviews()})
  assert.equal(cleared.bills,state.bills)
  assert.equal(cleared.offers,state.offers)
  assert.equal(reviewReducer(cleared,pending),cleared)
  const all=reviewReducer(editing,{type:'clear',service:'all',fresh:initialReviews()})
  assert.equal(reviewReducer(all,pending),all)
  assert.notEqual(all.bills.id,state.bills.id)
  assert.notEqual(all.offers.id,state.offers.id)
})

test('read-only summaries preserve null, zero, original evidence and expired snapshots', () => {
  const state=initialReviews()
  state.bills.result={summary:{comparable:false,confirmed_arithmetic_overcharge:'0.00',expected_payable_amount:null},
    based_on_user_corrections:true}
  state.subscriptions.result={complete:true,analysis_id:'synthetic',analysis:{},documents:[
    {transactions:[{excerpt:'original',corrections:[{field:'amount'}]}]}]}
  state.subscriptions.expired=true
  const before=structuredClone(state)
  assert.equal(getReviewStatus(state,'bills').availability,'partial')
  assert.equal(getReviewStatus(state,'bills').corrected,true)
  const status=getReviewStatus(state,'subscriptions')
  assert.equal(status.authorization,'unavailable')
  assert.equal(status.status,'expired')
  assert.equal(status.corrected,true)
  assert.equal(getAvailableReviews(state).length,2)
  assert.deepEqual(state,before)
})

test('malformed result shapes degrade to incomplete instead of throwing', () => {
  const subs = initialReviews()
  subs.subscriptions.result = {complete:true, analysis_id:'synthetic', analysis:{}}
  assert.equal(getReviewStatus(subs,'subscriptions').corrected, false)
  const offers = initialReviews()
  offers.offers.result = {comparison:null}
  assert.equal(getReviewStatus(offers,'offers').status, 'incomplete')
  assert.equal(getReviewStatus(offers,'offers').complete, false)
  const bills = initialReviews()
  bills.bills.result = {}
  assert.equal(getReviewStatus(bills,'bills').status, 'incomplete')
  assert.equal(getReviewStatus(bills,'bills').corrected, false)
})
