import { useContext, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Copy, ExternalLink, X } from 'lucide-react'
import { ApiRequestError } from '../../api'
import { assistance, message } from './api'
import { inr, merchant, protectedId, renewalText, safeText } from './format'
import { CancellationContext, CancellationStatus } from './CancellationTracking'
import type { Assistance, BillingChannel } from './types'

const approved = new Set([
  'https://help.netflix.com/en/node/407',
  'https://support.spotify.com/in-en/article/cancel-premium/',
  'https://www.canva.com/help/cancel-canva-plan/',
  'https://support.google.com/googleplay/answer/7018481',
  'https://support.apple.com/en-in/118428',
  'https://www.aboutamazon.in/news/operations/contact-amazon-india-customer-service',
  'https://www.netflix.com/cancelplan',
  'https://play.google.com/store/account/subscriptions',
])

function OfficialLink({ url, label }: { url?: string; label: string }) {
  if (!url || !approved.has(url)) return null
  return <a className="link" target="_blank" rel="noopener noreferrer" href={url}>
    {label}<ExternalLink size={15} aria-hidden /><span className="sr-only">opens in a new tab</span>
  </a>
}

function Draft({ text }: { text: string }) {
  const field = useRef<HTMLTextAreaElement>(null)
  const [feedback, setFeedback] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setFeedback('Request copied.')
    } catch {
      field.current?.focus()
      field.current?.select()
      setFeedback('Clipboard unavailable. Select the message and copy it manually.')
    }
  }
  return <details>
    <summary>Cancellation request</summary>
    <textarea aria-label="Cancellation request" ref={field} readOnly rows={10} value={text} />
    <button className="link" onClick={copy}><Copy size={16} aria-hidden />Copy request</button>
    <p role="status">{feedback}</p>
  </details>
}

function CostSummary({ data }: { data: Assistance }) {
  const monthly = data.billing_frequency === 'monthly'
  const equivalent = <div><dt>Monthly equivalent</dt><dd>{inr(data.normalized_monthly_expenditure)}</dd></div>
  return <>
    <dl className="savings-figures cancel-costs">
      <div><dt>{monthly ? 'Current monthly cost' : 'Latest payment · ' + data.billing_frequency}</dt>
        <dd>{inr(data.current_observed_payment)}</dd></div>
      {!monthly && equivalent}
      <div><dt>Potential annual savings</dt><dd>{inr(data.potential_annual_savings)}</dd></div>
    </dl>
    {!monthly && <p>Monthly figures are averages. No refund is implied.</p>}
    <details>
      <summary>Financial breakdown</summary>
      <dl className="cancel-costs">
        {monthly && equivalent}
        <div><dt>Annual projection</dt><dd>{inr(data.annualized_expenditure)}</dd></div>
        <div><dt>Potential monthly savings</dt><dd>{inr(data.potential_monthly_savings)}</dd></div>
      </dl>
      <p>Savings depend on future charges and cancellation terms.</p>
    </details>
  </>
}

function Instructions({ data }: { data: Assistance }) {
  const g = data.guidance
  const title = { verified: 'Verified instructions', support_only: 'Official support guidance',
    general: 'General cancellation guidance' }[g.verification_status]
  return <>
    <h3>{title}</h3>
    <ol>{g.instructions.map(step => <li key={step}>{step}</li>)}</ol>
    {g.support_may_be_required && <p>You may need to contact support.</p>}
    <div className="row">
      <OfficialLink url={g.official_help_url} label="Official help" />
      {g.verification_status === 'verified' && <OfficialLink url={g.management_url} label="Manage subscription" />}
    </div>
    <details>
      <summary>Important considerations and alternatives</summary>
      {g.considerations.map(item => <p key={item}>{item}</p>)}
      <h3>Other options</h3>
      {g.alternatives.map(item => <p key={item}>{item}</p>)}
      {data.warnings.map(item => <p key={item}>{item}</p>)}
    </details>
    <Draft text={data.cancellation_request} />
    <CancellationStatus id={data.subscription_id} />
    <p className="check-line">{safeText(data.disclaimer)}</p>
    <p className="check-line">PaisaGuard provides guidance only. It does not cancel subscriptions
      or change payment mandates.</p>
  </>
}

export function CancellationAssistance({ analysisId, expire }: {
  analysisId: string; expire: (error: unknown) => void
}) {
  const { choices, tracking: { selected: id, select } } = useContext(CancellationContext)!
  const locked = protectedId(choices, id)
  const dialog = useRef<HTMLDialogElement>(null)
  const [channel, setChannel] = useState<BillingChannel>('unknown')
  const [data, setData] = useState<Assistance>()
  const [error, setError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [loading, setLoading] = useState(true)
  const expireRef = useRef(expire)
  useLayoutEffect(() => { expireRef.current = expire })
  useLayoutEffect(() => {
    const node = dialog.current!
    const opener = document.activeElement
    node.showModal()
    return () => {
      node.close()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus({preventScroll: true})
      else document.getElementById('plan-editor')?.focus()
    }
  }, [])

  useEffect(() => {
    if (locked) return
    let active = true
    // Defer dispatch until the mount is stable under StrictMode.
    async function load() {
      if (!active) return
      try {
        const result = await assistance(analysisId, id, channel)
        if (active) setData(result)
      } catch (e) {
        if (!active) return
        if (e instanceof ApiRequestError && ['unknown_analysis', 'unknown_session'].includes(e.code)) {
          expireRef.current(e)
        } else setError(message(e))
      } finally {
        if (active) setLoading(false)
      }
    }
    queueMicrotask(load)
    return () => { active = false }
  }, [analysisId, id, channel, attempt, locked])

  const name = data && data.provider_id !== 'unknown' ? safeText(data.display_name) : merchant(id)
  const longName = name.length > 48
  const options = { direct: longName ? 'Directly through the provider' : 'Directly through ' + name, apple: 'Apple App Store',
    google_play: 'Google Play', third_party: 'Another provider', unknown: "I'm not sure" }
  function request(next: BillingChannel) {
    setLoading(true)
    setError('')
    setChannel(next)
    setAttempt(n => n + 1)
  }
  return <dialog ref={dialog} className="cancel-drawer" aria-labelledby="cancel-title"
    onCancel={event => { event.preventDefault(); select('') }}>
    <div className="row cancel-heading">
      <h2 id="cancel-title">{locked ? 'Update reported status' :
        longName ? 'Cancellation help' : name + ' cancellation help'}</h2>
      <button className="link" onClick={() => select('')}><X size={18} aria-hidden />Close</button>
    </div>
    <div className="cancel-content">
      {locked ? <>
        <p><strong>{name}</strong> is {choices[id]}. You can update your report without changing this preference.</p>
        <CancellationStatus id={id} />
      </> : <>
      {longName && <p className="mb-3"><strong>{name}</strong></p>}
      {data && <>
        <CostSummary data={data} />
        <p>{renewalText(data.estimated_next_renewal)}</p>
        <h3><label htmlFor="billing-channel">How did you subscribe?</label></h3>
        <p id="billing-hint">The company that bills you controls renewal. Check your receipt if unsure.</p>
        <select id="billing-channel" aria-describedby="billing-hint" value={channel}
          onChange={e => request(e.target.value as BillingChannel)}>
          <option value="unknown">{options.unknown}</option>
          {data.supported_routes.filter(key => key !== 'unknown').map(key =>
            <option key={key} value={key}>{options[key]}</option>)}
        </select>
      </>}
      {loading ? <p role="status">Loading guidance…</p> : error ?
        <div role="alert">{error}<div><button className="link" onClick={() => request(channel)}>Try again</button></div></div>
        : data && data.billing_channel === channel && <Instructions data={data} />}
      </>}
    </div>
  </dialog>
}
