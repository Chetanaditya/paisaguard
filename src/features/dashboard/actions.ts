import type { Service } from '../reviews/reviewState'

// Priority is about evidence and next steps, never comparison of unlike amounts.
const rules = {
  checkArithmetic: [1, 'Invoice arithmetic shows an overcharge.'],
  reviewRenewal: [2, 'An estimated renewal is within seven days. Confirm the date.'],
  correctInformation: [3, 'More information is needed for a reliable comparison.'],
  checkDuplicate: [4, 'Similar payments need verification before seeking recovery.'],
  clarifyCharges: [5, 'Part of the difference depends on the agreement.'],
  manageRequest: [6, 'A cancellation request was reported and may need follow-up.'],
  compareOffers: [7, 'Comparable total purchase costs differ.'],
  reviewIncrease: [8, 'An observed payment increased.'],
  continuePlan: [9, 'A personalized estimate is available for review.'],
  compareOverlap: [10, 'The alternatives are mutually exclusive.'],
} as const

export type Intent = keyof typeof rules
export function action(service: Service, reviewId: string, intent: Intent, subjects: string[] = []) {
  const [priority, reason] = rules[intent]
  return { id: [reviewId, intent, ...subjects].join('/'), priority, reason,
    navigation: { service, reviewId, intent, subjects } }
}

export type Action = ReturnType<typeof action>
export function prioritize(actions: Action[]) {
  return [...new Map(actions.map(item => [item.id, item])).values()]
    .sort((a,b) => a.priority - b.priority || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))
}

export function dateOnly(value: unknown) {
  if (typeof value !== 'string' || !/^\d{4}-\d\d-\d\d$/.test(value)) return null
  const date = new Date(value)
  return Number.isFinite(date.getTime()) && date.toISOString().startsWith(value) ? value : null
}

export function upcoming(date: string | null, reference?: string) {
  if (!date || !reference || !dateOnly(reference)) return false
  const days = (Date.parse(date) - Date.parse(reference)) / 86400000
  return days >= 0 && days <= 7
}
