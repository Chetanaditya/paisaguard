import { useRef, useState } from 'react'
import { useReview } from '../reviews/ReviewProvider'
import { ClearReview } from '../reviews/ReviewControls'
import { ExplanationPanel } from '../explanations/ExplanationPanel'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { ApiRequestError, type BackendStatus } from '../../api'
import { analyse, message, recalculate, recommend } from './api'
import { eligible, inr, protectedId } from './format'
import { StatementUpload } from './StatementUpload'
import { Diagnostics, StatementEvidence, TransactionCorrections } from './Statements'
import { SpendingChart, SpendingOverview, SubscriptionList } from './Spending'
import { Preference, RecommendationList } from './RecommendationList'
import { SavingsPlan, SavingsSimulator } from './SavingsPlan'
import type { Choice, Review, Statement, Upload } from './types'
import './subscriptions.css'
import { CancellationContext, TrackingSummary, useTracking } from './CancellationTracking'
import { CancellationAssistance } from './CancellationAssistance'
import { OverviewLink } from '../dashboard/reviewNavigation'
import { effectiveReport } from '../dashboard/subscriptions'

interface Props {
  backendStatus: BackendStatus
  retryConnection: () => void
}

export default function SubscriptionPage({ backendStatus, retryConnection }: Props) {
  const { current, update } = useReview('subscriptions')
  const { result: review, custom, target, choices, dismissed, busy, expired, error, filenames, handles } = current
  const [draft, setDraft] = useState<Upload[]>([])
  const files = current.retryFiles.length ? current.retryFiles : draft
  const [notice, setNotice] = useState('')
  const pending = useRef(false)
  const tracking = useTracking()
  const data = review?.complete ? review.analysis : null
  const analysisId = review?.analysis_id
  const report = effectiveReport(current)
  const records = data ? eligible(data) : []
  const ids = records.map(c => c.subscription_id)
  const locked = ids.every(id => protectedId(choices, id))

  function invalidate() {
    update({ custom: undefined, simulator: undefined, error: '' })
    setNotice('')
  }
  function reset() {
    invalidate()
    update({ choices: {}, target: '', dismissed: [] })
  }
  function change(next: Upload[]) {
    tracking.clear()
    reset()
    setDraft(next)
    update({ retryFiles: [], filenames: [], handles: {}, submissionId: undefined,
      result: undefined, analyzedAt: null, expired: false, draft: undefined })
  }
  function failure(e: unknown) {
    const unavailable = e instanceof ApiRequestError &&
      ['invalid_resume', 'unknown_session', 'unknown_analysis'].includes(e.code)
    const handle = e instanceof ApiRequestError && e.code === 'sarvam_poll_timeout' && files.length === 1
      ? (e.details as { resume_job_id?: string })?.resume_job_id : undefined
    update(prev => ({
      expired: prev.expired || unavailable, error: message(e),
      handles: handle ? { 0: handle } : prev.handles,
      retryFiles: unavailable ? [] : prev.retryFiles,
    }))
    requestAnimationFrame(() => document.getElementById('review-error')?.focus())
  }

  async function run(kind: 'upload' | 'edit' | 'plan', work: () => Promise<void>) {
    // Synchronous guard: render-time `busy` alone cannot stop same-task re-entry.
    if (pending.current || busy || expired) return
    pending.current = true
    update({ busy: kind, error: '' })
    setNotice('')
    try { await work() } catch (e) { failure(e) }
    finally { pending.current = false; update({ busy: '' }) }
  }

  function accept(result: Review) {
    const valid = result.analysis ? eligible(result.analysis).map(c => c.subscription_id) : []
    const resumes: Record<number, string> = {}
    result.documents.forEach((doc, index) => {
      if (doc.resume_job_id) resumes[index] = doc.resume_job_id
    })
    update({
      result, draft: undefined, analyzedAt: current.analyzedAt ?? Date.now(), handles: resumes,
      retryFiles: result.complete || !Object.keys(resumes).length ? [] : files,
      choices: Object.fromEntries(Object.entries(choices).filter(([id]) => valid.includes(id))),
      custom: undefined, simulator: undefined, dismissed: [],
    })
    requestAnimationFrame(() => document.getElementById('review-start')?.focus())
  }

  function submit() {
    if (backendStatus !== 'connected') return
    void run('upload', async () => {
      const submissionId = current.submissionId ?? crypto.randomUUID()
      update({ submissionId, retryFiles: files, filenames: files.map(item => item.file.name) })
      setDraft([])
      accept(await analyse(files, submissionId, handles))
    })
  }
  function save(statements: Statement[]) {
    if (!analysisId) return
    tracking.select('')
    void run('edit', async () => {
      const result = await recalculate(analysisId, statements)
      const removed = tracking.reconcile(records, result)
      accept(result)
      setNotice('Review updated. Generate a new plan to use the corrected payments.' +
        (removed ? ' Cancellation reports were cleared for subscriptions we could no longer match.' : ''))
    })
  }
  function setChoice(id: string, choice: Choice) {
    invalidate()
    update(prev => ({ choices: { ...prev.choices, [id]: choice } }))
  }
  function generate() {
    if (!analysisId) return
    void run('plan', async () => {
      const validDismissals = dismissed.filter(item => item.category !== 'rarely_used' ||
        item.subscription_ids.some(key => choices[key] === 'rarely_used')).map(item => item.recommendation_id)
      const next = await recommend(analysisId, choices, target, validDismissals)
      update({ custom: next, simulator: undefined })
      if (!next.plan) setNotice('Mark subscriptions you rarely use or set a target to see a plan.')
      requestAnimationFrame(() => document.getElementById('plan-result')?.focus())
    })
  }

  return <div className="subscriptions">
    <header className="subscription-intro" id="review-start" tabIndex={-1}>
      <div className="row">
        <nav className="subscription-breadcrumb" aria-label="Breadcrumb">
          <OverviewLink className="link"><ArrowLeft size={16} aria-hidden />Back to overview</OverviewLink>
          <span aria-hidden="true">/</span>
          <span>Subscription Intelligence</span>
        </nav>
        {(review || expired || busy || error) && <ClearReview service="subscriptions" label="Start a new review" />}
      </div>
      <h1>{data ? 'Your recurring payments' : 'See where your money goes every month.'}</h1>
      {!data && <p>Review recurring payments and explore how you could save.</p>}
      {notice && !custom && <p role="status">{notice}</p>}
    </header>
    {error && <div id="review-error" role="alert" tabIndex={-1}>{error}</div>}
    {expired && data && <p>These results are a snapshot from this tab. Start a new review to use online review tools again.</p>}
    {!data && !expired && <StatementUpload files={files} busy={!!busy} change={change} submit={submit}
      backendStatus={backendStatus} retryConnection={retryConnection}
      resume={Object.keys(handles).length > 0} />}
    {review && !data && <>
      <p role="status">We need more information before we can estimate spending. Check the statements below and replace any incomplete files.</p>
      <Diagnostics docs={review.documents} files={filenames} warnings={review.warnings} />
    </>}
    {review && data && analysisId && <CancellationContext.Provider
      value={{ tracking, records, choices, disabled: expired || !!busy }}>
      <SpendingOverview data={data} docs={review.documents} />
      <ExplanationPanel key={`${analysisId}:${busy === 'edit'}:${expired}`}
        service="subscriptions" revision={expired ? undefined : analysisId} suspended={busy === 'edit'} />
      <TrackingSummary />
      {tracking.selected && !expired && !busy && <CancellationAssistance
        key={analysisId + tracking.selected} analysisId={analysisId} expire={failure} />}
      <fieldset className="review-sections" disabled={expired || !!busy}>
        {report && <RecommendationList report={report} reference={data.reference_date} ids={ids}
          choices={choices} setChoice={setChoice} dismissed={dismissed.map(item => item.recommendation_id)}
          dismiss={item => update(prev => ({ dismissed: [...prev.dismissed, item] }))} />}
        <section className="panel" id="plan-editor" tabIndex={-1}>
          <div className="row"><h2>Build your savings plan</h2>
            <button type="button" className="link" onClick={reset}>Reset preferences</button></div>
          {!ids.length ? <p>There are no likely subscriptions to include in a plan.</p> :
            <form onSubmit={e => { e.preventDefault(); generate() }}>
              <p>Mark subscriptions you rarely use to include them in your plan. Choose Essential or Protected for services you want to keep.</p>
              <label className="target">Monthly savings target in ₹ (optional)
                <input inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" placeholder="Enter amount" value={target}
                  onChange={e => { invalidate(); update({ target: e.target.value }) }} />
              </label>
              {records.map(c => <div key={c.subscription_id} className="preference-row">
                <Preference id={c.subscription_id} choices={choices} setChoice={setChoice} />
                <span>{inr(c.normalized_monthly_estimate)} / month</span>
              </div>)}
              {locked && <p>Every subscription is marked essential or protected. Change a preference to explore savings.</p>}
              <button className="primary mt-4">{busy === 'plan' ? 'Preparing your plan…' : 'Generate my savings plan'}<ArrowRight size={16} aria-hidden /></button>
            </form>}
          <div tabIndex={-1} id="plan-result">
            {custom && notice && <p role="status">{notice}</p>}
            {custom?.plan && <SavingsPlan value={custom.plan} records={records} />}
          </div>
        </section>
        {ids.length > 0 && <SavingsSimulator analysisId={analysisId} records={records} choices={choices}
          plan={custom?.plan || null} />}
      </fieldset>
      <SubscriptionList data={data} docs={review.documents} files={filenames} />
      <Diagnostics docs={review.documents} files={filenames} warnings={review.warnings} />
      <SpendingChart data={data} />
      {!expired && <TransactionCorrections key={analysisId} docs={review.documents} save={save} busy={!!busy} />}
    </CancellationContext.Provider>}
    {review && <StatementEvidence docs={review.documents} files={filenames} />}
  </div>
}
