import { useState } from 'react'
import { ChevronDown } from 'lucide-react'
import type { Analysis, Candidate, DocumentResult } from './types'
import { displayDate, eligible, inr, merchant, renewalText, safeText } from './format'
import { CancelAction } from './CancellationTracking'
import { useReviewTarget } from '../dashboard/reviewNavigation'

export function SpendingOverview({ data, docs }: { data: Analysis; docs: DocumentResult[] }) {
  const start = docs.map(d => d.start).sort()[0]
  const end = docs.map(d => d.end).sort().at(-1)
  return <section aria-label="Spending overview" className="panel overview">
    <h2>Recurring spending overview</h2>
    <p className="overview-period">{docs.length} {docs.length === 1 ? 'statement' : 'statements'} · {docs.reduce((n, d) => n + d.extracted_count, 0)} transactions
      {start && end ? <> · {displayDate(start)} – {displayDate(end)}</> : ' · Statement dates incomplete'}
    </p>
    <dl className="metrics">
      <div><dt>Estimated monthly spend</dt><dd>{inr(data.normalized_monthly)}</dd></div>
      <div><dt>Projected annual spend</dt><dd>{inr(data.projected_annual)}</dd></div>
      <div><dt>Paid in these statements</dt><dd>{inr(data.total_observed)}</dd></div>
    </dl>
    <p className="overview-basis">
      Based on {data.likely_count} likely {data.likely_count === 1 ? 'subscription' : 'subscriptions'}.
      {' '}{data.uncertain_count} uncertain recurring {data.uncertain_count === 1 ? 'payment excluded' : 'payments excluded'}.
    </p>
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

function History({ item, data, sources }: {item: Candidate; data: Analysis; sources: Map<string, string>}) {
  const target = useReviewTarget('subscription:' + item.subscription_id)
  const last = item.observations.at(-1)
  const changes = data.findings.observed_changes.filter(c => c.merchant.key === item.merchant.key && c.merchant.category === item.merchant.category)
  return <details className="history">
    <summary ref={target}>
      <span className="history-merchant">
        <strong>{merchant(item.subscription_id)}</strong>
        <small>{item.frequency ? `Detected cycle: ${item.frequency}` : 'Billing cycle unknown'}</small>
      </span>
      <span className="history-amount">
        <strong>{last?.amount == null ? 'Unavailable' : inr(last.amount)}</strong>
        <small>Latest payment</small>
      </span>
      <ChevronDown size={18} aria-hidden="true" />
    </summary>
    <div className="history-content">
      <p>{item.merchant.category.replaceAll('_', ' ')} · {item.confidence} recurring pattern</p>
      {item.annual_projection != null && <p>Monthly equivalent {inr(item.normalized_monthly_estimate)} · Annual projection {inr(item.annual_projection)}</p>}
      <p>{renewalText(item.renewal?.estimated_date)}</p>
      <CancelAction id={item.subscription_id} />
      {changes.map(c => <p key={c.observed_date}>Payment changed from {inr(c.previous)} to {inr(c.current)} on {displayDate(c.observed_date)}</p>)}
      <h4>Payment history</h4>
      {item.observations.map((t, i) => <div className="history-payment" key={i}>
        <div>{displayDate(t.date)} · {safeText(t.narration)}
          <small>{sources.get(t.document_id) ?? 'Source statement unavailable'}{t.page ? ` · Page ${t.page}` : ''}</small>
        </div>
        <strong>{inr(t.amount)}</strong>
      </div>)}
    </div>
  </details>
}

export function SubscriptionList({ data, docs, files }: {data: Analysis; docs: DocumentResult[]; files: string[]}) {
  const [search, setSearch] = useState('')
  const query = search.trim().toLowerCase()
  const sources = new Map(docs.map((doc, index) => [doc.document_id, safeText(files[index] || `Statement ${index + 1}`)]))
  const other = data.candidates.filter(c => c.confidence !== 'insufficient' && data.excluded_ids.includes(c.subscription_id))
  const groups: [string, Candidate[]][] = [
    ['Likely subscriptions', eligible(data)],
    ['Uncertain recurring payments', other.filter(c => c.merchant.category !== 'non_subscription')],
    ['Other recurring commitments', other.filter(c => c.merchant.category === 'non_subscription')],
  ]
  const hasPayments = groups.some(([, items]) => items.length > 0)
  return <section className="panel payment-list" aria-labelledby="subscription-details">
    <div className="row">
      <h2 id="subscription-details">Subscription details</h2>
      {hasPayments && <input type="search" aria-label="Search merchants" placeholder="Search merchants…" value={search} onChange={e => setSearch(e.target.value)} />}
    </div>
    {!hasPayments ? <p>No recurring payments could be identified in these statements.</p> :
      groups.map(([label, items]) => {
        if (!items.length) return null
        const filtered = items.filter(c => merchant(c.subscription_id).toLowerCase().includes(query) ||
          c.merchant.key.toLowerCase().includes(query))
        return <section key={label} className="payment-group">
          <h3>{label} ({filtered.length})</h3>
          {filtered.length ? filtered.map(item => <History key={item.subscription_id} item={item} data={data} sources={sources} />) :
            <p>No matching merchants in this group.</p>}
        </section>
      })}
  </section>
}
