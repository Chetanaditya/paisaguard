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
  offers: ['Compare the real cost of offers, including EMIs and additional charges.',
    'Two quotations, offer screenshots or financing documents.', 'Compare offers'],
  bills: ['Check whether your invoice matches the charges you agreed to.',
    'Your agreement or plan confirmation and the invoice you want to check.', 'Check a bill'],
  subscriptions: ['Find recurring payments, price increases and potential savings.',
    'Bank or card statements showing your recurring payments.', 'Review subscriptions'],
}

export function DashboardWelcome({ services }: Navigation) {
  return <div className="pg-dashboard pg-welcome" data-testid="active-reviews-empty">
    <header>
      <h1>Where could you save money?</h1>
      <p>Compare offers, check unexpected bills and understand recurring payments.</p>
    </header>
    <section aria-labelledby="services-heading">
      <h2 id="services-heading">Start a review</h2>
      <p>Upload documents as PDF, PNG, JPG or WEBP.</p>
      <div className="pg-highlights">
        {services.map(({ id, title, icon: Icon }) => {
          const [description, documents, action] = welcome[id]
          return <article key={id} data-testid={`service-card-${id}`}>
            <Icon className="pg-icon" size={23} aria-hidden/>
            <h3>{title}</h3>
            <p>{description}</p>
            <p className="pg-document">{documents}</p>
            <DashboardLink selection={{target:{service:id,section:'review-start'}}} origin={'welcome-' + id}>
              {action} <ArrowRight size={16} aria-hidden/>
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
  return <section className="pg-dashboard tabular-nums" aria-labelledby="active-reviews-heading">
    <header>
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
