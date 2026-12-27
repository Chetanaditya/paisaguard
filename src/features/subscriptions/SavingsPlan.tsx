import { useEffect, useRef, useState } from 'react'
import { inr, merchant, protectedId, safeText } from './format'
import { simulate } from './api'
import type { Candidate, Choices, Plan, Simulation } from './types'

function monthlyReduction(value: Simulation) {
  // Round the ratio to hundredths of a percent without changing any monetary values.
  const paise = (s: string) => {
    if (!s || !/^\d+(\.\d{1,2})?$/.test(s)) return null
    const [whole, fraction = ''] = s.split('.')
    return BigInt(whole + fraction.padEnd(2, '0'))
  }
  const current = paise(value.existing_monthly)
  const savings = paise(value.potential_monthly_savings)
  if (!current || savings === null || savings > current) return null
  const percent = (savings * 10000n + current / 2n) / current
  return String(percent / 100n) + '.' + String(percent % 100n).padStart(2, '0')
}

function SavingsFigures({ value, reduction, disclaimer = true }: {
  value: Simulation; reduction: string | null; disclaimer?: boolean
}) {
  return <div className="savings-figures">
    <p>Potential annual savings</p><strong>{inr(value.potential_annual_savings)}</strong>
    <dl>
      <div><dt>Potential monthly savings</dt><dd>{inr(value.potential_monthly_savings)}</dd></div>
      <div><dt>Current monthly spend</dt><dd>{inr(value.existing_monthly)}</dd></div>
      <div><dt>Revised monthly spend</dt><dd>{inr(value.revised_monthly)}</dd></div>
      <div><dt>Current annual projection</dt><dd>{inr(value.existing_annual)}</dd></div>
      <div><dt>Revised annual projection</dt><dd>{inr(value.revised_annual)}</dd></div>
      <div><dt>Projected spending reduction</dt><dd>{reduction == null ? 'Unavailable' : reduction + '%'}</dd></div>
    </dl>
    {disclaimer && <p>These are estimated savings. No subscriptions have been cancelled.</p>}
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
  failure: (e: unknown) => void
}

export function SavingsSimulator({ analysisId, records, choices, plan, failure }: Props) {
  const [selected, setSelected] = useState(plan?.selected_ids || [])
  const [value, setValue] = useState<Simulation | null>(plan)
  const [waiting, setWaiting] = useState(false)
  const sequence = useRef(0)
  useEffect(() => () => { sequence.current++ }, [])
  async function toggle(id: string) {
    const next = selected.includes(id) ? selected.filter(k => k !== id) : [...selected, id]
    setSelected(next)
    setWaiting(true)
    setValue(null)
    const current = ++sequence.current
    try {
      const result = await simulate(analysisId, next)
      if (sequence.current === current) setValue(result)
    } catch (error) {
      if (sequence.current === current) failure(error)
    } finally {
      if (sequence.current === current) setWaiting(false)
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
    <div role="status">{waiting ? 'Updating your estimate…' : value &&
      <SavingsFigures value={value} reduction={monthlyReduction(value)} disclaimer={!plan} />}</div>
  </details>
}
