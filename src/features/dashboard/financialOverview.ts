import type { Reviews, Service } from '../reviews/reviewState'
import { getReviewStatus } from '../reviews/reviewSelectors.ts'
import { action, prioritize, type Action, type Intent } from './actions.ts'
import { difference, money, nonNegative, positive } from './money.ts'
import { subscriptions } from './subscriptions.ts'

const classes = {
  purchase: ['calculated', 'One-time comparison only. No purchase recorded.'],
  arithmetic: ['confirmed_arithmetic', 'Included where applicable in the net dispute. No refund assumed.'],
  conditional: ['conditional', 'Requires agreement clarification. Includes applicable conditional tax.'],
  current: ['estimated', 'Normalized monthly equivalent.'],
  historical: ['observed', 'Covered statements only.'],
  projection: ['estimated', 'Annual projection based on current costs.'],
  personalized: ['potential', 'Plan estimate only. May overlap with tracking and simulation.'],
  manual: ['hypothetical', 'Independent alternative scenario.'],
  duplicate: ['possible', 'Verify both transactions before requesting recovery.'],
  increase: ['observed', 'Change per payment, already reflected in current costs.'],
  planned: ['user_reported', 'Planned costs only.'],
  requested: ['user_reported', 'Request reported. No verification of completion.'],
  completed: ['user_reported', 'Completion reported. Avoided payments are unverified.'],
} as const
type Classification = keyof typeof classes
type Period = 'once' | 'monthly' | 'annual' | 'coverage' | 'per_payment'

function source(state: Reviews, service: Service) {
  const { status, corrected, id, availability } = getReviewStatus(state, service)
  const current = status === 'complete' && (service !== 'subscriptions' || !!state.subscriptions.result?.analysis_id)
  const snapshot = !!state[service].result && !current && status !== 'incomplete'
  const meta = { service, reviewId: id, status, corrected: corrected === true, availability, snapshot, invalid: false }
  const actions: Action[] = []
  function suggest(intent: Intent, subjects: string[] = []) {
    if (current || (status === 'incomplete' && intent === 'correctInformation'))
      actions.push(action(service, id, intent, subjects))
  }
  if (status === 'incomplete') suggest('correctInformation')
  function fact(classification: Classification, amount: string | null, period: Period,
    evidence: string, intent: Intent | null = null) {
    const [verification, limitation] = classes[classification]
    return { id: [id, classification, period, evidence].join('/'), service, reviewId: id,
      classification, amount, period, verification, limitation, corrected: meta.corrected, evidence,
      intent: current && positive(amount) ? intent : null,
      availability: snapshot ? 'snapshot' as const : status === 'incomplete' ? 'incomplete' as const :
        amount === null ? 'unavailable' as const : 'available' as const }
  }
  const facts: ReturnType<typeof fact>[] = []
  return { meta, current, suggest, actions, facts, fact }
}
export type Source = ReturnType<typeof source>

function offers(state: Reviews['offers'], s: Source) {
  const result = state.result
  if (!result) return null
  const options = [result.offer_a, result.offer_b].map(({ extracted, calculation: c }, index) => ({
    option: index ? 'B' : 'A', cashPrice: money(extracted.cash_price), effectiveCost: money(c.total_payable),
    financingVsCash: money(c.additional_cost_vs_cash), installmentsTotal: money(c.total_installments),
    processingFees: money(c.processing_fees), additionalCharges: money(c.additional_charges),
    mandatoryCharges: extracted.charges.filter(x => x.mandatory === 'mandatory').map(x => ({
      amount: money(x.amount), includedInEmi: x.included_in_emi })),
    complete: c.complete === true, hasWarnings: !!(c.warnings.length || extracted.extraction_warnings.length),
  }))
  const c = result.comparison
  const comparable = c.comparable && options.every(x => x.complete && x.effectiveCost !== null && !x.effectiveCost.startsWith('-'))
  const gap = comparable ? money(c.total_difference) : null
  const lower = c.cheaper_offer === 'A' || c.cheaper_offer === 'B' ? c.cheaper_offer : null
  // Cross-check the headline gap against the option totals themselves (Stage 7E):
  // a response whose total_difference/potential_savings disagree with the
  // effective costs must not publish an opportunity.
  const signedGap = comparable ? difference(options[0].effectiveCost, options[1].effectiveCost) : null
  const effectiveGap = signedGap?.startsWith('-') ? signedGap.slice(1) : signedGap
  const effectiveLower = signedGap === null || signedGap === '0.00' ? null : signedGap.startsWith('-') ? 'A' : 'B'
  const valid = s.current && comparable && gap !== null && gap === money(c.potential_savings)
    && gap === effectiveGap && lower === effectiveLower
    && (gap === '0.00' || (positive(gap) && !!lower))
  if (valid) {
    if (gap !== '0.00') s.facts.push(s.fact('purchase', gap, 'once', 'comparison', 'compareOffers'))
    if (positive(gap)) s.suggest('compareOffers')
  } else if (s.current) s.suggest('correctInformation')
  return { count: options.length, options, comparable, difference: gap,
    lowerCost: valid && positive(gap) ? lower : null, opportunity: valid ? gap : null,
    warnings: { comparison: !!c.warnings.length, incomplete: !comparable,
      uncertainCharges: [result.offer_a,result.offer_b].some(x =>
        x.extracted.charges.some(row => row.mandatory === 'unknown' || row.included_in_emi === null)) } }
}

const statuses = ['matched','amount_differs','amount_unknown','identity_uncertain','amount_conflict',
  'unexpected','duplicate','missing_from_invoice']
function bills(state: Reviews['bills'], s: Source) {
  const result = state.result
  if (!result) return null
  const b = result.summary
  const findings = new Set(result.findings.map(row => row.category))
  const mismatch = findings.has('provider_mismatch')
  const expected = nonNegative(b.expected_payable_amount), billed = nonNegative(b.actual_billed_amount)
  const comparable = b.comparable && !mismatch && expected !== null && billed !== null
  const disputed = comparable ? nonNegative(b.potentially_disputed_amount) : null
  const confirmed = nonNegative(b.confirmed_arithmetic_overcharge)
  // The net dispute may be smaller than the arithmetic error when other lines offset it.
  const remainder = difference(disputed, confirmed)
  const valid = confirmed !== null && disputed !== null
  const conditional = !valid || remainder === null || remainder.startsWith('-') ? null : remainder
  if (s.current && comparable && valid) {
    if (confirmed !== '0.00') s.facts.push(s.fact('arithmetic', confirmed, 'once', 'invoice', 'checkArithmetic'))
    if (conditional !== null && conditional !== '0.00')
      s.facts.push(s.fact('conditional', conditional, 'once', 'agreementComparison', 'clarifyCharges'))
    if (positive(confirmed)) s.suggest('checkArithmetic')
    if (positive(conditional)) s.suggest('clarifyCharges')
  } else if (s.current) s.suggest('correctInformation')
  return { comparable, billed, expected: comparable ? expected : null, disputed, confirmed, conditional,
    tax: { billed: nonNegative(b.billed_tax), correct: nonNegative(b.correct_tax_on_billed_subtotal),
      expected: comparable ? nonNegative(b.expected_tax) : null, conditional: comparable ? nonNegative(b.conditional_disputed_gst) : null },
    charges: result.charge_comparison.map(row => ({ status: statuses.includes(row.status) ? row.status : null,
      agreed: money(row.agreed_amount), billed: money(row.invoiced_amount), difference: money(row.difference) })),
    warnings: { providerMismatch: mismatch, missingAgreementPrice: b.expected_subtotal == null,
      periodMismatch: findings.has('billing_period_mismatch'), taxRateMismatch: findings.has('tax_rate_mismatch'),
      taxError: findings.has('tax_error'), invoiceArithmetic: findings.has('subtotal_error') || findings.has('total_error'),
      chargeConflict: findings.has('amount_conflict'),
      serviceUncertain: findings.has('service_identity_uncertain'),
      reviewRequired: !!b.warnings.length } }
}

// A broken response shape must not publish partial actions or hide unrelated services.
function project<K extends Service, T>(state: Reviews, key: K, read: (review: Reviews[K], s: Source) => T) {
  try {
    const context = source(state, key)
    return { context, value: read(state[key], context) }
  } catch (error) {
    if (!(error instanceof TypeError)) throw error
    const empty = { ...state, [key]: { ...state[key], result: null, busy: '', error: 'invalid' } }
    const context = source(empty, key)
    context.meta.invalid = true
    return { context, value: null }
  }
}

// Return only allowlisted fields. In particular never spread status.analysisId or response text.
export function buildFinancialOverview(state: Reviews, options: { referenceDate?: string } = {}) {
  const { context: a, value: offer } = project(state, 'offers', offers)
  const { context: b, value: bill } = project(state, 'bills', bills)
  const { context: c, value: subscription } = project(state, 'subscriptions',
    (review, context) => subscriptions(review, context, options.referenceDate))
  const sources = [a,b,c]
  return { reviews: sources.map(x => x.meta), offer, bill, subscription,
    facts: sources.flatMap(x => x.facts), actions: prioritize(sources.flatMap(x => x.actions)),
    verifiedRealizedSavings: null }
}

export type FinancialOverview = ReturnType<typeof buildFinancialOverview>

// A smaller handoff for explanations. No navigation keys, merchant identities or line items.
export function financialSummary(overview: FinancialOverview) {
  return {
    reviews: overview.reviews.map(({ service, status, snapshot, corrected, invalid }) =>
      ({ service, status, snapshot, corrected, invalid })),
    facts: overview.facts.map(({ service, classification, amount, period, verification, limitation, availability }) =>
      ({ service, classification, amount, period, verification, limitation, availability })),
    verifiedRealizedSavings: null,
  }
}
