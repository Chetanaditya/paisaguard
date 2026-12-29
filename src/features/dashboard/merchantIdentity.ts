import { eligible } from '../subscriptions/format.ts'
import type { Analysis } from '../subscriptions/types'

// Release vetted aliases only. An ambiguous alias gets a review-local record reference.
const displayNames = new Map([
  ['netflix', 'Netflix'], ['spotify', 'Spotify'], ['amazon prime', 'Amazon Prime'], ['canva pro', 'Canva Pro'],
  ['gym membership', 'Gym Membership'], ['google one', 'Google One'], ['icloud', 'iCloud'], ['coursera plus', 'Coursera Plus'],
])

export function displaySubscription(ref: string) {
  const localRecord = /^record-(\d+)$/.exec(ref)
  return displayNames.get(ref) ?? (localRecord ? 'Recurring payment ' + (Number(localRecord[1]) + 1) : 'Recurring payment')
}

export function subscriptionReferences(analysis: Analysis) {
  const candidates = eligible(analysis).sort((a,b) => a.subscription_id < b.subscription_id ? -1 : a.subscription_id > b.subscription_id ? 1 : 0)
  const counts = new Map<string, number>()
  for (const { merchant } of candidates) counts.set(merchant.key, (counts.get(merchant.key) ?? 0) + 1)
  // Number only unnamed records, so the first unknown payment is "Recurring payment 1"
  // regardless of how many vetted names precede it in sorted order.
  let unnamed = 0
  return new Map(candidates.map((row) => {
    const named = displayNames.has(row.merchant.key) && counts.get(row.merchant.key) === 1
    return [row.subscription_id, { row, ref: named ? row.merchant.key : 'record-' + unnamed++ }]
  }))
}
