import { CalendarDays, CopyCheck, Layers, PieChart, TrendingUp, BookmarkCheck } from 'lucide-react'
import { displayDate, inr, merchant, protectedId, renewalText, safeText } from './format'
import { CancelAction } from './CancellationTracking'
import type { Choice, Choices, Insight, Report } from './types'
import { useReviewTarget } from '../dashboard/reviewNavigation'

interface Options {
  choices: Choices
  setChoice: (id: string, choice: Choice) => void
}

export function Preference({ id, choices, setChoice }: Options & {id: string}) {
  return <label className="choice">
    {merchant(id)}
    <select aria-label={merchant(id) + ' preference'} value={choices[id] || 'undecided'}
      onChange={e => setChoice(id, e.target.value as Choice)}>
      <option value="undecided">Undecided</option>
      <option value="essential">Essential</option>
      <option value="rarely_used">Rarely used</option>
      <option value="protected">Protected</option>
    </select>
  </label>
}

interface Props extends Options {
  report: Report
  ids: string[]
  dismissed: string[]
  dismiss: (item: Insight) => void
  reference: string
}

function Recommendation({ item, ids, choices, setChoice, dismissed, dismiss }: Omit<Props, 'report' | 'reference'> & { item: Insight }) {
    const target = useReviewTarget('recommendation:' + item.recommendation_id)
    if (dismissed.includes(item.recommendation_id)) return null
    const Icon = ({ price_increase: TrendingUp, high_cost: PieChart, overlap: Layers,
      possible_duplicate: CopyCheck, rarely_used: BookmarkCheck }[item.category] || CalendarDays)
    const alternatives = item.alternatives.filter(a => !protectedId(choices, a.discontinue_id))
    return <article key={item.recommendation_id}>
      <Icon aria-hidden size={21} className="mt-1 text-primary" />
      <div>
        {item.category === 'upcoming_renewal' ? <>
          <h3 ref={target}>{item.subscription_ids.map(merchant).join(', ')} renewal estimate</h3>
          <p>{renewalText(item.estimated_renewal)}</p>
          <p>{safeText(item.explanation)}</p>
        </> : <><h3 ref={alternatives.length ? undefined : target}>{safeText(item.title)}</h3><p>{safeText(item.explanation)}</p></>}
        <p className="action">{safeText(item.recommended_action)}</p>
        {item.potential_one_time_recovery && <p className="recommendation-amount">Possible one-time recovery <strong>{inr(item.potential_one_time_recovery)}</strong></p>}
        {item.potential_annual_savings && <p className="recommendation-amount">Potential annual savings <strong>{inr(item.potential_annual_savings)}</strong></p>}
        {item.combined_annual && <p>Combined annual cost · {inr(item.combined_annual)}</p>}
        {alternatives.length > 0 && <details>
          <summary ref={target}>Compare alternatives</summary>
          <p>Consider one option at a time. These estimates cannot be added together.</p>
          {alternatives.map(a => <div key={a.discontinue_id} className="check-line">
            Keep {a.keep_ids.map(merchant).join(' and ')} and discontinue {merchant(a.discontinue_id)}
            <p>Potential savings of <strong>{inr(a.potential_monthly_savings)} per month</strong> or {inr(a.potential_annual_savings)} per year</p>
            <CancelAction id={a.discontinue_id} />
          </div>)}
        </details>}
        <details>
          <summary>Review details</summary>
          {item.evidence.map((e, i) => <p key={i}>{displayDate(e.date)} · {inr(e.amount)}
            {e.reference && ' · ' + safeText(e.reference)}{e.page && ' · Page ' + e.page}</p>)}
          {item.subscription_ids.filter(id => ids.includes(id)).map(id =>
            <Preference key={id} {...{id, choices, setChoice}} />)}
        </details>
        {!item.alternatives.length && item.category !== 'possible_duplicate' &&
          item.subscription_ids.map(id => <CancelAction key={id} id={id} />)}
        <button className="link dismiss" type="button" onClick={() => dismiss(item)}
          aria-label={'Dismiss ' + safeText(item.title)}>Dismiss</button>
      </div>
    </article>
}

export function RecommendationList({ report, reference, ...options }: Props) {
  const { dismissed } = options
  const render = (item: Insight) => <Recommendation key={item.recommendation_id} item={item} {...options}/>
  return <>
    <section className="panel insights">
      <div className="row"><h2 id="subscription-recommendations">Savings recommendations</h2>
        <button type="button" className="link" onClick={() => document.getElementById('plan-editor')?.focus()}>Build your savings plan</button></div>
      {report.recommendations.map(render)}
      {!report.recommendations.some(i => !dismissed.includes(i.recommendation_id)) && <p>No further recommendations for this review.</p>}
      {report.one_time_opportunities.some(i => !dismissed.includes(i.recommendation_id)) &&
        <><h2>One-time payment checks</h2>{report.one_time_opportunities.map(render)}</>}
      {report.warnings.length > 0 && <div className="review-warnings">
        {report.warnings.map((warning, i) => <p key={i}>{safeText(warning)}</p>)}
      </div>}
    </section>
    {report.alerts.length > 0 && <details className="panel insights">
      <summary id="subscription-renewals">Estimated renewals and payment alerts ({report.alerts.filter(a => !dismissed.includes(a.recommendation_id)).length})</summary>
      <p>Estimates as of {displayDate(reference)}. Dates and amounts may have changed.</p>
      {report.alerts.map(render)}
    </details>}
  </>
}
