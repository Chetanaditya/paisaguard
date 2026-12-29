import type { FinancialOverview } from './financialOverview'
import { formatINR, positive } from './money'
import { paise } from '../subscriptions/format'
import { displaySubscription } from './merchantIdentity'
import { DashboardLink } from './reviewNavigation'

type Subscription = NonNullable<FinancialOverview['subscription']>
const money = (value: string | null) => formatINR(value) ?? 'Unavailable'
const monthFormat = new Intl.DateTimeFormat('en-IN', { month: 'short', year: 'numeric', timeZone: 'UTC' })
const dateFormat = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeZone: 'UTC' })

function Metrics({ rows }: { rows: [string, string | number][] }) {
  return <dl className="pg-metrics">{rows.map(([label, value]) =>
    <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
}

function SpendingTrend({ observed, trend, snapshot }: {
  observed: Subscription['observed']; trend: Subscription['trend']; snapshot: boolean
}) {
  const months = [...observed].sort((a, b) => a.month.localeCompare(b.month))
  const values = months.map(row => paise(row.amount))
  const max = values.reduce<bigint>((a, b) => b !== null && b > a ? b : a, 0n)
  const chart = values.filter(value => value !== null).length > 1 && max > 0n
  return <section className="pg-block" aria-labelledby="trend-heading">
    <h2 id="trend-heading">Subscription spending over time</h2>
    <p>{snapshot ? 'Recorded payments from the previous review.' : 'Recorded payments from your statements.'}
      {chart && <span className="sr-only"> Bars start at ₹0.</span>}</p>
    {trend ? <div className="pg-trend-insight">
      <p>{trend.direction === 'unchanged'
        ? `Subscription spending stayed the same in ${monthFormat.format(new Date(trend.latest + '-01'))} compared with ${monthFormat.format(new Date(trend.previous + '-01'))}.`
        : `Subscription spending ${trend.direction} by ${money(trend.amount)}${trend.percent === null ? '' : ` (${trend.percent}%)`} in ${monthFormat.format(new Date(trend.latest + '-01'))} compared with ${monthFormat.format(new Date(trend.previous + '-01'))}.`}</p>
      {trend.observations.slice(0, 2).map(({ subject, amount }, index) => {
        const name = displaySubscription(subject)
        return <p key={index}>{name.startsWith('Recurring payment') ? 'A recurring payment' : `Your ${name} payment`}
          {' '}{trend.direction} by {money(amount)} during the same period.</p>
      })}
    </div> : observed.length > 1 && <p>A monthly comparison needs two consecutive months with complete statement coverage.</p>}
    <ul className="pg-chart">
      {months.map(({ month, amount }, index) => {
        const value = values[index]
        // Scale only visual lengths. Text preserves the exact decimal amounts.
        const width = chart && value !== null ? Number(value * 10000n / max) / 100 : 0
        return <li key={month}>
          <span>{monthFormat.format(new Date(month + '-01'))}</span>
          {chart && value !== null && <span className="pg-track" aria-hidden="true"><i style={{ width: width + '%' }}/></span>}
          <strong>{money(amount)}</strong>
        </li>
      })}
    </ul>
  </section>
}

export function SubscriptionOverview({ data, snapshot, expired, corrected }: {
  data: Subscription
  snapshot: boolean
  expired: boolean
  corrected: boolean
}) {
  const { plan, manual, tracking } = data
  const coverage = data.coverage.filter(p => p.start && p.end)
  const states = [['Planned', tracking.planned], ['Requested', tracking.requested],
    ['Reported completed', tracking.completed]] as const
  return <>
    <section className="pg-block" aria-labelledby="subscription-heading">
      <h2 id="subscription-heading">Subscription spending</h2>
      {snapshot && <p>Previous result only.{expired && ' The review has expired.'}</p>}
      {coverage.length > 0 && <details className="pg-detail">
        <summary>Statement coverage ({coverage.length}){data.transactionCount !== null && ` · ${data.transactionCount} transactions`}</summary>
        <ul>{coverage.map(({ start, end }, i) =>
          <li key={i}>{dateFormat.format(new Date(start!))} to {dateFormat.format(new Date(end!))}</li>)}</ul>
      </details>}
      <Metrics rows={[
        ['Likely subscriptions', data.likely ?? 'Unavailable'],
        ['Monthly estimate', money(data.monthly)],
        ['Annual projection', money(data.annual)],
        ['Historical spending', money(data.historical)],
      ]}/>
      {data.changes.length > 0 && <details className="pg-detail">
        <summary>Observed payment changes ({data.changes.length})</summary>
        <ul>{data.changes.map(({ subject, date, previous, current }, index) =>
          <li key={index}>
            <span>{displaySubscription(subject)}</span>
            {date && ` · ${dateFormat.format(new Date(date))}`} · {money(previous)} to {money(current)}
          </li>)}</ul>
      </details>}
      {!snapshot && !plan && (corrected || data.warnings.planUnavailable) &&
        <p className="pg-plan">Generate a new savings plan to use your latest review figures.</p>}
      {plan && <div className="pg-plan">
        <h3>Personalized savings plan</h3>
        {[tracking.planned, tracking.requested, tracking.completed].some(row =>
          row.subjects.some(subject => plan.subjects.includes(subject))) &&
          <p>This estimate may overlap with cancellations you have reported.</p>}
        <Metrics rows={[
          ['Estimated monthly savings', money(plan.monthlySavings)],
          ['Revised monthly spending', money(plan.revisedMonthly)],
          ['Revised annual spending', money(plan.revisedAnnual)],
          ['Spending reduction', plan.reductionPercent === null ? 'Unavailable' : plan.reductionPercent + '%'],
        ]}/>
        {positive(data.target) && <div className="pg-progress">
          <p id="target-progress">Monthly target {money(data.target)}
            {plan.progressPercent !== null && <> · {plan.progressPercent}% of target</>}
            {positive(plan.excess) && <> · {money(plan.excess)} above target</>}
            {positive(plan.shortfall) && <> · {money(plan.shortfall)} shortfall</>}
          </p>
          {plan.progressPercent !== null &&
            <progress aria-label="Monthly savings target progress"
              aria-valuetext={plan.progressPercent + '% of monthly target'} max={100}
              value={Math.max(0, Math.min(100, Number(plan.progressPercent)))}/>}
        </div>}
      </div>}
      {manual && <details className="pg-detail">
        <summary>Manual simulation · hypothetical</summary>
        <Metrics rows={[
          ['Monthly potential savings', money(manual.monthlySavings)],
          ['Annual potential savings', money(manual.annualSavings)],
          ['Revised monthly spending', money(manual.revisedMonthly)],
          ['Revised annual spending', money(manual.revisedAnnual)],
        ]}/>
      </details>}
    </section>
    {data.observed.some(row => row.amount !== null) && <SpendingTrend observed={data.observed} trend={data.trend} snapshot={snapshot}/>}
    {states.some(([, row]) => row.count > 0) && <section className="pg-block" aria-labelledby="tracking-heading">
      <h2 id="tracking-heading">Cancellation tracking</h2>
      {snapshot && <p>Previous result only.</p>}
      <p>These cancellations are self-reported. Actual savings have not been verified.</p>
      <dl className="pg-metrics">
        {states.filter(([, row]) => row.count > 0).map(([label, row]) => <div key={label}>
          <dt>{label}</dt><dd>{row.count}</dd>
          <dd className="pg-tracking-cost">
            <ul>{row.subjects.slice(0, 3).map((ref, index) => <li key={index}>{displaySubscription(ref)}</li>)}</ul>
            {row.subjects.length > 3 && <details className="pg-detail">
              <summary>Show {row.subjects.length - 3} more</summary>
              <ul>{row.subjects.slice(3).map((ref, index) => <li key={index}>{displaySubscription(ref)}</li>)}</ul>
            </details>}
            <p>{money(row.monthly)} monthly · {money(row.annual)} annualized</p>
          </dd>
        </div>)}
      </dl>
      {!snapshot && <DashboardLink selection={{target:{service:'subscriptions',section:'subscription-tracking'}}}
        origin="tracking-summary">Manage cancellation tracking</DashboardLink>}
    </section>}
  </>
}
