import { createContext, useContext, useState } from 'react'
import { useReview } from '../reviews/ReviewProvider'
import type { ReportedStatus as Status } from '../reviews/reviewState'
import { CircleHelp } from 'lucide-react'
import { eligible, inr, merchant, paise, protectedId } from './format'
import type { Candidate, Choices, Review } from './types'
import { useReviewTarget } from '../dashboard/reviewNavigation'

const labels = {
  planned: 'Cancellation planned',
  requested: 'Cancellation requested',
  completed: 'Cancellation reported as completed',
}

type Reports = Map<string, Status>
const actions = {
  planned: 'Continue cancellation for',
  requested: 'Manage cancellation for',
  completed: 'View or update status for',
}

export function useTracking() {
  const { current: { reports }, update } = useReview('subscriptions')
  const [selected, select] = useState('')
  function mark(id: string, status?: Status) {
    update(prev => {
      const next = new Map(prev.reports)
      if (status) next.set(id, status)
      else next.delete(id)
      return { reports: next }
    })
  }
  function clear() {
    select('')
    update({ reports: new Map() })
  }
  function reconcile(previous: Candidate[], review: Review) {
    const records = review.complete && review.analysis ? eligible(review.analysis) : []
    // Require the same normalized identity and original evidence, even after amount edits.
    const evidence = (c: Candidate) => JSON.stringify(c.observations.map(t =>
      [t.document_id, t.transaction_id, t.page, t.excerpt]).sort())
    const retainedFor = (current: ReadonlyMap<string, Status>) => {
      const retained: Reports = new Map()
      current.forEach((status, id) => {
        const old = previous.find(c => c.subscription_id === id)
        const next = records.find(c => c.subscription_id === id)
        if (old && next && old.merchant.key === next.merchant.key &&
            old.merchant.category === next.merchant.category && evidence(old) === evidence(next)) {
          retained.set(id, status)
        }
      })
      return retained
    }
    const retained = retainedFor(reports)
    update(prev => ({ reports: retainedFor(prev.reports) }))
    return retained.size !== reports.size
  }
  return { selected, select, reports, mark, clear, reconcile }
}

export const CancellationContext = createContext<{
  tracking: ReturnType<typeof useTracking>
  records: Candidate[]
  choices: Choices
  disabled: boolean
} | null>(null)

export function CancelAction({ id }: { id: string }) {
  const context = useContext(CancellationContext)
  if (!context?.records.some(c => c.subscription_id === id)) return null
  const { choices, tracking, disabled } = context
  const status = tracking.reports.get(id)
  const locked = protectedId(choices, id)
  if (locked && !status) return <p>{merchant(id)} is {choices[id]}. To review cancellation,
    change its preference under “Build your savings plan”.</p>
  const action = locked ? actions.completed : status ? actions[status] : 'Help me cancel'
  return <div className="cancel-action"><button type="button" className="link" disabled={disabled} aria-haspopup="dialog"
    onClick={() => tracking.select(id)}><CircleHelp size={16} aria-hidden />
    {action} {merchant(id)}</button>
    {status && <span className="report-badge" data-status={status}>{labels[status]}</span>}
  </div>
}

export function CancellationStatus({ id }: { id: string }) {
  const { tracking } = useContext(CancellationContext)!
  const [confirm, setConfirm] = useState(false)
  const status = tracking.reports.get(id)
  function change(value?: Status) {
    tracking.mark(id, value)
    setConfirm(false)
  }
  return <section className="check-line">
    <h3>Track your progress</h3>
    <p>Tracking lasts for this review session.</p>
    <label className="block mt-3">Your cancellation status
      <select value={confirm ? 'completed' : status || ''} onChange={e => {
        const value = e.target.value
        if (value === 'completed') setConfirm(true)
        else change(value ? value as Status : undefined)
      }}>
        <option value="">No cancellation reported</option>
        <option value="planned">{labels.planned}</option>
        <option value="requested">{labels.requested}</option>
        <option value="completed">{status === 'completed' ? labels.completed : 'Report cancellation as completed'}</option>
      </select>
    </label>
    {confirm && <div className="savings-figures mt-3" role="group" aria-labelledby="confirm-question">
      <h3 id="confirm-question">Have you already cancelled this subscription with your provider?</h3>
      <p>PaisaGuard cannot independently verify the cancellation.</p>
      <div className="row mt-3">
        <button className="primary" onClick={() => change('completed')}>Yes, I've cancelled it</button>
        <button className="link" onClick={() => setConfirm(false)}>Go back</button>
      </div>
    </div>}
    <span className="sr-only" role="status">{status ? labels[status] : 'No cancellation reported'}</span>
    {status && <button className="link" onClick={() => change()}>Undo status</button>}
  </section>
}

function total(records: Candidate[], field: 'annual_projection' | 'normalized_monthly_estimate') {
  let sum = 0n
  for (const record of records) {
    const amount = paise(record[field])
    if (amount === null) return 'Unavailable'
    sum += amount
  }
  return inr(String(sum / 100n) + '.' + String(sum % 100n).padStart(2, '0'))
}

function TrackedSubscription({ id, disabled, undo }: { id: string; disabled: boolean; undo: () => void }) {
  const target = useReviewTarget('tracking:' + id)
  return <div className="row" ref={target}>{merchant(id)}
    <button className="link" disabled={disabled} aria-label={'Undo status for ' + merchant(id)} onClick={undo}>
      Undo status
    </button>
  </div>
}

export function TrackingSummary() {
  const { records, tracking, disabled } = useContext(CancellationContext)!
  if (!tracking.reports.size) return null
  const byId = new Map(records.map(c => [c.subscription_id, c]))
  return <section className="panel" aria-label="Cancellation tracking">
    <h2 id="subscription-tracking">Cancellation tracking</h2>
    <p>Tracking lasts for this review session. Reported cancellations do not change your spending
      estimates or savings plan. Actual savings are unverified.</p>
    {Object.entries(labels).map(([status, label]) => {
      const group = [...byId.values()].filter(c => tracking.reports.get(c.subscription_id) === status)
      return group.length > 0 && <div className="check-line" key={status}>
        <h3><span className="report-badge" data-status={status}>{label} ({group.length})</span></h3>
        <p>Monthly equivalent <strong>{total(group, 'normalized_monthly_estimate')}</strong>
          {' · '}Annualized cost <strong>{total(group, 'annual_projection')}</strong></p>
        {group.map(({subscription_id: id}) =>
          <TrackedSubscription key={id} id={id} disabled={disabled} undo={() => tracking.mark(id)}/>)}
      </div>
    })}
  </section>
}
