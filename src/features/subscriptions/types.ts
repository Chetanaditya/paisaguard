export interface Payment {
  document_id: string
  date: string
  amount: string | null
  page: number | null
  reference: string | null
  transaction_id: string | null
}

export interface Transaction extends Payment {
  merchant: string
  narration: string
  direction: 'credit' | 'debit'
  excerpt: string
  method: string | null
  currency: 'INR'
  corrections: { field: string; original_value: string | null; corrected_by: string }[]
}

export interface Statement {
  start: string | null
  end: string | null
  transactions: Transaction[]
}

export interface DocumentResult extends Statement {
  document_id: string
  status: 'complete' | 'failed' | 'partial' | 'insufficient_evidence'
  error_code: string | null
  resume_job_id: string | null
  extracted_count: number
  verified_source_count: number
  discarded_model_count: number | null
  blocking_reasons: string[]
  warnings: string[]
  evidence: { text: string; page: number | null; block_id: string | null }[]
}

export interface Candidate {
  subscription_id: string
  merchant: { key: string; category: string }
  confidence: 'strong' | 'possible' | 'insufficient'
  observations: Transaction[]
  frequency: string | null
  renewal: { estimated_date: string } | null
  annual_projection: string | null
  normalized_monthly_estimate: string | null
}

export interface Analysis {
  reference_date: string
  candidates: Candidate[]
  excluded_ids: string[]
  normalized_monthly: string
  projected_annual: string
  likely_count: number
  uncertain_count: number
  observed_by_month: Record<string, string>
  total_observed: string
  findings: { observed_changes: { merchant: Candidate['merchant']; previous: string; current: string; observed_date: string }[] }
}

export interface Simulation {
  selected_ids: string[]
  existing_monthly: string
  existing_annual: string
  revised_monthly: string
  revised_annual: string
  potential_monthly_savings: string
  potential_annual_savings: string
}

export interface Plan extends Simulation {
  monthly_savings_target: string | null
  target_achieved: boolean | null
  target_progress_percent: string | null
  monthly_shortfall: string | null
  monthly_excess: string | null
  reduction_percent: string | null
  selection_reasons: Record<string, string>
  explanation: string
  search_limited: boolean
}

export interface Insight {
  estimated_renewal: string | null
  recommendation_id: string
  category: string
  subscription_ids: string[]
  title: string
  explanation: string
  recommended_action: string
  priority: string
  evidence: Payment[]
  potential_one_time_recovery: string | null
  potential_annual_savings: string | null
  combined_annual: string | null
  combined_monthly?: string | null
  alternatives: {keep_ids: string[]; discontinue_id: string; potential_monthly_savings: string; potential_annual_savings: string}[]
}

export interface Report {
  recommendations: Insight[]
  one_time_opportunities: Insight[]
  alerts: Insight[]
  plan: Plan | null
  warnings: string[]
}

export interface Review {
  analysis_id: string | null
  complete: boolean
  documents: DocumentResult[]
  analysis: Analysis | null
  recommendations: Report | null
  warnings: string[]
}

export type Choice = 'essential' | 'protected' | 'rarely_used' | 'undecided'
export type Choices = Record<string, Choice>
export type Upload = { file: File; hash: string }

export type BillingChannel = 'unknown' | 'direct' | 'google_play' | 'apple' | 'third_party'
export interface Assistance {
  subscription_id: string
  provider_id: string
  display_name: string
  current_observed_payment: string
  billing_frequency: 'monthly' | 'quarterly' | 'annual'
  normalized_monthly_expenditure: string
  annualized_expenditure: string
  potential_monthly_savings: string
  potential_annual_savings: string
  estimated_next_renewal?: string
  billing_channel: BillingChannel
  billing_channel_provenance: 'user_provided' | 'default'
  supported_routes: BillingChannel[]
  guidance: {
    instructions: string[]
    verification_status: 'verified' | 'support_only' | 'general'
    last_verified?: string
    official_help_url?: string
    management_url?: string
    support_may_be_required: boolean
    considerations: string[]
    alternatives: string[]
  }
  source_references: string[]
  cancellation_request: string
  warnings: string[]
  disclaimer: string
}
