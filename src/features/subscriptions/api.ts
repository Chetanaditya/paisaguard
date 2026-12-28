import { ApiRequestError, requestJson } from '../../api'
import type { Assistance, BillingChannel, Choices, Report, Review, Simulation, Statement, Upload } from './types'

function post<T>(path: string, payload: object) {
  const multipart = payload instanceof FormData
  return requestJson<T>('/api/subscriptions/' + path, {
    method: 'POST', credentials: 'include',
    headers: multipart ? undefined : { 'Content-Type': 'application/json' },
    body: multipart ? payload : JSON.stringify(payload),
  }, multipart ? 240000 : 20000)
}

export function analyse(files: Upload[], submission: string, handles: Record<number, string>) {
  const form = new FormData()
  files.forEach(({ file }) => form.append('files', file))
  form.append('submission_id', submission)
  if (Object.keys(handles).length) form.append('resume_job_ids', JSON.stringify(handles))
  return post<Review>('analyze', form)
}

export function recommend(analysis_id: string, choices: Choices, target: string, dismissed: string[]) {
  const ids = (choice: string) => Object.keys(choices).filter(id => choices[id] === choice)
  return post<Report>('recommendations', {
    analysis_id, preferences: {
      essential_ids: ids('essential'), protected_ids: ids('protected'), rarely_used_ids: ids('rarely_used'),
      monthly_savings_target: target.trim() || null, dismissed_recommendation_ids: dismissed,
    },
  })
}

// A successful HTTP status does not guarantee that a proxy or older server returned this schema.
function validAssistance(data: Assistance, id: string, channel: BillingChannel) {
  const g = data?.guidance
  const text = (s: unknown) => typeof s === 'string' && s.trim().length > 0
  const list = (v: unknown) => Array.isArray(v) && v.every(text)
  const date = data?.estimated_next_renewal
  return data?.subscription_id === id && data.billing_channel === channel && g &&
    [data.display_name, data.provider_id, data.disclaimer, data.cancellation_request].every(text) &&
    ['monthly', 'quarterly', 'annual'].includes(data.billing_frequency) &&
    [data.current_observed_payment, data.normalized_monthly_expenditure, data.annualized_expenditure,
      data.potential_monthly_savings, data.potential_annual_savings].every(
      v => typeof v === 'string' && /^\d+(\.\d{1,2})?$/.test(v)) &&
    (date == null || (typeof date === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(date) &&
      Number.isFinite(Date.parse(date)) && new Date(date).toISOString().startsWith(date))) &&
    list(data.supported_routes) && data.supported_routes.every(route =>
      ['direct', 'google_play', 'apple', 'third_party', 'unknown'].includes(route)) &&
    ['verified', 'support_only', 'general'].includes(g.verification_status) &&
    typeof g.support_may_be_required === 'boolean' && list(g.instructions) && g.instructions.length > 0 &&
    list(g.considerations) && list(g.alternatives) && list(data.warnings)
}

export async function assistance(analysis_id: string, subscription_id: string, billing_channel: BillingChannel) {
  const data = await post<Assistance>('cancellation-assistance', { analysis_id, subscription_id, billing_channel })
  if (!validAssistance(data, subscription_id, billing_channel)) {
    throw new ApiRequestError(502, 'invalid_guidance', 'Incomplete guidance', null)
  }
  return data
}

export function simulate(analysis_id: string, selected_ids: string[]) {
  return post<Simulation>('simulate', { analysis_id, selected_ids })
}

export function recalculate(analysis_id: string, statements: Statement[]) {
  return post<Review>('recalculate', { analysis_id, statements })
}

export function message(error: unknown) {
  if (error instanceof ApiRequestError) {
    if (['unknown_analysis', 'unknown_session', 'invalid_resume'].includes(error.code))
      return 'This review has expired or is unavailable. Start a new review to continue.'
    if (error.code === 'account_mismatch') return 'Choose statements for the same bank account.'
    if (error.code === 'invalid_selection') return 'This subscription is unavailable for this review.'
    if (error.code === 'invalid_guidance') return 'The guidance was incomplete. Please try again.'
    if (error.code === 'incomplete_review') return 'Complete the statement review first.'
    if (error.code === 'sarvam_poll_timeout') return 'Processing is still underway. Resume this review to check again.'
    if (error.code === 'timeout') return 'The request timed out. Check your connection before trying again.'
    if (error.status === 409) return 'A review is already in progress. Please wait before trying again.'
    if (error.status === 422) return 'Check the submitted values and file formats, then try again.'
  }
  return 'We could not complete your request. Check your connection and try again.'
}
