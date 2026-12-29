import { useState } from 'react'
import type { Analysis, Candidate, DocumentResult } from './types'
import { displayDate, eligible, inr, merchant, renewalText, safeText } from './format'
import { CancelAction } from './CancellationTracking'
import { useReviewTarget } from '../dashboard/reviewNavigation'

export function SpendingOverview({ data, docs }: { data: Analysis; docs: DocumentResult[] }) {
  const start = docs.map(d => d.start).sort()[0]
  const end = docs.map(d => d.end).sort().at(-1)
  return <section aria-label="Spending overview" className="panel overview">
    <div className="row"><strong>{displayDate(start)} – {displayDate(end)}</strong>
      <span>{docs.length} statements · {docs.reduce((n, d) => n + d.extracted_count, 0)} transactions</span>
    </div>
    <dl className="metrics">
      <div><dt>Monthly estimate</dt><dd>{inr(data.normalized_monthly)}</dd></div>
      <div><dt>Annual projection</dt><dd>{inr(data.projected_annual)}</dd></div>
      <div><dt>Historical spending</dt><dd>{inr(data.total_observed)}</dd></div>
    </dl>
    <p>{data.likely_count} likely subscriptions · {data.uncertain_count} uncertain recurring payments excluded</p>
  </section>
}

export function SpendingChart({ data }: { data: Analysis }) {
  const months = Object.entries(data.observed_by_month).sort()
  const paise = (v: string) => BigInt(v.replace('.', ''))
  const max = months.reduce((m, [, value]) => paise(value) > m ? paise(value) : m, 1n)
  return <figure className="panel">
    <figcaption><h2>Monthly subscription spending</h2></figcaption>
    <p>Recorded payments by month, excluding possible extra charges.</p>
    {!months.length && <p>No verified subscription spending in these statements.</p>}
    {months.map(([key, value]) => <div className="chart-line" key={key}>
      <span>{new Date(key + '-01T00:00:00').toLocaleDateString('en-IN', { month: 'short', year: 'numeric' })}</span>
      <svg width="100%" height="12" aria-hidden><rect width="100%" height="12" fill="var(--color-background)" />
        <rect width={String(paise(value) * 100n / max) + '%'} height="12" fill="var(--color-success)" /></svg>
      <strong>{inr(value)}</strong>
    </div>)}
  </figure>
}

function History({ item, data }: {item: Candidate; data: Analysis}) {
  const target = useReviewTarget('subscription:' + item.subscription_id)
  const last = item.observations.at(-1)
  const changes = data.findings.observed_changes.filter(c => c.merchant.key === item.merchant.key && c.merchant.category === item.merchant.category)
  return <details className="history">
    <summary ref={target}>{merchant(item.subscription_id)} <span>{item.frequency || 'Frequency unknown'} · {inr(last?.amount)}</span></summary>
    <p>{item.merchant.category.replaceAll('_', ' ')} · {item.confidence} recurring pattern</p>
    {item.annual_projection != null && <p>Monthly equivalent {inr(item.normalized_monthly_estimate)} · Annual projection {inr(item.annual_projection)}</p>}
    <p>{renewalText(item.renewal?.estimated_date)}</p>
    <CancelAction id={item.subscription_id} />
    {changes.map(c => <p key={c.observed_date}>Payment changed from {inr(c.previous)} to {inr(c.current)} on {displayDate(c.observed_date)}</p>)}
    <h3>Payment history</h3>
    {item.observations.map((t, i) => <div className="row" key={i}><span>{displayDate(t.date)} · {safeText(t.narration)}</span><strong>{inr(t.amount)}</strong></div>)}
  </details>
}

export function SubscriptionList({ data }: {data: Analysis}) {
  const [search, setSearch] = useState('')
  const other = data.candidates.filter(c => c.confidence !== 'insufficient' && data.excluded_ids.includes(c.subscription_id))
  const groups: [string, Candidate[]][] = [
    ['Likely subscriptions', eligible(data)],
    ['Uncertain recurring payments', other.filter(c => c.merchant.category !== 'non_subscription')],
    ['Other recurring commitments', other.filter(c => c.merchant.category === 'non_subscription')],
  ]
  return <section className="panel">
    <h2 id="subscription-details">Subscription details</h2>
    <input type="search" aria-label="Search merchants" placeholder="Search merchants" value={search} onChange={e => setSearch(e.target.value)} />
    {groups.map(([label, items]) => {
      const filtered = items.filter(c => c.merchant.key.toLowerCase().includes(search.trim().toLowerCase()))
      return <div key={label}><h3>{label} ({filtered.length})</h3>
        {filtered.map(item => <History key={item.subscription_id} item={item} data={data} />)}
      </div>
    })}
  </section>
}
