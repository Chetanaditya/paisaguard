import type { Reviews, ReportedStatus } from '../reviews/reviewState'
import type { Simulation } from '../subscriptions/types'
import { protectedId } from '../subscriptions/format.ts'
import { dateOnly, upcoming } from './actions.ts'
import type { Source } from './financialOverview'
import { difference, money, nonNegative, percentageChange, positive, sumCosts } from './money.ts'
import { subscriptionReferences } from './merchantIdentity.ts'
import { spendingTrend } from './trend.ts'

const categories = ['price_increase','possible_duplicate','overlap','high_cost','upcoming_renewal','payment_missing','rarely_used']

// The single report the subscriptions page renders. Dashboard actions,
// explanations and exact navigation targets must all derive from this same
// report, even when a generated plan no longer validates (Stage 7E).
export function effectiveReport(state: Reviews['subscriptions']) {
  return state.custom ?? state.result?.recommendations ?? null
}

export function subscriptions(state: Reviews['subscriptions'], s: Source, reference?: string) {
  const result = state.result
  const a = result?.analysis
  if (!a || !result.complete) return null
  const monthly = nonNegative(a.normalized_monthly), annual = nonNegative(a.projected_annual), historical = nonNegative(a.total_observed)
  s.facts.push(s.fact('current', monthly, 'monthly', 'analysis'),
    s.fact('projection', annual, 'annual', 'analysis'), s.fact('historical', historical, 'coverage', 'analysis'))
  const records = new Map([...subscriptionReferences(a)].map(([id, { row, ref }]) => {
    const choice = state.choices[id]
    return [id, {
      ref,
      monthly: nonNegative(row.normalized_monthly_estimate), annual: nonNegative(row.annual_projection),
      renewal: dateOnly(row.renewal?.estimated_date),
      preference: choice === 'protected' || choice === 'essential' || choice === 'rarely_used' ? choice : 'undecided',
    }]
  }))
  const refs = (ids: string[]) => ids.flatMap(id => records.get(id)?.ref ?? []).sort()
  const allowed = (id: string) => records.has(id) && !protectedId(state.choices,id) && !state.reports.has(id)
  const active = s.current && monthly !== null && annual !== null && !monthly.startsWith('-') && !annual.startsWith('-')
  if (!active && s.current) s.suggest('correctInformation')

  function tracking(status: ReportedStatus) {
    const rows = [...records].filter(([id]) => state.reports.get(id) === status).map(([,row]) => row)
    const monthly = sumCosts(rows.map(row => row.monthly))
    const annual = sumCosts(rows.map(row => row.annual))
    if (rows.length) {
      s.facts.push(s.fact(status, monthly, 'monthly', 'tracking'), s.fact(status, annual, 'annual', 'tracking'))
      if (status === 'requested' && active)
        for (const row of rows) s.suggest('manageRequest', [row.ref])
    }
    return { count: rows.length, subjects: rows.map(r => r.ref), monthly, annual, verification: 'user_reported' as const }
  }

  const target = money(state.target)
  const plan = state.custom?.plan
  function scenario(value: Simulation | null | undefined, kind: 'manual' | 'personalized') {
    if (!active || !value || money(value.existing_monthly) !== monthly || money(value.existing_annual) !== annual)
      return null
    const ids = value.selected_ids
    if (new Set(ids).size !== ids.length || ids.some(id => !records.has(id))) return null
    if (kind === 'manual') {
      const selected = state.simulator?.selected
      if (state.simulator?.request || selected?.length !== ids.length || !ids.every(id => selected.includes(id))) return null
    } else if ((state.target !== '' && target === null) || target !== money(plan?.monthly_savings_target) ||
      ids.some(id => state.choices[id] !== 'rarely_used')) return null
    const monthlySavings = money(value.potential_monthly_savings)
    const annualSavings = money(value.potential_annual_savings)
    const revisedMonthly = money(value.revised_monthly), revisedAnnual = money(value.revised_annual)
    if ([monthlySavings, annualSavings, revisedMonthly, revisedAnnual].some(x => x === null || x.startsWith('-')))
      return null
    const dismissed = state.dismissed.some(item => item.category === 'rarely_used' &&
      item.subscription_ids.some(id => ids.includes(id)))
    const intent = kind === 'personalized' && !dismissed && ids.length && ids.every(allowed) && positive(monthlySavings)
      ? 'continuePlan' : null
    if (intent) s.suggest(intent, refs(ids))
    s.facts.push(s.fact(kind, monthlySavings, 'monthly', kind, intent), s.fact(kind, annualSavings, 'annual', kind, intent))
    return { subjects: refs(ids), monthlySavings, annualSavings, revisedMonthly, revisedAnnual }
  }
  const personalized = scenario(plan, 'personalized')
  const manual = scenario(state.simulator?.value, 'manual')
  const changes = a.findings.observed_changes.flatMap(change => {
    const row = records.get(change.merchant.category + ':' + change.merchant.key)
    if (!row) return []
    const date = dateOnly(change.observed_date)
    return [{ subject: row.ref, date, previous: nonNegative(change.previous), current: nonNegative(change.current),
      change: difference(change.current, change.previous), percent: percentageChange(change.current, change.previous) }]
  })

  const report = effectiveReport(state)
  const seen = new Set(state.dismissed.map(item => item.recommendation_id))
  const items = active && report ? [...report.recommendations, ...report.one_time_opportunities, ...report.alerts] : []
  const recommendations = items.flatMap(item => {
    const { subscription_ids: ids, category, recommendation_id: key } = item
    const subjects = refs(ids)
    if (!categories.includes(category) || !ids.length || subjects.length !== ids.length || seen.has(key)) return []
    seen.add(key)
    const actionable = ids.every(allowed)
    if (category === 'rarely_used' && !actionable) return []
    const date = dateOnly(item.estimated_renewal)
    if (category === 'upcoming_renewal' && !upcoming(date, reference)) return []
    if (category === 'possible_duplicate') {
      const recovery = money(item.potential_one_time_recovery)
      // Only the backend's structured event identifier is safe to release.
      if (!/^possible_duplicate-[a-f0-9]{24}$/.test(key)) return []
      const evidence = 'duplicate/' + subjects.join('/') + '/' + key
      s.facts.push(s.fact('duplicate', recovery, 'once', evidence, 'checkDuplicate'))
      if (positive(recovery)) s.suggest('checkDuplicate', subjects)
    }
    if (actionable) {
      if (category === 'price_increase') s.suggest('reviewIncrease', subjects)
      if (category === 'overlap') s.suggest('compareOverlap', subjects)
      if (category === 'upcoming_renewal') s.suggest('reviewRenewal', subjects)
    }
    return [{ category, subjects, date, combinedMonthly: category === 'overlap' ? money(item.combined_monthly) : null,
      alternatives: category === 'overlap' && actionable ?
      item.alternatives.filter(x => ids.includes(x.discontinue_id) && x.keep_ids.every(k => ids.includes(k)))
        .map(x => ({ keep: refs(x.keep_ids), discontinue: records.get(x.discontinue_id)!.ref,
          id: [s.meta.reviewId, 'overlap', ...subjects, records.get(x.discontinue_id)!.ref].join('/'),
          intent: 'compareOverlap' as const, evidence: 'overlap', limitation: 'Choose at most one alternative.',
          monthly: money(x.potential_monthly_savings), annual: money(x.potential_annual_savings),
          classification: 'overlap_alternative' as const, mutuallyExclusive: true,
          verification: 'potential' as const })) : [] }]
  })
  const increaseSeen = new Map<string, number>()
  for (const change of changes) {
    if (positive(change.change)) {
      // Two increases for one subject on one date must not collide on fact id.
      const base = change.subject + '/' + change.date
      const seen = increaseSeen.get(base) ?? 0
      increaseSeen.set(base, seen + 1)
      s.facts.push(s.fact('increase', change.change, 'per_payment', seen ? base + '/' + seen : base))
    }
  }
  const coverage = result.documents.map(doc => ({ start: dateOnly(doc.start), end: dateOnly(doc.end) }))
  const observed = Object.entries(a.observed_by_month).filter(([month]) => dateOnly(month + '-01'))
    .map(([month, value]) => ({ month, amount: nonNegative(value) }))
  return {
    monthly, annual, historical, likely: Number.isSafeInteger(a.likely_count) ? a.likely_count : null,
    uncertain: Number.isSafeInteger(a.uncertain_count) ? a.uncertain_count : null,
    transactionCount: result.documents.every(doc => Number.isSafeInteger(doc.extracted_count) && doc.extracted_count >= 0)
      ? result.documents.reduce((count, doc) => count + doc.extracted_count, 0) : null,
    coverage, observed, trend: spendingTrend(observed, coverage, dateOnly(a.reference_date), changes),
    records: [...records.values()], changes, recommendations, target,
    plan: personalized && plan ? { ...personalized, progressPercent: money(plan.target_progress_percent),
      reductionPercent: money(plan.reduction_percent), shortfall: money(plan.monthly_shortfall),
      excess: money(plan.monthly_excess), searchLimited: plan.search_limited === true } : null,
    manual, tracking: { planned: tracking('planned'), requested: tracking('requested'), completed: tracking('completed') },
    warnings: { analysis: !!result.warnings.length, recommendations: !!report?.warnings.length,
      planUnavailable: !!plan && !personalized },
  }
}
