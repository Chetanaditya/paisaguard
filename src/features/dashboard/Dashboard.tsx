import { ArrowRight, PiggyBank, ReceiptText, Tag, type LucideIcon } from 'lucide-react'
import type { Service } from '../reviews/reviewState'
import type { FinancialOverview } from './financialOverview'
import { formatINR, positive } from './money'

import { useReviews } from '../reviews/ReviewProvider'
import { ClearReview } from '../reviews/ReviewControls'
import { getReviewLastUpdated } from '../reviews/reviewSelectors'
import { PriorityActions } from './PriorityActions'
import { SubscriptionOverview } from './SubscriptionOverview'
import { actionLabels } from './actionCopy'
import { DashboardLink } from './reviewNavigation'
import './dashboard.css'

type Navigation = {
  services: { id: Service; title: string; icon: LucideIcon }[]
  hrefFor: (id: Service) => string
}
type Props = Navigation & { overview: FinancialOverview }

const welcome = {
  offers: {
    description: 'See what an offer really costs once EMIs, fees and other charges are included.',
    documents: 'Two quotations, offer screenshots or financing documents.',
    action: 'Compare offers',
  },
  bills: {
    description: 'Check whether an invoice matches the price and plan you agreed to.',
    documents: 'Your agreement or plan confirmation and the invoice you want to check.',
    action: 'Check a bill',
  },
  subscriptions: {
    description: 'Find recurring payments, price increases and possible savings.',
    documents: 'Bank or card statements showing your recurring payments.',
    action: 'Review subscriptions',
  },
}

function IllustrativeComparison() {
  return <figure className="pg-offer-demo" aria-label="Illustrative comparison of two financing offers">
    <figcaption>
      <span className="pg-demo-kicker">Illustrative example</span>
      <span className="pg-demo-title">Compare the total, not just the EMI</span>
    </figcaption>
    <div className="pg-demo-offers">
      <div className="pg-demo-offer">
        <div className="pg-demo-offer-head"><span>Offer A</span><strong>₹54,200</strong></div>
        <div className="pg-demo-bar" aria-hidden="true"><i style={{ width: '100%' }}/></div>
        <p>Total payable</p>
      </div>
      <div className="pg-demo-offer pg-demo-offer--lower">
        <div className="pg-demo-offer-head"><span>Offer B</span><strong>₹48,600</strong></div>
        <div className="pg-demo-bar" aria-hidden="true"><i style={{ width: '89.7%' }}/></div>
        <p><span>Total payable</span><span className="pg-demo-best">₹5,600 lower</span></p>
      </div>
    </div>
    <p className="pg-demo-note">Example figures only. Not based on your documents or offers.</p>
  </figure>
}

export function DashboardWelcome({ services }: Navigation) {
  function focusServices() {
    const heading = document.getElementById('services-heading')
    if (!heading) return
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    heading.scrollIntoView({ behavior: reduceMotion ? 'auto' : 'smooth', block: 'start' })
    heading.focus({ preventScroll: true })
  }

  return <div className="pg-dashboard pg-welcome" data-testid="active-reviews-empty">
    <section className="pg-hero" aria-labelledby="welcome-heading">
      <div className="pg-hero-copy">
        <h1 id="welcome-heading">Every rupee deserves a second look.</h1>
        <p className="pg-hero-lead">Compare offers, uncover unnecessary charges and take control of recurring expenses.</p>
        <div className="pg-hero-actions">
          <button type="button" className="pg-primary-action" data-testid="start-review-button" onClick={focusServices}>
            Start a review <ArrowRight size={18} aria-hidden="true"/>
          </button>
          <p className="pg-hero-note">Use documents you already have. Reviews stay in this tab.</p>
        </div>
      </div>
      <IllustrativeComparison/>
    </section>
    <section className="pg-services" aria-labelledby="services-heading">
      <header className="pg-section-intro">
        <h2 id="services-heading" tabIndex={-1}>Your financial clarity starts here.</h2>
        <p>Choose one review to begin. Upload documents as PDF, PNG, JPG or WEBP.</p>
      </header>
      <div className="pg-highlights">
        {services.map(({ id, title, icon: Icon }) => {
          const { description, documents, action } = welcome[id]
          return <article className="pg-service-card" data-service={id} key={id} data-testid={`service-card-${id}`}>
            <div className="pg-service-visual" aria-hidden="true">
              <span className="pg-service-icon"><Icon size={22}/></span>
              <span className="pg-service-motif">
                {id === 'offers' ? <><i/><i/></> : id === 'bills' ? <><i/><i/><i/></> : <><i/><i/><i/></>}
              </span>
            </div>
            <div className="pg-service-copy">
              <h3>{title}</h3>
              <p>{description}</p>
              <p className="pg-document">{documents}</p>
            </div>
            <DashboardLink selection={{target:{service:id,section:'review-start'}}} origin={'welcome-' + id}>
              {action} <ArrowRight size={16} aria-hidden="true"/>
            </DashboardLink>
          </article>
        })}
      </div>
    </section>
  </div>
}

const statusCopy = {
  analyzing: 'Analysis in progress', planning: 'Building your plan', recalculating: 'Updating figures',
  empty: 'No review yet', complete: 'Complete', incomplete: 'Details needed',
  expired: 'Review expired', error: 'Unable to finish the last update',
}

const amount = (value: string | null) => formatINR(value) ?? 'Unavailable'

function Highlights({ overview }: Props) {
  const { offer, bill, subscription: sub } = overview
  const current = (id: Service) => overview.reviews.some(r => r.service === id && r.status === 'complete' && !r.snapshot)
  // An empty/zero plan is not a savings highlight (Stage 7E).
  const plan = sub?.plan && positive(sub.plan.annualSavings) ? sub.plan : null
  const planOverlapsTracking = !!plan && !!sub && [sub.tracking.planned, sub.tracking.requested, sub.tracking.completed]
    .some(row => row.subjects.some(subject => plan.subjects.includes(subject)))
  return <div className="pg-highlights">
    {offer && current('offers') && positive(offer.opportunity) &&
      <article>
        <Tag className="pg-icon" size={21} aria-hidden/>
        <h2>Potential purchase savings</h2>
        <strong>{amount(offer.opportunity)}</strong>
        <p>Offer {offer.lowerCost} has the lower total payable after financing and charges. One-time difference.</p>
        <p>{offer.options.map(o => <span key={o.option}>Offer {o.option} {amount(o.effectiveCost)} </span>)}</p>
        <DashboardLink selection={{target:{service:'offers',section:'offer-summary-heading'}}} origin="offer-card">
          {actionLabels.compareOffers} <ArrowRight aria-hidden size={16}/>
        </DashboardLink>
        <details className="pg-detail">
          <summary>Cost breakdown</summary>
          <DashboardLink selection={{target:{service:'offers',section:'offer-table-heading'}}} origin="offer-cost-card">
            Review effective costs <ArrowRight aria-hidden size={16}/>
          </DashboardLink>
        </details>
      </article>}
    {bill && current('bills') && positive(bill.disputed) &&
      <article>
        <ReceiptText className="pg-icon" size={21} aria-hidden/>
        <h2>Bill amount in question</h2>
        <strong>{amount(bill.disputed)}</strong>
        <p>Billed {amount(bill.billed)} · Expected {amount(bill.expected)}</p>
        <p>Confirmed arithmetic discrepancy {amount(bill.confirmed)}</p>
        {positive(bill.conditional) && <p>{amount(bill.conditional)} in conditional charges needs provider clarification.</p>}
        {positive(bill.conditional) && <DashboardLink
          selection={{target:{service:'bills',section:'bill-findings-heading'}}} origin="bill-card">
          {actionLabels.clarifyCharges} <ArrowRight aria-hidden size={16}/>
        </DashboardLink>}
        {positive(bill.confirmed) && <DashboardLink selection={{target:{service:'bills',section:'bill-tax-heading'}}} origin="bill-tax-card">
          {actionLabels.checkArithmetic} <ArrowRight aria-hidden size={16}/>
        </DashboardLink>}
        {!positive(bill.confirmed) && !positive(bill.conditional) && <DashboardLink
          selection={{target:{service:'bills',section:'bill-charges-heading'}}} origin="bill-comparison-card">
          Review charge comparison <ArrowRight aria-hidden size={16}/>
        </DashboardLink>}
        {positive(bill.conditional) && <details className="pg-detail">
          <summary>More bill details</summary>
          <DashboardLink selection={{target:{service:'bills',section:'bill-charges-heading'}}} origin="bill-charges-card">
            Review charge comparison <ArrowRight aria-hidden size={16}/>
          </DashboardLink>
          <DashboardLink selection={{target:{service:'bills',section:'bill-dispute-heading'}}} origin="bill-dispute-card">
            View dispute message <ArrowRight aria-hidden size={16}/>
          </DashboardLink>
        </details>}
      </article>}
    {sub && current('subscriptions') &&
      <article>
        <PiggyBank className="pg-icon" size={21} aria-hidden/>
        <h2>{plan ? 'Potential annual savings' : 'Monthly subscription cost'}</h2>
        <strong>{amount(plan ? plan.annualSavings : sub.monthly)}</strong>
        <p>{plan ? amount(plan.monthlySavings) + ' per month, estimated from your plan.' :
          'Use your recurring payments and preferences to build a savings plan.'}
          {planOverlapsTracking && ' This estimate may overlap with cancellations you have reported.'}</p>
        <DashboardLink selection={{target:{service:'subscriptions',section:plan ? 'plan-result' : 'plan-editor'}}}
          origin={plan ? 'plan-card' : 'plan-editor-card'}>
          {plan ? actionLabels.continuePlan : 'Build a savings plan'} <ArrowRight aria-hidden size={16}/>
        </DashboardLink>
      </article>}
  </div>
}

function Directory({ overview, services, hrefFor }: Props) {
  const { state } = useReviews()
  const { offer, bill, subscription } = overview
  const summaries = {
    offers: offer?.comparable && offer.difference !== null && offer.difference !== '0.00' && !offer.difference.startsWith('-')
      ? 'Both offers have comparable total costs.'
      : offer?.comparable && offer.difference === '0.00' ? 'The offers have the same total cost.'
      : offer?.warnings.uncertainCharges ? 'Confirm which charges are required and already included in instalments.'
      : 'Complete both offers’ costs before comparing them.',
    bills: bill?.warnings.providerMismatch ? 'Check that both documents are from the same provider.' :
      bill?.warnings.missingAgreementPrice ? 'Add the agreed price to compare this bill.' :
      bill?.comparable ? 'Agreement and invoice compared.' : 'Check the agreement and invoice details.',
    subscriptions: subscription ? 'Recurring payments estimated from statement coverage.' : 'Check statement coverage and missing entries.',
  }
  return <section className="pg-block" aria-labelledby="directory-heading">
    <h2 id="directory-heading">Your reviews</h2>
    {services.map(({ id, title, icon: Icon }) => {
      const review = overview.reviews.find(r => r.service === id)!
      const updated = getReviewLastUpdated(state,id)
      const empty = review.status === 'empty'
      const busy = !!state[id].busy
      const data = { offers: offer, bills: bill, subscriptions: subscription }[id]
      const label = empty ? 'Start review' : busy ? 'View progress' : review.snapshot ? 'View snapshot' : 'Open review'
      const incomplete = review.status === 'incomplete' && overview.actions.find(action =>
        action.navigation.service === id && action.navigation.intent === 'correctInformation')
      return <article className="pg-entry" key={id}>
        <Icon size={22} aria-hidden/>
        <div>
          <h3>{title}</h3>
          <p><span className="pg-status" data-status={review.status}>{statusCopy[review.status]}</span>{review.corrected && ' · Uses your corrections'}
            {updated != null && <> · Updated <time dateTime={new Date(updated).toISOString()}>
              {new Date(updated).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kolkata' })}</time></>}
          </p>
          {review.snapshot && <p>Previous result only. {review.status === 'expired' && 'Start a new review to make changes.'}</p>}
          {review.invalid ? <p>Unable to read this result. Start a new review.</p> :
            (data || review.status === 'incomplete') && <p>{summaries[id]}</p>}
        </div>
        <div className="pg-controls">
          {incomplete ? <DashboardLink selection={{action:incomplete}} origin={id + '-directory-incomplete'}
            label={'Complete ' + title + ' review'}>{actionLabels.correctInformation} <ArrowRight size={16} aria-hidden/></DashboardLink>
            : <DashboardLink selection={{target:{service:id,section:'review-start'}}} origin={id + '-directory'}
              label={label + ' for ' + title}>{label} <ArrowRight size={16} aria-hidden/></DashboardLink>}
          {!empty && !busy && <ClearReview service={id} label={`Start a new ${id === 'subscriptions' ? 'subscription' : id.slice(0, -1)} review`}
            onConfirmed={() => { window.location.hash = hrefFor(id) }}/>}
        </div>
      </article>
    })}
  </section>
}

export function Dashboard(props: Props & { expanded: boolean; setExpanded: (value: boolean) => void }) {
  const { overview, expanded, setExpanded } = props
  const sub = overview.reviews.find(r => r.service === 'subscriptions')!
  return <section className="pg-dashboard pg-overview tabular-nums" aria-labelledby="active-reviews-heading">
    <header className="pg-overview-header">
      <h1 id="active-reviews-heading">Your financial overview</h1>
      <p>Based on the reviews in this session.</p>
    </header>
    <Highlights {...props}/>
    <PriorityActions overview={overview} expanded={expanded} setExpanded={setExpanded}/>
    {overview.subscription && <SubscriptionOverview data={overview.subscription}
      snapshot={sub.snapshot} expired={sub.status === 'expired'} corrected={sub.corrected}/>}
    <Directory {...props}/>
  </section>
}
