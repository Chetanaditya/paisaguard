/**
 * Minimal backend API client.
 *
 * The backend URL comes from VITE_API_URL (see .env.example) and defaults
 * to the local FastAPI dev server. No credentials of any kind live in the
 * frontend — the Sarvam API key exists only on the backend.
 */

export interface HealthResponse {
  status: 'ok'
  service: string
  environment: string
  sarvam_configured: boolean
}

export type BackendStatus = 'checking' | 'connected' | 'unavailable'

const DEFAULT_BASE_URL = 'http://127.0.0.1:8000'

export const API_BASE_URL = (
  (import.meta.env.VITE_API_URL as string | undefined)?.trim() || DEFAULT_BASE_URL
).replace(/\/+$/, '')

/**
 * Fetch the backend health endpoint once, with a hard timeout.
 * No retries: callers decide how to present unavailability.
 */
export async function fetchHealth(options: {
  signal?: AbortSignal
  timeoutMs?: number
} = {}): Promise<HealthResponse> {
  const { signal, timeoutMs = 5000 } = options
  const controller = new AbortController()
  const onOuterAbort = () => controller.abort()
  signal?.addEventListener('abort', onOuterAbort, { once: true })
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(`${API_BASE_URL}/api/health`, {
      signal: controller.signal,
      headers: { Accept: 'application/json' },
    })
    if (!response.ok) {
      throw new Error(`Backend health check failed with status ${response.status}`)
    }
    const data = (await response.json()) as HealthResponse
    if (data.status !== 'ok') {
      throw new Error('Backend health check returned an unexpected status')
    }
    return data
  } finally {
    clearTimeout(timer)
    signal?.removeEventListener('abort', onOuterAbort)
  }
}

/* ------------------------------------------------------------------ */
/* Offer Intelligence                                                  */
/* ------------------------------------------------------------------ */

export type ChargeKind =
  | 'processing'
  | 'admin'
  | 'insurance'
  | 'tax'
  | 'discount'
  | 'addon'
  | 'other'

export type Mandatory = 'mandatory' | 'optional' | 'unknown'

export interface OfferCharge {
  kind: ChargeKind
  label: string
  amount: string
  mandatory: Mandatory
  included_in_emi: boolean | null
  source_excerpt: string | null
}

export interface ExtractedOffer {
  description: string | null
  provider: string | null
  cash_price: string | null
  financed_principal: string | null
  down_payment: string | null
  monthly_emi: string | null
  installments: number | null
  interest_rate_pct: string | null
  charges: OfferCharge[]
  extraction_warnings: string[]
}

export interface OfferCalculation {
  monthly_emi: string | null
  installments: number | null
  down_payment: string
  total_installments: string | null
  processing_fees: string
  additional_charges: string
  separately_payable_total: string
  total_payable: string | null
  additional_cost_vs_cash: string | null
  complete: boolean
  missing_fields: string[]
  warnings: string[]
}

export interface OfferComparison {
  comparable: boolean
  cheaper_offer: 'A' | 'B' | null
  total_difference: string | null
  potential_savings: string | null
  emi_difference: string | null
  warnings: string[]
}

export interface OfferFinding {
  kind: 'verified' | 'user_provided' | 'calculated' | 'uncertain' | 'conditional'
  title: string
  detail: string
}

export interface ConditionalSaving {
  offer: 'A' | 'B'
  charge_label: string
  amount: string
  revised_total: string | null
  /** Always >= 0: money saved versus the other offer. Never negative. */
  savings_vs_other_offer: string | null
  /** Always >= 0: extra cost versus the other offer after removal. */
  additional_cost_vs_other_offer: string | null
  note: string
}

export interface OfferResult {
  extracted: ExtractedOffer
  calculation: OfferCalculation
  source_evidence: Record<string, unknown> | null
}

export interface OfferAnalysisResponse {
  offer_a: OfferResult
  offer_b: OfferResult
  comparison: OfferComparison
  findings: OfferFinding[]
  conditional_savings: ConditionalSaving[]
  negotiation_questions: string[]
  negotiation_script: string
  based_on_user_corrections: boolean
}

export interface ApiErrorBody {
  error: { code: string; message: string; details: unknown }
}

export class ApiRequestError extends Error {
  readonly status: number
  readonly code: string
  readonly details: unknown

  constructor(status: number, code: string, message: string, details: unknown) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
  }
}

async function requestJson<T>(
  path: string,
  init: RequestInit,
  timeoutMs: number,
): Promise<T> {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: controller.signal,
    })
    if (!response.ok) {
      let code = 'request_failed'
      let message = `Request failed with status ${response.status}`
      let details: unknown = null
      try {
        const body = (await response.json()) as ApiErrorBody
        if (body?.error) {
          code = body.error.code
          message = body.error.message
          details = body.error.details ?? null
        }
      } catch {
        /* non-JSON error body: keep the generic message above */
      }
      throw new ApiRequestError(response.status, code, message, details)
    }
    return (await response.json()) as T
  } catch (err) {
    if (err instanceof ApiRequestError) throw err
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiRequestError(
        0,
        'timeout',
        'The request timed out. If document processing was running, retrying will resume the same job instead of starting over.',
        null,
      )
    }
    throw new ApiRequestError(
      0,
      'network_error',
      'Could not reach the backend. Check that the backend server is running, then try again.',
      null,
    )
  } finally {
    clearTimeout(timer)
  }
}

/**
 * Submit both quotations for analysis. This is the ONLY call that may
 * trigger billable Sarvam work, and it happens solely on the explicit
 * Compare Offers action. No automatic retries anywhere.
 */
export async function analyzeOffers(
  fileA: File,
  fileB: File,
  options: {
    referenceCashPrice?: string
    submissionId?: string
    jobA?: string
    jobB?: string
  } = {},
  timeoutMs = 240_000,
): Promise<OfferAnalysisResponse> {
  const form = new FormData()
  form.append('file_a', fileA)
  form.append('file_b', fileB)
  if (options.referenceCashPrice) form.append('reference_cash_price', options.referenceCashPrice)
  if (options.submissionId) form.append('submission_id', options.submissionId)
  if (options.jobA) form.append('job_a', options.jobA)
  if (options.jobB) form.append('job_b', options.jobB)
  return requestJson<OfferAnalysisResponse>('/api/offers/analyze', { method: 'POST', body: form }, timeoutMs)
}

/** Deterministic recalculation from user-corrected fields. Never calls Sarvam. */
export async function recalculateOffers(payload: {
  offer_a: ExtractedOffer
  offer_b: ExtractedOffer
  reference_cash_price?: string | null
  source_evidence_a?: Record<string, unknown> | null
  source_evidence_b?: Record<string, unknown> | null
}): Promise<OfferAnalysisResponse> {
  return requestJson<OfferAnalysisResponse>(
    '/api/offers/recalculate',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    },
    30_000,
  )
}
