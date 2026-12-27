import { ApiRequestError, requestJson } from '../../api'
import type { Choices, Report, Review, Simulation, Statement, Upload } from './types'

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
    if (error.code === 'sarvam_poll_timeout') return 'Processing is still underway. Resume this review to check again.'
    if (error.code === 'timeout') return 'The request timed out. Check your connection before trying again.'
    if (error.status === 409) return 'A review is already in progress. Please wait before trying again.'
    if (error.status === 422) return 'Check the submitted values and file formats, then try again.'
  }
  return 'We could not complete your request. Check your connection and try again.'
}
