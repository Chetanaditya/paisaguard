import { ArrowRight, CalendarClock, ClipboardCheck, Copy, FileQuestion, Layers,
  PiggyBank, ReceiptText, Tag, TrendingUp, RotateCcw } from 'lucide-react'
import type { FinancialOverview } from './financialOverview'
import { formatINR, positive } from './money'
import { actionExplanation, actionLabels, subscriptionNames } from './actionCopy'
import { DashboardLink } from './reviewNavigation'

const titles = {
  checkArithmetic: 'Review a billing error', reviewRenewal: 'Check an estimated renewal',
  correctInformation: 'Fill in missing review details', checkDuplicate: 'Check possible duplicate payments',
  clarifyCharges: 'Clarify unexpected charges', manageRequest: 'Follow up on cancellation',
  compareOffers: 'Compare total purchase costs', reviewIncrease: 'Review a subscription price increase',
  continuePlan: 'Review your savings plan', compareOverlap: 'Compare overlapping subscriptions',
}
const icons = {
  checkArithmetic: ReceiptText, reviewRenewal: CalendarClock, correctInformation: FileQuestion,
  checkDuplicate: Copy, clarifyCharges: ClipboardCheck, manageRequest: RotateCcw,
  compareOffers: Tag, reviewIncrease: TrendingUp, continuePlan: PiggyBank, compareOverlap: Layers,
}
const periods = {
  annual: 'per year', monthly: 'per month', per_payment: 'per payment', once: 'one-time', coverage: 'in statements',
}

export function PriorityActions({ overview, expanded, setExpanded }: {
  overview: FinancialOverview
  expanded: boolean
  setExpanded: (value: boolean) => void
}) {
  const { actions, facts } = overview
  return <section className="pg-block" aria-labelledby="priority-heading">
    <h2 id="priority-heading">What needs your attention</h2>
    {!actions.length && <p>No priority actions from your current reviews.</p>}
    <ol id="priority-actions">
      {(expanded ? actions : actions.slice(0, 4)).map(action => {
        const { id, navigation: { service, intent, subjects } } = action
        const impacts = facts.filter(f => {
          if (f.service !== service || !positive(f.amount)) return false
          if (intent === 'checkDuplicate')
            return f.intent === intent && f.evidence.startsWith('duplicate/' + subjects.join('/') + '/')
          if (intent === 'reviewIncrease')
            return f.classification === 'increase' && subjects.some(subject => f.evidence.startsWith(subject + '/'))
          return f.intent === intent
        })
        const fact = impacts.length === 1 ? impacts[0] : impacts.find(f => f.period === 'annual' && intent === 'continuePlan')
        const title = titles[intent]
        const Icon = icons[intent]
        const label = actionLabels[intent]
        const qualifier = subjects.length ? subscriptionNames(subjects)
          : intent === 'correctInformation' ? (service === 'subscriptions' ? 'subscriptions' : service === 'offers' ? 'offers' : 'your bill') : null
        return <li key={id} className="pg-action">
          <Icon className="pg-icon" size={19} aria-hidden/>
          <div><h3>{title}</h3><p>{actionExplanation(action, overview)}</p></div>
          {fact && <span className="pg-impact">{formatINR(fact.amount)} <small>
            {periods[fact.period]}
          </small></span>}
          <DashboardLink selection={{action}} origin={id} label={qualifier ? label + ' for ' + qualifier : label}>
            {label} <ArrowRight size={16} aria-hidden/>
          </DashboardLink>
        </li>
      })}
    </ol>
    {actions.length > 4 && <button className="pg-more" type="button" aria-expanded={expanded}
      aria-controls="priority-actions" onClick={() => setExpanded(!expanded)}>
      {expanded ? 'Show fewer actions' : 'View all actions'}
    </button>}
  </section>
}
