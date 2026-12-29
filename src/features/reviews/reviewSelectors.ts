import type { Reviews, Service } from './reviewState'

export const getOfferReview = (state: Reviews) => state.offers
export const getBillReview = (state: Reviews) => state.bills
export const getSubscriptionReview = (state: Reviews) => state.subscriptions
export const getCancellationTracking = (state: Reviews) => state.subscriptions.reports
export const getReviewLastUpdated = (state: Reviews, key: Service) => state[key].updatedAt

export function getReviewStatus(state: Reviews, key: Service) {
  const review = state[key]
  const result = review.result
  const expired = key === 'subscriptions' && state.subscriptions.expired
  // Malformed response shapes must degrade to incomplete, never throw (Stage 7E).
  const complete = !result ? false : 'comparison' in result ? !!result.comparison?.comparable :
    'summary' in result ? !!result.summary?.comparable : !!(result.complete && result.analysis)
  const corrected = !!result && ('based_on_user_corrections' in result ? !!result.based_on_user_corrections :
    !!result.documents?.some(doc => doc.transactions?.some(t => t.corrections?.length > 0)))
  return {
    service: key, id: review.id, analyzedAt: review.analyzedAt, updatedAt: review.updatedAt,
    analysisId: result && 'analysis_id' in result ? result.analysis_id : null,
    authorization: key !== 'subscriptions' ? 'not_required' : expired ? 'unavailable' :
      state.subscriptions.result?.analysis_id ? 'checked_on_request' : 'none',
    status: expired ? 'expired' : review.busy === 'upload' ? 'analyzing' :
      review.busy === 'edit' ? 'recalculating' : review.busy === 'plan' ? 'planning' :
      review.error ? 'error' : !result ? 'empty' : complete ? 'complete' : 'incomplete',
    complete, corrected,
    availability: !result ? 'unavailable' : complete ? 'available' :
      'analysis' in result && !result.analysis ? 'unavailable' : 'partial',
  } as const
}

export function getAvailableReviews(state: Reviews) {
  return (['offers', 'bills', 'subscriptions'] as const)
    .filter(key => state[key].result)
    .map(key => getReviewStatus(state, key))
}
