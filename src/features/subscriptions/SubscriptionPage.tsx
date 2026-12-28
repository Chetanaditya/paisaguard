import { useRef, useState } from 'react'
import { ArrowLeft, ArrowRight } from 'lucide-react'
import { ApiRequestError, type BackendStatus } from '../../api'
import { analyse, message, recalculate, recommend } from './api'
import { eligible, inr, protectedId } from './format'
import { StatementUpload } from './StatementUpload'
import { Diagnostics, StatementEvidence, TransactionCorrections } from './Statements'
import { SpendingChart, SpendingOverview, SubscriptionList } from './Spending'
import { Preference, RecommendationList } from './RecommendationList'
import { SavingsPlan, SavingsSimulator } from './SavingsPlan'
import type { Choice, Choices, Insight, Report, Review, Statement, Upload } from './types'
import './subscriptions.css'
import { CancellationContext, TrackingSummary, useTracking } from './CancellationTracking'
import { CancellationAssistance } from './CancellationAssistance'

interface Props {
  backendStatus: BackendStatus
  retryConnection: () => void
}

export default function SubscriptionPage({ backendStatus, retryConnection }: Props) {
  const [files, setFiles] = useState<Upload[]>([])
  const submission = useRef('')
  const handles = useRef<Record<number, string>>({})
  const [review, setReview] = useState<Review>()
  const [custom, setCustom] = useState<Report>()
  const [target, setTarget] = useState('')
  const [choices, setChoices] = useState<Choices>({})
  const [dismissed, setDismissed] = useState<Insight[]>([])
  const [busy, setBusy] = useState('')
  const [expired, setExpired] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [revision, setRevision] = useState(0)
  const pending = useRef(false)
  const tracking = useTracking()
  const data = review?.complete ? review.analysis : null
  const analysisId = review?.analysis_id
  const report = custom || review?.recommendations
  const records = data ? eligible(data) : []
  const ids = records.map(c => c.subscription_id)
  const locked = ids.every(id => protectedId(choices, id))

  function invalidate() {
    setCustom(undefined)
    setRevision(n => n + 1)
    setNotice('')
    setError('')
  }
  function reset() {
    invalidate()
    setChoices({})
    setTarget('')
    setDismissed([])
  }
  function change(next: Upload[]) {
    tracking.clear()
    reset()
    setFiles(next)
    setExpired(false)
    setReview(undefined)
    handles.current = {}
    submission.current = crypto.randomUUID()
  }
  function failure(e: unknown) {
    if (e instanceof ApiRequestError) {
      if (['invalid_resume', 'unknown_session', 'unknown_analysis'].includes(e.code)) setExpired(true)
      if (e.code === 'sarvam_poll_timeout' && files.length === 1) {
        const handle = (e.details as { resume_job_id?: string })?.resume_job_id
        if (handle) handles.current = {0: handle}
      }
    }
    setError(message(e))
    requestAnimationFrame(() => document.getElementById('review-error')?.focus())
  }

  async function run(kind: string, work: () => Promise<void>) {
    if (pending.current || expired) return
    pending.current = true
    setBusy(kind)
    setError('')
    setNotice('')
    try { await work() } catch (e) { failure(e) }
    finally { pending.current = false; setBusy('') }
  }

  function update(result: Review) {
    invalidate()
    setReview(result)
    setDismissed([])
    const valid = result.analysis ? eligible(result.analysis).map(c => c.subscription_id) : []
    setChoices(prev => Object.fromEntries(Object.entries(prev).filter(([id]) => valid.includes(id))))
    handles.current = {}
    result.documents.forEach((doc, index) => {
      if (doc.resume_job_id) handles.current[index] = doc.resume_job_id
    })
    requestAnimationFrame(() => document.getElementById('review-start')?.focus())
  }

  function submit() {
    if (backendStatus !== 'connected') return
    void run('upload', async () => update(await analyse(files, submission.current, handles.current)))
  }
  function save(statements: Statement[]) {
    if (!analysisId) return
    tracking.select('')
    void run('edit', async () => {
      const result = await recalculate(analysisId, statements)
      const removed = tracking.reconcile(records, result)
      update(result)
      setNotice('Review updated. Generate a new plan to use the corrected payments.' +
        (removed ? ' Cancellation reports were cleared for subscriptions we could no longer match.' : ''))
    })
  }
  function setChoice(id: string, choice: Choice) {
    invalidate()
    setChoices(prev => ({...prev, [id]:choice}))
  }
  function generate() {
    if (!analysisId) return
    void run('plan', async () => {
      const validDismissals = dismissed.filter(item => item.category !== 'rarely_used' ||
        item.subscription_ids.some(key => choices[key] === 'rarely_used')).map(item => item.recommendation_id)
      const next = await recommend(analysisId, choices, target, validDismissals)
      setCustom(next)
      setRevision(n => n + 1)
      if (!next.plan) setNotice('Mark subscriptions you rarely use or set a target to see a plan.')
      requestAnimationFrame(() => document.getElementById('plan-result')?.focus())
    })
  }

  return <div className="subscriptions">
    <header id="review-start" tabIndex={-1}>
      <div className="row">
        <a className="link" href="#/"><ArrowLeft size={16} aria-hidden />Back to overview</a>
        {(review || expired) && <button className="link" disabled={!!busy} onClick={() => change([])}>Start a new review</button>}
      </div>
      <h1>Subscription Intelligence</h1>
      {!data && <p>Discover recurring payments, identify price increases and find opportunities to reduce your monthly spending.</p>}
      {notice && !custom && <p role="status">{notice}</p>}
    </header>
    {error && <div id="review-error" role="alert" tabIndex={-1}>{error}</div>}
    {!data && !expired && <StatementUpload files={files} busy={!!busy} change={change} submit={submit}
      backendStatus={backendStatus} retryConnection={retryConnection}
      resume={Object.keys(handles.current).length > 0} />}
    {review && !data && <>
      <p role="status">We need more information before we can estimate spending. Check the statements below and replace any incomplete files.</p>
      <Diagnostics docs={review.documents} files={files} warnings={review.warnings} />
    </>}
    {review && data && analysisId && <CancellationContext.Provider
      value={{ tracking, records, choices, disabled: expired || !!busy }}>
      <SpendingOverview data={data} docs={review.documents} />
      <TrackingSummary />
      {tracking.selected && !expired && !busy && <CancellationAssistance
        key={analysisId + tracking.selected} analysisId={analysisId} expire={failure} />}
      <fieldset className="review-sections" disabled={expired || !!busy}>
        {report && <RecommendationList report={report} reference={data.reference_date} ids={ids}
          choices={choices} setChoice={setChoice} dismissed={dismissed.map(item => item.recommendation_id)}
          dismiss={item => setDismissed(prev => [...prev, item])} />}
        <section className="panel" id="plan-editor" tabIndex={-1}>
          <div className="row"><h2>Build your savings plan</h2>
            <button type="button" className="link" onClick={reset}>Reset preferences</button></div>
          {!ids.length ? <p>There are no confirmed subscriptions available for a plan.</p> :
            <form onSubmit={e => { e.preventDefault(); generate() }}>
              <p>Essential services are necessary for you. Protected services are ones you want to keep. Neither can be selected. Only rarely used subscriptions enter your plan. Leave the rest undecided.</p>
              <label className="target">Monthly savings target in ₹ (optional)
                <input inputMode="decimal" pattern="[0-9]+([.][0-9]{1,2})?" placeholder="Enter amount" value={target}
                  onChange={e => { invalidate(); setTarget(e.target.value) }} />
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
        {ids.length > 0 && <SavingsSimulator key={revision} analysisId={analysisId} records={records} choices={choices}
          plan={custom?.plan || null} failure={failure} />}
      </fieldset>
      <SpendingChart data={data} />
      <SubscriptionList data={data} />
      <Diagnostics docs={review.documents} files={files} warnings={review.warnings} />
      {!expired && <TransactionCorrections key={analysisId} docs={review.documents} save={save} busy={!!busy} />}
    </CancellationContext.Provider>}
    {review && <StatementEvidence docs={review.documents} files={files} />}
  </div>
}
