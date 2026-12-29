import { useReview } from '../reviews/ReviewProvider'
import { ApiRequestError } from '../../api'
import { inr, merchant, paise, protectedId, safeText } from './format'
import { CancelAction } from './CancellationTracking'
import { message, simulate } from './api'
import type { Candidate, Choices, Plan, Simulation } from './types'

function monthlyReduction(value: Simulation) {
  // Round the ratio to hundredths of a percent without changing any monetary values.
  const current = paise(value.existing_monthly)
  const savings = paise(value.potential_monthly_savings)
  if (!current || savings === null || savings > current) return null
  const percent = (savings * 10000n + current / 2n) / current
  return String(percent / 100n) + '.' + String(percent % 100n).padStart(2, '0')
}

function SavingsFigures({ value, reduction, disclaimer = true }: {
  value: Simulation; reduction: string | null; disclaimer?: boolean
}) {
  return <div className="savings-comparison">
    <dl className="potential-savings">
      <div><dt>Potential annual savings</dt><dd>{inr(value.potential_annual_savings)}</dd></div>
      <div><dt>Potential monthly savings</dt><dd>{inr(value.potential_monthly_savings)}</dd></div>
    </dl>
    <table className="spend-comparison">
      <caption className="sr-only">Estimated spending before and after the selected changes</caption>
      <thead><tr><th scope="col">Period</th><th scope="col">Current estimate</th><th scope="col">After changes</th></tr></thead>
      <tbody>
        <tr><th scope="row">Monthly</th><td>{inr(value.existing_monthly)}</td><td>{inr(value.revised_monthly)}</td></tr>
        <tr><th scope="row">Annual</th><td>{inr(value.existing_annual)}</td><td>{inr(value.revised_annual)}</td></tr>
      </tbody>
    </table>
    <p>Projected spending reduction <strong>{reduction == null ? 'Unavailable' : reduction + '%'}</strong></p>
    {disclaimer && <p>These estimates show what you could save if you cancel the selected subscriptions with your providers.</p>}
  </div>
}

export function SavingsPlan({ value, records }: {value: Plan; records: Candidate[]}) {
  const costs = new Map(records.map(record => [record.subscription_id, record]))
  return <section className="plan-output" aria-label="Recommended savings plan" aria-live="polite">
    <SavingsFigures value={value} reduction={value.reduction_percent} />
    <div>
      {value.monthly_savings_target !== null && <>
        <h3>{value.target_achieved ? 'Target achieved' : 'Target not yet reached'}</h3>
        <div className="row"><span>Monthly target {inr(value.monthly_savings_target)}</span>
          {value.target_progress_percent != null && <strong>{value.target_progress_percent}%</strong>}</div>
        {value.target_progress_percent != null && <progress aria-label="Monthly savings target progress" max="100"
          value={Math.min(100, Number(value.target_progress_percent))} />}
        <p>{value.target_achieved ? inr(value.monthly_excess) + ' above target' : inr(value.monthly_shortfall) + ' monthly shortfall'}</p>
      </>}
      <h3>Subscriptions to review</h3>
      {value.selected_ids.map(id => {
        const record = costs.get(id)
        return <div key={id} className="mt-3">
          <strong>{merchant(id)}</strong>
          {record && <div>{inr(record.normalized_monthly_estimate)}/month · {inr(record.annual_projection)}/year</div>}
          <p>{safeText(value.selection_reasons[id])}</p>
          <CancelAction id={id} />
        </div>
      })}
      {!value.selected_ids.length && <p>No subscriptions selected. Only items you mark rarely used can enter the plan.</p>}
      {value.target_achieved === false && <p>Reaching your target requires additional choices from you.</p>}
      {value.target_achieved && value.selected_ids.length > 0 && <p>These choices meet your target with the fewest subscriptions marked rarely used.</p>}
      {value.search_limited && <p>Other combinations may come closer to your target.</p>}
    </div>
  </section>
}

interface Props {
  analysisId: string
  records: Candidate[]
  choices: Choices
  plan: Plan | null
}

export function SavingsSimulator({ analysisId, records, choices, plan }: Props) {
  const { current, update } = useReview('subscriptions')
  const { selected, value, request: waiting } = current.simulator ??
    { selected: plan?.selected_ids ?? [], value: plan, request: undefined }
  async function toggle(id: string) {
    const next = selected.includes(id) ? selected.filter(k => k !== id) : [...selected, id]
    const request = crypto.randomUUID()
    update({ simulator: { selected: next, value: null, request }, error: '' })
    try {
      const result = await simulate(analysisId, next)
      update(prev => prev.simulator?.request === request && !prev.expired && !prev.busy &&
        prev.result?.analysis_id === analysisId
        ? { simulator: { selected: next, value: result } } : null)
    } catch (error) {
      const expired = error instanceof ApiRequestError && ['unknown_session', 'unknown_analysis'].includes(error.code)
      update(prev => prev.simulator?.request === request && !prev.expired && !prev.busy &&
        prev.result?.analysis_id === analysisId
        ? { simulator: { selected: next, value: null }, error: message(error), expired } : null)
    }
  }
  return <details className="panel">
    <summary>Customize your savings plan</summary>
    <p>Choose subscriptions to compare potential savings. To include essential or protected subscriptions, change their preferences first.</p>
    {records.map(({subscription_id: id, normalized_monthly_estimate, frequency}) => <label className="manual" key={id}>
      <input type="checkbox" disabled={protectedId(choices, id)} checked={selected.includes(id)} onChange={() => void toggle(id)} />
      <span>{merchant(id)}{choices[id] === 'essential' ? ' · Essential' : choices[id] === 'protected' ? ' · Protected' : ''}
        <span className="block font-normal">{inr(normalized_monthly_estimate)}/month
          {frequency && frequency !== 'monthly' && ' equivalent · billed ' + (frequency === 'annual' ? 'annually' : frequency)}
        </span>
      </span>
    </label>)}
    <div role="status" className="simulation-result">{waiting ? 'Updating your estimate…' : value &&
      <SavingsFigures value={value} reduction={monthlyReduction(value)} disclaimer={!plan} />}</div>
  </details>
}
