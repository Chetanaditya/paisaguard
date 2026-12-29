import { createContext, useCallback, useContext, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import type { Reviews, Service } from '../reviews/reviewState'
import { buildFinancialOverview } from './financialOverview'
import { subscriptionReferences } from './merchantIdentity'
import { effectiveReport } from './subscriptions'
import type { Action, Intent } from './actions'

export type Route = Service | 'overview'
type Sections = {
  offers: 'offer-summary-heading' | 'offer-table-heading' | 'offer-corrections-heading'
  bills: 'bill-charges-heading' | 'bill-findings-heading' | 'bill-tax-heading' | 'bill-dispute-heading' | 'bill-corrections-heading'
  subscriptions: 'subscription-details' | 'subscription-recommendations' | 'subscription-renewals' |
    'plan-result' | 'plan-editor' | 'subscription-tracking' | 'transaction-corrections'
}
type Target = { [S in Service]: { service: S; section: Sections[S] | 'review-start' } }[Service]
type Selection = { action: Action; target?: never } | { target: Target; action?: never }
type Request = {
  selection: Selection
  service: Service
  reviewId: string
  revision: number
  planRevision: number
  origin: string
  scroll: number
}
type View = { route: Route; entry: string | null }
type Controls = {
  open: (selection: Selection, origin: string) => void
  backToOverview: () => void
  targets: Map<string, HTMLElement>
  origins: Map<string, HTMLElement>
}
const NavigationContext = createContext<Controls | null>(null)
const corrections = {
  offers: 'offer-corrections-heading', bills: 'bill-corrections-heading', subscriptions: 'transaction-corrections',
} as const
const sections: Record<Exclude<Intent, 'correctInformation'>, Target['section']> = {
  compareOffers: 'offer-summary-heading', clarifyCharges: 'bill-findings-heading', checkArithmetic: 'bill-tax-heading',
  reviewIncrease: 'subscription-details', compareOverlap: 'subscription-recommendations',
  checkDuplicate: 'subscription-recommendations', reviewRenewal: 'subscription-renewals',
  manageRequest: 'subscription-tracking', continuePlan: 'plan-result',
}
const recommendationCategory = {
  compareOverlap: 'overlap', checkDuplicate: 'possible_duplicate', reviewRenewal: 'upcoming_renewal',
} as const
export const reviewReferenceDate = () => new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Kolkata' })
export const serviceHref = (route: Route) => route === 'overview' ? '#/' : '#/' + route

function currentView(): View {
  const hash = window.location.hash
  const route = hash === '#/offers' ? 'offers' : hash === '#/bills' ? 'bills' :
    hash === '#/subscriptions' ? 'subscriptions' : 'overview'
  return { route, entry: typeof history.state?.pgRouteEntry === 'string' ? history.state.pgRouteEntry : null }
}

function bind(map: Map<string, HTMLElement> | undefined, key: string, element: HTMLElement | null) {
  if (element) map?.set(key, element)
  else map?.delete(key)
}

// The map keys can contain service-local identities. React refs keep them out of the DOM and URL.
export function useReviewTarget(key: string) {
  const targets = useContext(NavigationContext)?.targets
  return useCallback((element: HTMLElement | null) => bind(targets, key, element), [targets, key])
}

export function DashboardLink({ selection, origin, children, label }: {
  selection: Selection
  origin: string
  children: ReactNode
  label?: string
}) {
  const navigation = useContext(NavigationContext)
  const origins = navigation?.origins
  const attach = useCallback((element: HTMLAnchorElement | null) => bind(origins, origin, element), [origins, origin])
  const service = selection.action?.navigation.service ?? selection.target!.service
  return <a href={serviceHref(service)} ref={attach} aria-label={label} onClick={event => {
    if (!navigation || event.defaultPrevented || event.button !== 0 || event.metaKey ||
      event.ctrlKey || event.altKey || event.shiftKey) return
    event.preventDefault()
    navigation.open(selection, origin)
  }}>{children}</a>
}

export function OverviewLink({ className, children }: { className: string; children: ReactNode }) {
  const navigation = useContext(NavigationContext)
  return <a href={serviceHref('overview')} className={className} onClick={event => {
    if (!navigation || event.defaultPrevented || event.button !== 0 || event.metaKey ||
      event.ctrlKey || event.altKey || event.shiftKey) return
    event.preventDefault()
    navigation.backToOverview()
  }}>{children}</a>
}

function exactSubscriptionTarget(state: Reviews['subscriptions'], action: Action) {
  const analysis = state.result?.analysis
  if (!analysis) return null
  const { intent, subjects } = action.navigation
  const ids = [...subscriptionReferences(analysis)].filter(([, record]) => subjects.includes(record.ref)).map(([id]) => id)
  if (!ids.length || ids.length !== subjects.length) return null
  if (intent === 'reviewIncrease' && ids.length === 1) return 'subscription:' + ids[0]
  if (intent === 'manageRequest' && ids.length === 1 && state.reports.get(ids[0]) === 'requested')
    return 'tracking:' + ids[0]
  if (intent === 'compareOverlap' || intent === 'checkDuplicate' || intent === 'reviewRenewal') {
    const report = effectiveReport(state)
    if (!report) return null
    const found = [...report.recommendations, ...report.one_time_opportunities, ...report.alerts].filter(item =>
      item.category === recommendationCategory[intent] && item.subscription_ids.length === ids.length &&
      ids.every(id => item.subscription_ids.includes(id)) &&
      !state.dismissed.some(dismissed => dismissed.recommendation_id === item.recommendation_id))
    // The overview dedupes duplicate entries and collapses same-subject actions
    // to the first item, so landing on the first unique match is the exact target.
    const unique = [...new Map(found.map(item => [item.recommendation_id, item])).values()]
    if (unique.length) return 'recommendation:' + unique[0].recommendation_id
  }
  return null
}

const mainHeading = () => document.querySelector<HTMLElement>('#main-content h1')
const byId = (id: string) => document.getElementById(id)

function viewport() {
  const header = document.querySelector('[data-app-header]')?.getBoundingClientRect().bottom ?? 0
  const bottom = document.querySelector('[data-app-bottom-nav]')?.getBoundingClientRect()
  return { top: header, bottom: bottom && bottom.height ? bottom.top : window.innerHeight }
}

function focusDestination(element: HTMLElement, scroll: 'target' | number) {
  for (let ancestor = element.parentElement; ancestor; ancestor = ancestor.parentElement) {
    if (ancestor instanceof HTMLDetailsElement) ancestor.open = true
  }
  if (!element.matches('a, button, input, summary, [tabindex]')) element.tabIndex = -1
  const visible = viewport()
  if (typeof scroll === 'number') window.scrollTo({ top: scroll, behavior: 'instant' })
  const rect = element.getBoundingClientRect()
  if (scroll === 'target' || rect.top < visible.top || rect.bottom > visible.bottom)
    window.scrollTo({ top: window.scrollY + rect.top - visible.top - 12, behavior: 'instant' })
  element.focus({ preventScroll: true })
  if (scroll === 'target') {
    element.dataset.navigationFocus = ''
    element.addEventListener('blur', () => { delete element.dataset.navigationFocus }, { once: true })
    if (!window.matchMedia('(prefers-reduced-motion: reduce)').matches)
      element.animate([{ backgroundColor: '#dff4e6' }, { backgroundColor: 'transparent' }],
        { duration: 1200, easing: 'ease-out' })
  }
}

function keepKeyboardFocusVisible(event: FocusEvent) {
  const element = event.target
  if (!(element instanceof HTMLElement) || !element.matches(':focus-visible') ||
    !element.closest('main, footer') || element.closest('dialog') || element.id === 'main-content') return
  requestAnimationFrame(() => {
    if (document.activeElement !== element) return
    const bounds = element.getBoundingClientRect()
    const visible = viewport()
    if (bounds.top < visible.top)
      window.scrollBy({ top: bounds.top - visible.top - 8, behavior: 'instant' })
    else if (bounds.bottom > visible.bottom && bounds.height + 16 < visible.bottom - visible.top)
      window.scrollBy({ top: bounds.bottom - visible.bottom + 8, behavior: 'instant' })
  })
}

export function useDashboardNavigation(state: Reviews) {
  const [view, setView] = useState(currentView)
  const [notice, setNotice] = useState('')
  const [expanded, setExpanded] = useState(false)
  const previous = useRef(view)
  const applied = useRef<View | null>(null)
  const historyEntries = useRef(new Map<string, Request>())
  const returnTo = useRef<Request | null>(null)
  const targets = useRef(new Map<string, HTMLElement>()).current
  const origins = useRef(new Map<string, HTMLElement>()).current
  const versions = useRef(new WeakMap<object, number>())
  const sequence = useRef(0)
  const reviewedKey = useRef<string | null>(null)

  function version(value: object | null | undefined) {
    if (!value) return 0
    const existing = versions.current.get(value)
    if (existing !== undefined) return existing
    const next = ++sequence.current
    versions.current.set(value, next)
    return next
  }

  useLayoutEffect(() => {
    const sync = () => {
      const next = currentView()
      if (next.route === previous.current.route && next.entry === previous.current.entry) return
      previous.current = next
      setView(next)
    }
    const restoration = history.scrollRestoration
    history.scrollRestoration = 'manual'
    window.addEventListener('hashchange', sync)
    window.addEventListener('popstate', sync)
    document.addEventListener('focusin', keepKeyboardFocusVisible)
    return () => {
      history.scrollRestoration = restoration
      window.removeEventListener('hashchange', sync)
      window.removeEventListener('popstate', sync)
      document.removeEventListener('focusin', keepKeyboardFocusVisible)
    }
  }, [])

  function open(selection: Selection, origin: string) {
    const service = selection.action?.navigation.service ?? selection.target!.service
    const request = { selection, service, origin, reviewId: state[service].id,
      revision: version(state[service].result), planRevision: version(state.subscriptions.custom?.plan), scroll: window.scrollY }
    // Keep one history entry when several activations arrive before the service renders.
    const pendingEntry = previous.current !== view ? previous.current.entry : null
    const pending = pendingEntry ? historyEntries.current.get(pendingEntry) : undefined
    if (pending?.origin === origin && pending.service === service) return
    const entry = crypto.randomUUID()
    historyEntries.current.set(entry, request)
    if (historyEntries.current.size > 32) historyEntries.current.delete(historyEntries.current.keys().next().value!)
    if (pending && pendingEntry) {
      historyEntries.current.delete(pendingEntry)
      history.replaceState({ pgRouteEntry: entry }, '', serviceHref(service))
    } else {
      history.pushState({ pgRouteEntry: entry }, '', serviceHref(service))
    }
    const next = { route: service, entry }
    previous.current = next
    setView(next)
  }

  function backToOverview() {
    if (view.entry && historyEntries.current.has(view.entry)) {
      history.back()
      return
    }
    history.pushState(null, '', serviceHref('overview'))
    const next: View = { route: 'overview', entry: null }
    previous.current = next
    setView(next)
  }

  useLayoutEffect(() => {
    // A cleared/replaced review must not keep a stale-target notice (Stage 7E).
    const key = view.route === 'overview' ? 'overview' : view.route + ':' + state[view.route].id
    if (reviewedKey.current !== null && reviewedKey.current !== key) setNotice('')
    reviewedKey.current = key
    if (applied.current === view) return
    applied.current = view
    setNotice('')
    if (view.route === 'overview' && returnTo.current) {
      const request = returnTo.current
      returnTo.current = null
      const origin = state[request.service].id === request.reviewId ? origins.get(request.origin) : undefined
      const destination = origin ?? mainHeading()
      // A history traversal can scroll after dispatching popstate. Restore after that traversal settles.
      if (destination) requestAnimationFrame(() => {
        if (previous.current === view && destination.isConnected)
          focusDestination(destination, origin ? request.scroll : 0)
      })
      return
    }
    const request = view.entry ? historyEntries.current.get(view.entry) : undefined
    if (!request || view.route !== request.service) {
      // Plain-hash arrival breaks the targeted-navigation pairing (Stage 7E).
      returnTo.current = null
      window.scrollTo({ top: 0, behavior: 'instant' })
      return
    }
    returnTo.current = request
    const { service, selection } = request
    const overview = buildFinancialOverview(state, { referenceDate: reviewReferenceDate() })
    const review = overview.reviews.find(item => item.service === service)
    const same = state[service].id === request.reviewId && version(state[service].result) === request.revision
    const intent = selection.action?.navigation.intent
    const requestedSection = selection.target?.section ?? (intent === 'correctInformation' ? corrections[service] : sections[intent!])
    const section = requestedSection === 'bill-tax-heading' && !overview.bill?.warnings.taxError
      ? 'bill-summary-heading' : requestedSection
    const currentAction = !selection.action || overview.actions.some(action => action.id === selection.action?.id)
    const planCurrent = section !== 'plan-result' || (!!overview.subscription?.plan &&
      version(state.subscriptions.custom?.plan) === request.planRevision)
    const usable = same && currentAction && planCurrent && !review?.snapshot &&
      (review?.status === 'complete' || (review?.status === 'incomplete' && section === corrections[service]))
    const exact = usable && service === 'subscriptions' && selection.action
      ? exactSubscriptionTarget(state.subscriptions, selection.action) : null
    const needsExact = intent === 'reviewIncrease' || intent === 'manageRequest' ||
      intent === 'compareOverlap' || intent === 'checkDuplicate' || intent === 'reviewRenewal'
    let destination = section === 'review-start' && same ? mainHeading()
      : usable ? (exact ? targets.get(exact) : undefined) ?? byId(section) : null
    if (!destination || (needsExact && (!exact || !targets.has(exact)))) {
      setNotice('That finding is no longer available here. You can review the current information below.')
      if (!destination && same && review?.status === 'complete' && section === 'plan-result')
        destination = byId('plan-editor')
    }
    destination ??= mainHeading()
    if (destination) focusDestination(destination, 'target')
  })

  return { route: view.route, entry: view.entry, notice, expanded, setExpanded,
    controls: { open, backToOverview, targets, origins }, Provider: NavigationContext.Provider }
}
