import type { Action, Intent } from './actions'
import type { FinancialOverview } from './financialOverview'
import { displaySubscription } from './merchantIdentity.ts'
import { formatINR, positive } from './money.ts'

export const actionLabels = {
  clarifyCharges: 'Review disputed charges', checkArithmetic: 'Check billing error',
  compareOffers: 'Compare total costs', reviewIncrease: 'Investigate price increase',
  continuePlan: 'View savings plan', compareOverlap: 'Compare alternatives',
  checkDuplicate: 'Review possible duplicate', manageRequest: 'Manage cancellation status',
  reviewRenewal: 'Review renewal', correctInformation: 'Complete review',
} satisfies Record<Intent, string>

export const subscriptionNames = (subjects: string[]) => new Intl.ListFormat('en-IN').format(subjects.map(displaySubscription))

export function actionExplanation(action: Action, overview: FinancialOverview) {
  const { offer, bill, subscription } = overview
  const { intent, subjects } = action.navigation
  const name = subjects.length ? subscriptionNames(subjects) : null
  switch (intent) {
    case 'compareOffers':
      if (offer?.lowerCost && positive(offer.opportunity))
        return `Offer ${offer.lowerCost} costs ${formatINR(offer.opportunity)} less after financing and additional charges.`
      break
    case 'clarifyCharges':
      if (positive(bill?.conditional)) return `${formatINR(bill?.conditional)} in charges requires clarification from your provider.`
      break
    case 'checkArithmetic':
      if (positive(bill?.confirmed)) return `The invoice calculation shows a ${formatINR(bill?.confirmed)} overcharge.`
      break
    case 'reviewIncrease': {
      const change = subscription?.changes.filter(item => subjects.includes(item.subject) && positive(item.change))
        .sort((a,b) => (b.date ?? '').localeCompare(a.date ?? ''))[0]
      if (change?.previous && change.current) {
        const subject = displaySubscription(change.subject)
        const payment = subject.startsWith('Recurring payment') ? 'A recurring payment' : `Your ${subject} payment`
        return `${payment} increased from ${formatINR(change.previous)} to ${formatINR(change.current)}` +
          (change.percent === null ? '.' : `, a ${change.percent}% increase.`)
      }
      break
    }
    case 'continuePlan':
      if (positive(subscription?.plan?.monthlySavings))
        return `Based on your preferences, you could reduce monthly subscription spending by ${formatINR(subscription?.plan?.monthlySavings)}.`
      break
    case 'compareOverlap': {
      const match = subscription?.recommendations.find(item => item.category === 'overlap' &&
        item.subjects.length === subjects.length && subjects.every(subject => item.subjects.includes(subject)))
      if (name && match && positive(match.combinedMonthly))
        return `${name} cost ${formatINR(match.combinedMonthly)} per month together. Compare the benefits you use.`
      return 'Compare the benefits you use and review one alternative at a time.'
    }
    case 'manageRequest':
      return `Your reported cancellation${name ? ` for ${name}` : ''} is available for review. Actual savings remain unverified.`
  }
  return action.reason
}
