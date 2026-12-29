import type { BillAnalysisResponse, OfferAnalysisResponse } from '../../api'
import type { Choices, Insight, Report, Review, Simulation, Statement, Upload } from '../subscriptions/types'

export type ReportedStatus = 'planned' | 'requested' | 'completed'
export type Service = keyof Reviews
type Base = {
  id: string
  analyzedAt: number | null
  updatedAt: number | null
  busy: 'upload' | 'edit' | 'plan' | ''
  error: string
}

type PairReview<T, Draft> = Base & {
  original: T | null
  result: T | null
  corrections: Draft | null
  retryFiles: [File, File] | null
  submissionId?: string
}

export interface Reviews {
  offers: PairReview<OfferAnalysisResponse, {
    a: OfferAnalysisResponse['offer_a']['extracted']
    b: OfferAnalysisResponse['offer_b']['extracted']
  }> & { referencePrice: string }
  bills: PairReview<BillAnalysisResponse, Pick<BillAnalysisResponse, 'agreement' | 'invoice'>>
  subscriptions: Base & {
    result?: Review
    draft?: Statement[]
    expired: boolean
    filenames: string[]
    retryFiles: Upload[]
    handles: Record<number, string>
    submissionId?: string
    custom?: Report
    choices: Choices
    dismissed: Insight[]
    target: string
    reports: ReadonlyMap<string, ReportedStatus>
    simulator?: { selected: string[]; value: Simulation | null; request?: string }
  }
}

function base(): Base {
  return { id: crypto.randomUUID(), analyzedAt: null, updatedAt: null, busy: '', error: '' }
}

export function initialReviews(): Reviews {
  const pair = { original: null, result: null, corrections: null, retryFiles: null }
  return {
    offers: { ...base(), ...pair, referencePrice: '' },
    bills: { ...base(), ...pair },
    subscriptions: { ...base(), expired: false, filenames: [], retryFiles: [], handles: {},
      choices: {}, dismissed: [], target: '', reports: new Map() },
  }
}

export type ReviewAction =
  | { type: 'clear'; service: Service | 'all'; fresh: Reviews }
  | { type: 'update'; service: Service; id: string; apply: (state: Reviews) => Reviews }

export function reviewReducer(state: Reviews, action: ReviewAction): Reviews {
  if (action.type === 'clear') {
    return action.service === 'all' ? action.fresh :
      { ...state, [action.service]: action.fresh[action.service] }
  }
  // Each clear rotates the local identity. Old async completions cannot repopulate a cleared slot.
  return state[action.service].id === action.id ? action.apply(state) : state
}
