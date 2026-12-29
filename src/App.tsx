import { useEffect, useLayoutEffect, useMemo, useRef, useState, type SetStateAction } from 'react'
import { useReview, useReviews } from './features/reviews/ReviewProvider'
import { ClearReview } from './features/reviews/ReviewControls'
import { ExplanationPanel } from './features/explanations/ExplanationPanel'
import { buildFinancialOverview } from './features/dashboard/financialOverview'
import { Dashboard, DashboardWelcome } from './features/dashboard/Dashboard'
import { OverviewLink, reviewReferenceDate, serviceHref as hrefFor, useDashboardNavigation, type Route as RouteId } from './features/dashboard/reviewNavigation'
import type { Reviews } from './features/reviews/reviewState'
import SubscriptionPage from './features/subscriptions/SubscriptionPage'
import './features/offers/offers.css'
import './features/bills/bills.css'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import {
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Calculator,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  FileText,
  Info,
  LayoutGrid,
  Menu,
  PiggyBank,
  ReceiptText,
  Repeat,
  ShieldCheck,
  Tag,
  Upload,
  User,
  WifiOff,
  X,
  type LucideIcon,
} from 'lucide-react'
import {
  ApiRequestError,
  analyzeBill,
  analyzeOffers,
  fetchHealth,
  recalculateBill,
  recalculateOffers,
  type BackendStatus,
  type BillAnalysisResponse,
  type BillCharge,
  type ExtractedAgreement,
  type ExtractedInvoice,
  type ExtractedOffer,
  type OfferAnalysisResponse,
  type OfferCharge,
} from './api'

/* ------------------------------------------------------------------ */
/* Routing — hash based so every screen is deep-linkable and the     */
/* browser back button works without a router dependency.            */
/* ------------------------------------------------------------------ */

interface Service {
  id: Exclude<RouteId, 'overview'>
  title: string
  tagline: string
  icon: LucideIcon
}

const SERVICES: Service[] = [
  {
    id: 'offers',
    title: 'Offer Intelligence',
    tagline: 'Compare before you buy.',
    icon: Tag,
  },
  {
    id: 'bills',
    title: 'Bill Intelligence',
    tagline: 'Verify before you pay.',
    icon: ReceiptText,
  },
  {
    id: 'subscriptions',
    title: 'Subscription Intelligence',
    tagline: 'Review recurring spending.',
    icon: Repeat,
  },
]

const NAV_ITEMS: { id: RouteId; label: string; shortLabel: string; icon: LucideIcon }[] = [
  { id: 'overview', label: 'Overview', shortLabel: 'Overview', icon: LayoutGrid },
  ...SERVICES.map((s) => ({
    id: s.id as RouteId,
    label: s.title,
    shortLabel: s.title.replace(' Intelligence', ''),
    icon: s.icon,
  })),
]

function titleFor(id: RouteId): string {
  if (id === 'overview') return 'Overview'
  return SERVICES.find((s) => s.id === id)?.title ?? 'Overview'
}

/* ------------------------------------------------------------------ */
/* Navigation pieces                                                  */
/* ------------------------------------------------------------------ */

function NavLink({
  id,
  active,
  collapsed = false,
  onNavigate,
}: {
  id: RouteId
  active: boolean
  collapsed?: boolean
  onNavigate?: () => void
}) {
  const item = NAV_ITEMS.find((n) => n.id === id)!
  const Icon = item.icon
  return (
    <a
      href={hrefFor(id)}
      onClick={onNavigate}
      aria-current={active ? 'page' : undefined}
      data-testid={`nav-${id}`}
      title={collapsed ? item.label : undefined}
      className={`flex min-h-11 items-center gap-3 rounded-md px-4 py-3 text-sm font-medium transition-colors duration-150 ${
        active
          ? 'bg-background font-semibold text-primary'
          : 'text-muted hover:bg-background hover:text-primary'
      } ${collapsed ? 'justify-center px-0' : ''}`}
    >
      <Icon size={20} aria-hidden="true" className="shrink-0" />
      {!collapsed && <span>{item.label}</span>}
    </a>
  )
}

function Logo({ collapsed = false }: { collapsed?: boolean }) {
  return (
    <a
      href="#/"
      aria-label="PaisaGuard home"
      className="flex min-h-11 items-center gap-2.5 rounded-md px-1"
    >
      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-primary text-white">
        <ShieldCheck size={20} aria-hidden="true" />
      </span>
      {!collapsed && (
        <span className="leading-tight">
          <span className="block text-base font-semibold text-primary">PaisaGuard</span>
          <span className="block text-xs text-muted">Think before you spend.</span>
        </span>
      )}
    </a>
  )
}

/* ------------------------------------------------------------------ */
/* Shell: sidebar (desktop), top bar, mobile drawer + bottom tabs   */
/* ------------------------------------------------------------------ */

function Sidebar({ route }: { route: RouteId }) {
  const [collapsed, setCollapsed] = useState(false)

  return (
    <aside
      aria-label="Primary"
      className={`sticky top-0 hidden h-screen shrink-0 flex-col border-r border-border bg-surface transition-[width] duration-200 lg:flex ${
        collapsed ? 'w-[72px]' : 'w-[260px]'
      }`}
    >
      <div className={`border-b border-border-subtle px-4 py-3 ${collapsed ? 'px-3' : ''}`}>
        <Logo collapsed={collapsed} />
      </div>
      <nav aria-label="Primary" className="flex flex-col gap-1 p-3">
        {NAV_ITEMS.map((item) => (
          <NavLink key={item.id} id={item.id} active={route === item.id} collapsed={collapsed} />
        ))}
      </nav>
      <div className="mt-auto p-3">
        {!collapsed && (
          <p className="mb-3 rounded-md bg-background p-3 text-xs leading-relaxed text-muted">
            Review the supporting evidence before acting on a recommendation.
          </p>
        )}
        <button
          type="button"
          onClick={() => setCollapsed((c) => !c)}
          aria-expanded={!collapsed}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="flex min-h-11 w-full cursor-pointer items-center justify-center gap-2 rounded-md text-sm font-medium text-muted transition-colors duration-150 hover:bg-background hover:text-primary"
        >
          {collapsed ? (
            <ChevronRight size={18} aria-hidden="true" />
          ) : (
            <>
              <ChevronLeft size={18} aria-hidden="true" />
              Collapse
            </>
          )}
        </button>
      </div>
    </aside>
  )
}

function TopBar({
  route,
  onMenu,
  backendStatus,
}: {
  route: RouteId
  onMenu: () => void
  backendStatus: BackendStatus
}) {
  return (
    <header data-app-header className="sticky top-0 z-30 border-b border-border bg-surface">
      <div className="mx-auto flex h-16 max-w-5xl items-center gap-3 px-4 max-[360px]:gap-1.5 max-[360px]:px-2 sm:px-6 lg:px-8">
        <button
          type="button"
          onClick={onMenu}
          aria-label="Open navigation menu"
          className="flex min-h-11 min-w-11 cursor-pointer items-center justify-center rounded-md text-primary transition-colors duration-150 hover:bg-background lg:hidden"
        >
          <Menu size={22} aria-hidden="true" />
        </button>
        <span className="lg:hidden">
          <Logo />
        </span>
        <div className="hidden leading-tight lg:block">
          <p className="text-sm font-semibold text-primary">{titleFor(route)}</p>
          <p className="text-xs text-muted">PaisaGuard</p>
        </div>
        {backendStatus === 'unavailable' && (
          <span
            role="status"
            title="New analysis is temporarily unavailable. You can still view existing reviews in this tab."
            className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-background px-3 py-1.5 text-xs font-medium text-muted"
          >
            <WifiOff size={14} aria-hidden="true" />
            Service unavailable
          </span>
        )}
      </div>
    </header>
  )
}

function MobileDrawer({
  open,
  route,
  onClose,
}: {
  open: boolean
  route: RouteId
  onClose: () => void
}) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])

  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label="Navigation menu">
          <motion.button
            type="button"
            aria-label="Close navigation menu"
            onClick={onClose}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.15 }}
            className="absolute inset-0 cursor-pointer bg-primary/40"
          />
          <motion.div
            initial={{ x: '-100%' }}
            animate={{ x: 0 }}
            exit={{ x: '-100%' }}
            transition={{ duration: 0.25, ease: [0.25, 1, 0.5, 1] }}
            className="absolute inset-y-0 left-0 flex w-[280px] max-w-[85vw] flex-col bg-surface shadow-lg"
          >
            <div className="flex items-center justify-between border-b border-border-subtle px-4 py-3">
              <Logo />
              <button
                type="button"
                onClick={onClose}
                autoFocus
                aria-label="Close navigation menu"
                className="flex min-h-11 min-w-11 cursor-pointer items-center justify-center rounded-md text-primary transition-colors duration-150 hover:bg-background"
              >
                <X size={22} aria-hidden="true" />
              </button>
            </div>
            <nav aria-label="Mobile" className="flex flex-col gap-1 p-3">
              {NAV_ITEMS.map((item) => (
                <NavLink key={item.id} id={item.id} active={route === item.id} onNavigate={onClose} />
              ))}
            </nav>
            <p className="mt-auto p-4 text-xs leading-relaxed text-muted">
              Choose a service to start a review.
            </p>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  )
}

function BottomNav({ route }: { route: RouteId }) {
  const navRef = useRef<HTMLElement>(null)
  useLayoutEffect(() => {
    const nav = navRef.current
    if (!nav) return
    const root = document.documentElement
    const measure = () => root.style.setProperty('--app-nav-height', nav.getBoundingClientRect().height + 'px')
    const observer = new ResizeObserver(measure)
    measure()
    observer.observe(nav, { box: 'border-box' })
    return () => {
      observer.disconnect()
      root.style.removeProperty('--app-nav-height')
    }
  }, [])
  return (
    <nav
      aria-label="Primary mobile"
      data-app-bottom-nav
      ref={navRef}
      className="fixed inset-x-0 bottom-0 z-30 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] lg:hidden"
    >
      <div className="grid grid-cols-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon
          const active = route === item.id
          return (
            <a
              key={item.id}
              href={hrefFor(item.id)}
              aria-current={active ? 'page' : undefined}
              data-testid={`tab-${item.id}`}
              className={`flex min-h-14 flex-col items-center justify-center gap-1 px-1 py-2 text-xs transition-colors duration-150 ${
                active ? 'font-semibold text-primary' : 'font-medium text-muted hover:text-primary'
              }`}
            >
              <Icon size={20} aria-hidden="true" />
              {item.shortLabel}
            </a>
          )
        })}
      </div>
    </nav>
  )
}

/* ------------------------------------------------------------------ */
/* Pages                                                              */
/* ------------------------------------------------------------------ */

function OverviewPage({ expanded, setExpanded }: { expanded: boolean; setExpanded: (value: boolean) => void }) {
  const { state } = useReviews()
  const [referenceDate, setDate] = useState(reviewReferenceDate)
  useEffect(() => {
    const timer = window.setInterval(() => setDate(reviewReferenceDate()), 60000)
    return () => window.clearInterval(timer)
  }, [])
  const overview = useMemo(() => buildFinancialOverview(state, { referenceDate }), [state, referenceDate])
  return overview.reviews.some(review => review.status !== 'empty')
    ? <Dashboard overview={overview} services={SERVICES} hrefFor={hrefFor} expanded={expanded} setExpanded={setExpanded}/>
    : <DashboardWelcome services={SERVICES} hrefFor={hrefFor} />
}

/* ------------------------------------------------------------------ */
/* Offer Intelligence                                                  */
/* ------------------------------------------------------------------ */

const MAX_FILE_BYTES = 10 * 1024 * 1024
const ALLOWED_EXTENSIONS = ['.pdf', '.png', '.jpg', '.jpeg', '.webp']

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function validateUploadFile(file: File, service: 'offers' | 'bills'): string | null {
  const lower = file.name.toLowerCase()
  if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
    return 'Unsupported file type. Upload a PDF or an image (PNG, JPG, WEBP).'
  }
  if (file.size === 0) return 'This file is empty.'
  if (file.size > MAX_FILE_BYTES) {
    return service === 'bills'
      ? 'This file exceeds 10 MB. Choose a smaller file.'
      : `File is ${formatBytes(file.size)} — the maximum is ${formatBytes(MAX_FILE_BYTES)}.`
  }
  return null
}

const inrFormatter = new Intl.NumberFormat('en-IN', {
  style: 'currency',
  currency: 'INR',
  maximumFractionDigits: 2,
})

function formatINR(value: string | null): string {
  if (value === null) return '—'
  const amount = Number(value)
  return Number.isFinite(amount) ? inrFormatter.format(amount) : '—'
}


type OfferSlotState = { file: File | null; error: string | null }

function OfferSlot({
  label,
  slot,
  disabled,
  onPick,
  onRemove,
}: {
  label: string
  slot: OfferSlotState
  disabled: boolean
  onPick: (file: File) => void
  onRemove: () => void
}) {
  const [drag, setDrag] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const inputId = `offer-file-${label.toLowerCase().replace(/\s+/g, '-')}`
  const letter = label.slice(-1)
  return (
    <div
      data-testid={`offer-slot-${label}`}
      onDragOver={(e) => {
        e.preventDefault()
        if (!disabled) setDrag(true)
      }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDrag(false)
        const file = e.dataTransfer.files?.[0]
        if (file && !disabled) onPick(file)
      }}
      className={`offer-slot${drag ? ' is-dragging' : ''}${slot.file ? ' has-file' : ''}${
        slot.error ? ' has-error' : ''
      }${disabled ? ' is-disabled' : ''}`}
    >
      <div className="offer-slot-head">
        <span className="offer-letter" aria-hidden="true">{letter}</span>
        <h3>{label}</h3>
        {slot.file && (
          <span className="offer-ready">
            <Check size={13} aria-hidden="true" />
            Ready
          </span>
        )}
      </div>
      {slot.file ? (
        <div className="offer-file" aria-live="polite">
          <span className="offer-file-icon" aria-hidden="true">
            <FileText size={22} />
          </span>
          <span className="offer-file-copy">
            <strong title={slot.file.name}>{slot.file.name}</strong>
            <span>{formatBytes(slot.file.size)} · Ready when you compare</span>
          </span>
          <button
            type="button"
            onClick={onRemove}
            disabled={disabled}
            aria-label={`Remove ${label} file`}
            className="offer-remove"
          >
            <X size={19} aria-hidden="true" />
          </button>
        </div>
      ) : (
        <div className="offer-drop">
          <span className="offer-drop-icon" aria-hidden="true">
            <Upload size={20} />
          </span>
          <div>
            <button
              type="button"
              onClick={() => inputRef.current?.click()}
              disabled={disabled}
              aria-label={`Choose file for ${label}`}
              className="offer-choose"
            >
              Choose a file
            </button>
            <p>or drag and drop your quotation here</p>
          </div>
          <input
            ref={inputRef}
            id={inputId}
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp"
            className="sr-only"
            aria-label={`${label} file`}
            tabIndex={-1}
            disabled={disabled}
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) onPick(file)
              e.target.value = ''
            }}
          />
        </div>
      )}
      <p className="offer-slot-hint">
        {slot.file
          ? 'Drop another file here to replace it.'
          : `PDF, PNG, JPG or WEBP · up to ${formatBytes(MAX_FILE_BYTES)}`}
      </p>
      {slot.error && (
        <p role="alert" className="offer-slot-error">
          {slot.error}
        </p>
      )}
    </div>
  )
}

function OfferProgress({
  hasFiles,
  processing,
  complete,
}: {
  hasFiles: boolean
  processing: boolean
  complete: boolean
}) {
  const steps = [
    { label: 'Add offers', complete: complete || hasFiles, current: !complete && !processing && !hasFiles },
    { label: 'Analyze', complete, current: processing || (!complete && hasFiles) },
    { label: 'Compare', complete, current: false },
  ]
  return (
    <ol className="offer-progress" aria-label="Offer review progress">
      {steps.map((step, index) => (
        <li
          key={step.label}
          className={`${step.complete ? 'is-complete' : ''}${step.current ? ' is-current' : ''}`}
          aria-current={step.current ? 'step' : undefined}
        >
          <span className="offer-progress-marker" aria-hidden="true">
            {step.complete ? <Check size={13} /> : index + 1}
          </span>
          <span>{step.label}</span>
          <span className="sr-only">
            {step.complete ? ' (completed)' : step.current ? ' (current step)' : ' (upcoming)'}
          </span>
        </li>
      ))}
    </ol>
  )
}

function usePairUploads(service: 'offers' | 'bills') {
  const { current, update } = useReview(service)
  const [slots, setSlots] = useState<[OfferSlotState, OfferSlotState]>(() => [
    { file: current.retryFiles?.[0] ?? null, error: null },
    { file: current.retryFiles?.[1] ?? null, error: null },
  ])
  const [submissionId, setSubmissionId] = useState(() => current.submissionId ?? crypto.randomUUID())
  const pending = useRef(false)
  const processing = current.busy === 'upload'
  // A remounted page may have initialized its inputs from the active request.
  useEffect(() => {
    if (current.result) setSlots([{ file: null, error: null }, { file: null, error: null }])
  }, [current.result])
  // Release the synchronous guard once the shared busy flag clears.
  useEffect(() => { if (!current.busy) pending.current = false }, [current.busy])

  function change(which: 'a' | 'b', file: File | null) {
    const error = file && validateUploadFile(file, service)
    const next = { file: error ? null : file, error }
    setSlots(([a, b]) => which === 'a' ? [next, b] : [a, next])
    setSubmissionId(crypto.randomUUID())
    update({ error: '', retryFiles: null, submissionId: undefined })
  }
  function start() {
    const [a, b] = slots
    if (pending.current || !a.file || !b.file || current.busy || current.result) return false
    pending.current = true
    update({ busy: 'upload', error: '', retryFiles: [a.file, b.file], submissionId })
    return true
  }
  function fail(err: unknown) {
    const timeout = err instanceof ApiRequestError && ['sarvam_poll_timeout', 'timeout'].includes(err.code)
    update({ busy: '', error: timeout
      ? 'Processing may still be underway. Retry with the same files to resume this submission.'
      : 'Analysis failed. Check your files and connection before trying again.' })
  }
  return { slotA: slots[0], slotB: slots[1], pickFile: change, removeFile: (side: 'a' | 'b') => change(side, null),
    processing, submissionId, start, fail }
}

type FindingT = OfferAnalysisResponse['findings'][number]

const FINDING_KIND: Record<
  FindingT['kind'],
  { label: string; icon: LucideIcon; className: string }
> = {
  verified: { label: 'Verified from document', icon: BadgeCheck, className: 'border-success/40 text-success' },
  user_provided: { label: 'Provided by you', icon: User, className: 'border-border text-muted' },
  calculated: { label: 'Calculated', icon: Calculator, className: 'border-primary/30 text-primary' },
  uncertain: { label: 'Uncertain', icon: Info, className: 'border-warning/40 text-warning' },
  conditional: { label: 'Conditional', icon: PiggyBank, className: 'border-border text-muted' },
}

const inputClass =
  'min-h-11 w-full rounded-md border border-border bg-surface px-3 text-base text-foreground'
const labelClass = 'mb-1.5 block text-sm font-medium text-foreground'

function evidenceTexts(evidence: Record<string, unknown> | null): string[] {
  // Standard Document AI results nest text as documents -> pages -> blocks.
  // Only text actually present is shown; nothing is fabricated when source
  // metadata is unavailable (OI-004).
  if (!evidence || !Array.isArray(evidence.documents)) return []
  const texts: string[] = []
  const asRecord = (value: unknown): Record<string, unknown> | null =>
    value && typeof value === 'object' ? (value as Record<string, unknown>) : null
  const pushText = (record: Record<string, unknown> | null) => {
    if (!record) return
    for (const key of ['text', 'content', 'markdown']) {
      const value = record[key]
      if (typeof value === 'string' && value.trim()) {
        texts.push(value)
        return
      }
    }
  }
  for (const doc of evidence.documents) {
    const docRecord = asRecord(doc)
    if (!docRecord) continue
    pushText(docRecord)
    if (!Array.isArray(docRecord.pages)) continue
    for (const page of docRecord.pages) {
      const pageRecord = asRecord(page)
      if (!pageRecord) continue
      pushText(pageRecord)
      if (!Array.isArray(pageRecord.blocks)) continue
      for (const block of pageRecord.blocks) {
        if (typeof block === 'string' && block.trim()) texts.push(block)
        else pushText(asRecord(block))
      }
    }
  }
  return texts
}

function OfferPage({ service }: { service: Service }) {
  const { current, update } = useReview('offers')
  const { result, corrections, original, error: errorMessage, referencePrice } = current
  const { slotA, slotB, pickFile, removeFile, processing, submissionId, start, fail } = usePairUploads('offers')
  const [copied, setCopied] = useState(false)
  const recalculating = current.busy === 'edit'
  const hasFiles = Boolean(slotA.file && slotB.file)
  const canCompare = Boolean(hasFiles && !current.busy)
  const referenceField = (
    <div className="offer-reference">
      <label htmlFor="reference-cash-price" className={labelClass}>
        Reference cash price (optional)
      </label>
      <input
        id="reference-cash-price"
        type="text"
        inputMode="decimal"
        autoComplete="off"
        placeholder="e.g. 33000"
        value={referencePrice}
        disabled={!!current.busy}
        onChange={(e) => update({ referencePrice: e.target.value })}
        className={`${inputClass} tabular-nums`}
      />
      <p className="offer-field-hint">
        Used only to show the extra cost of financing versus paying in cash.
      </p>
    </div>
  )
  function setCorrections(next: SetStateAction<Reviews['offers']['corrections']>) {
    update(prev => ({ corrections: typeof next === 'function' ? next(prev.corrections) : next }))
  }

  async function handleCompare() {
    if (!slotA.file || !slotB.file || !start()) return
    try {
      const response = await analyzeOffers(slotA.file, slotB.file, {referenceCashPrice: referencePrice.trim() || undefined, submissionId})
      update({ original: response, result: response, analyzedAt: Date.now(), busy: '', retryFiles: null,
        corrections: { a: response.offer_a.extracted, b: response.offer_b.extracted } })
    } catch (err) { fail(err) }
  }

  function patchOffer(side: 'a' | 'b', patch: Partial<ExtractedOffer>) {
    setCorrections((prev) =>
      prev ? { ...prev, [side]: { ...prev[side], ...patch } } : prev,
    )
  }

  function patchCharge(side: 'a' | 'b', index: number, patch: Partial<OfferCharge>) {
    setCorrections((prev) => {
      if (!prev) return prev
      const charges = prev[side].charges.map((c, i) => (i === index ? { ...c, ...patch } : c))
      return { ...prev, [side]: { ...prev[side], charges } }
    })
  }

  function removeCharge(side: 'a' | 'b', index: number) {
    setCorrections((prev) => {
      if (!prev) return prev
      const charges = prev[side].charges.filter((_, i) => i !== index)
      return { ...prev, [side]: { ...prev[side], charges } }
    })
  }

  function addCharge(side: 'a' | 'b') {
    setCorrections((prev) => {
      if (!prev) return prev
      const charge: OfferCharge = {
        kind: 'other',
        label: 'New charge',
        amount: '0',
        mandatory: 'unknown',
        included_in_emi: null,
        source_excerpt: null,
      }
      return { ...prev, [side]: { ...prev[side], charges: [...prev[side].charges, charge] } }
    })
  }

  async function handleRecalculate() {
    if (!corrections || recalculating) return
    update({ busy: 'edit', error: '' })
    try {
      const response = await recalculateOffers({
        explanation_id: result?.explanation_id,
        offer_a: corrections.a,
        offer_b: corrections.b,
        reference_cash_price: referencePrice.trim() || null,
        // Preserve genuine document evidence across recalculation (OI-003);
        // corrected fields themselves are labelled user-provided, not verified.
        source_evidence_a: original?.offer_a.source_evidence ?? null,
        source_evidence_b: original?.offer_b.source_evidence ?? null,
      })
      update({ result: response, busy: '', corrections: { a: response.offer_a.extracted, b: response.offer_b.extracted } })
      setCopied(false)
    } catch {
      update({ busy: '', error: 'Could not recalculate. Check your entries and try again. Your previous results are still shown.' })
    }
  }

  async function copyScript() {
    if (!result) return
    try {
      await navigator.clipboard.writeText(result.negotiation_script)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }

  const calcA = result?.offer_a.calculation
  const calcB = result?.offer_b.calculation
  const comparisonRows: [string, string, string][] = result && calcA && calcB
    ? [
        ['Monthly EMI', formatINR(calcA.monthly_emi), formatINR(calcB.monthly_emi)],
        [
          'Tenure',
          calcA.installments ? `${calcA.installments} months` : '—',
          calcB.installments ? `${calcB.installments} months` : '—',
        ],
        ['Down payment', formatINR(calcA.down_payment), formatINR(calcB.down_payment)],
        ['Processing fees', formatINR(calcA.processing_fees), formatINR(calcB.processing_fees)],
        [
          'Additional charges (payable separately)',
          formatINR(calcA.additional_charges),
          formatINR(calcB.additional_charges),
        ],
        ['Total payable', formatINR(calcA.total_payable), formatINR(calcB.total_payable)],
      ]
    : []
  const cheaper = result?.comparison.comparable && result.comparison.cheaper_offer &&
      calcA?.total_payable != null && calcB?.total_payable != null &&
      result.comparison.potential_savings != null &&
      Number(result.comparison.potential_savings) > 0
    ? result.comparison.cheaper_offer
    : null

  return (
    <div className="offer-page tabular-nums">
      <header className="offer-intro">
        <div className="offer-intro-copy">
          <nav className="offer-crumbs" aria-label="Breadcrumb">
            <OverviewLink className="offer-back">
              <ArrowLeft size={16} aria-hidden="true" />
              Back to overview
            </OverviewLink>
            <span className="offer-crumbs-sep" aria-hidden="true">/</span>
            <span className="offer-crumbs-current">{service.title}</span>
          </nav>
          <h1 className="offer-headline">Know the real cost before you commit.</h1>
          <p className="offer-lead">
            Compare financing offers, uncover additional charges and make an informed decision.
          </p>
        </div>
        <div className="offer-intro-aside">
          <p className="offer-assurance">
            <ShieldCheck size={20} aria-hidden="true" />
            <span>
              <strong>{result ? 'Review kept in this tab.' : 'Nothing is analyzed yet.'}</strong>{' '}
              {result
                ? 'Recalculate whenever you change a figure.'
                : 'Analysis starts only when you choose Compare my offers.'}
            </span>
          </p>
          {(result || processing || current.error) && (
            <ClearReview service="offers" label="Clear offer review" />
          )}
        </div>
      </header>

      <OfferProgress hasFiles={hasFiles} processing={processing} complete={Boolean(result)} />

      {!result && (
        <>
          <ul className="offer-value-strip" aria-label="What Offer Intelligence shows">
            <li>
              <span className="offer-value-icon" aria-hidden="true"><Calculator size={18} /></span>
              <div>
                <strong>Total payable</strong>
                <p>EMI, down payment and fees in one figure.</p>
              </div>
            </li>
            <li>
              <span className="offer-value-icon" aria-hidden="true"><ReceiptText size={18} /></span>
              <div>
                <strong>Additional charges</strong>
                <p>Fees that raise the real cost of an offer.</p>
              </div>
            </li>
            <li>
              <span className="offer-value-icon" aria-hidden="true"><PiggyBank size={18} /></span>
              <div>
                <strong>Potential savings</strong>
                <p>Compared only when both totals are supported.</p>
              </div>
            </li>
          </ul>

          <section
            aria-labelledby="offer-upload-heading"
            aria-busy={processing}
            className="offer-panel offer-upload"
          >
            <div className="offer-panel-head">
              <h2 id="offer-upload-heading">Upload two quotations</h2>
              <p>
                Add one document for each offer. Nothing is analyzed until you choose Compare my
                offers.
              </p>
            </div>
            <div className="offer-slot-grid">
              <OfferSlot
                label="Offer A"
                slot={slotA}
                disabled={processing}
                onPick={(f) => pickFile('a', f)}
                onRemove={() => removeFile('a')}
              />
              <OfferSlot
                label="Offer B"
                slot={slotB}
                disabled={processing}
                onPick={(f) => pickFile('b', f)}
                onRemove={() => removeFile('b')}
              />
            </div>
            <div className="offer-compare-row">
              <button
                type="button"
                onClick={handleCompare}
                disabled={!canCompare}
                data-testid="compare-offers-button"
                className="offer-btn offer-btn--primary offer-compare-btn"
              >
                {processing ? 'Analyzing…' : 'Compare my offers'}
                {!processing && <ArrowRight size={18} aria-hidden="true" />}
              </button>
              <p className="offer-compare-copy">
                {hasFiles
                  ? 'Both quotations are ready. Compare my offers extracts the documents and calculates the totals.'
                  : 'Add one quotation to Offer A and one to Offer B to enable comparison.'}
              </p>
            </div>
            {processing && (
              <p role="status" aria-live="polite" className="offer-analyzing">
                Comparing offers — extracting document text and calculating totals. This can take a
                minute.
              </p>
            )}
          </section>

          {referenceField}
          {errorMessage && (
            <p role="alert" data-testid="offer-error" className="offer-alert">
              {errorMessage}
            </p>
          )}
        </>
      )}

      {result && calcA && calcB && (
        <>
          {errorMessage && (
            <p role="alert" data-testid="offer-error" className="offer-alert">
              {errorMessage}
            </p>
          )}

          <section aria-labelledby="offer-summary-heading" className="offer-panel offer-summary">
            <div className="offer-summary-head">
              <div>
                <h2 id="offer-summary-heading">Comparison summary</h2>
                <p>Total payable includes financing and additional charges for each offer.</p>
              </div>
              <span className={`offer-badge${cheaper ? ' offer-badge--success' : result.comparison.comparable ? '' : ' offer-badge--warning'}`}>
                {result.comparison.comparable ? 'Comparable' : 'Needs clarification'}
              </span>
            </div>
            <div className="offer-totals">
              {([
                { side: 'A' as const, calc: calcA, provider: result.offer_a.extracted.provider },
                { side: 'B' as const, calc: calcB, provider: result.offer_b.extracted.provider },
              ]).map(({ side, calc, provider }) => {
                const isLower = cheaper === side
                return (
                  <div key={side} className={`offer-total${isLower ? ' is-lower' : ''}`}>
                    <div className="offer-total-head">
                      <span>Offer {side}{provider ? ` · ${provider}` : ''}</span>
                      {isLower && (
                        <span className="offer-lower">
                          <Check size={13} aria-hidden="true" />
                          Lower total
                        </span>
                      )}
                    </div>
                    <strong className="offer-total-amount">{formatINR(calc.total_payable)}</strong>
                    <span className="offer-total-caption">Total payable</span>
                    <dl className="offer-total-meta">
                      <div>
                        <dt>Monthly EMI</dt>
                        <dd>{formatINR(calc.monthly_emi)}</dd>
                      </div>
                      <div>
                        <dt>Additional charges</dt>
                        <dd>{formatINR(calc.additional_charges)}</dd>
                      </div>
                    </dl>
                  </div>
                )
              })}
            </div>
            {cheaper ? (
              <div className="offer-savings">
                <span className="offer-savings-icon" aria-hidden="true"><PiggyBank size={20} /></span>
                <div className="offer-savings-copy">
                  <p className="offer-savings-label">Potential savings with Offer {cheaper}</p>
                  <strong className="offer-savings-amount">{formatINR(result.comparison.potential_savings)}</strong>
                  <p>
                    Offer {cheaper} costs {formatINR(result.comparison.potential_savings)} less overall —{' '}
                    {formatINR(cheaper === 'A' ? calcA.total_payable : calcB.total_payable)} total payable
                    versus {formatINR(cheaper === 'A' ? calcB.total_payable : calcA.total_payable)} for Offer{' '}
                    {cheaper === 'A' ? 'B' : 'A'}.
                  </p>
                </div>
              </div>
            ) : result.comparison.comparable ? (
              <p className="offer-verdict">
                <Info size={17} aria-hidden="true" />
                <span>Both offers have comparable totals. Review the breakdown before deciding.</span>
              </p>
            ) : (
              <p className="offer-verdict offer-verdict--warning">
                <Info size={17} aria-hidden="true" />
                <span>A reliable winner cannot be declared yet. Resolve the warnings below before deciding.</span>
              </p>
            )}
            {result.comparison.warnings.length > 0 && (
              <ul className="offer-notes">
                {result.comparison.warnings.map((warning) => (
                  <li key={warning}>
                    <Info size={16} aria-hidden="true" />
                    <span>{warning}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="offer-table-heading" className="offer-panel">
            <div className="offer-panel-head">
              <h2 id="offer-table-heading">Side-by-side comparison</h2>
              <p>What each offer costs across the financing terms.</p>
            </div>
            <div
              className="offer-table-scroll"
              role="region"
              aria-label="Side-by-side comparison table"
              tabIndex={0}
            >
              <table className="offer-compare-table">
                <thead>
                  <tr>
                    <th scope="col">Figure</th>
                    <th scope="col">
                      <span className="offer-table-label">Offer A</span>
                      {result.offer_a.extracted.provider && (
                        <span className="offer-table-provider">{result.offer_a.extracted.provider}</span>
                      )}
                    </th>
                    <th scope="col">
                      <span className="offer-table-label">Offer B</span>
                      {result.offer_b.extracted.provider && (
                        <span className="offer-table-provider">{result.offer_b.extracted.provider}</span>
                      )}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {comparisonRows.map(([label, a, b], index) => {
                    const isTotal = index === comparisonRows.length - 1
                    return (
                      <tr key={label} className={isTotal ? 'offer-table-total' : undefined}>
                        <th scope="row">{label}</th>
                        <td>{a}</td>
                        <td>{b}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            {(!calcA.complete || !calcB.complete) && (
              <p className="offer-footnote">
                A dash means the figure could not be calculated authoritatively yet. Correct the
                extracted values below and recalculate.
              </p>
            )}
          </section>

          <ExplanationPanel key={`${result.explanation_id}:${recalculating}`}
            service="offers" revision={result.explanation_id} suspended={recalculating} />

          <section aria-labelledby="offer-findings-heading" className="offer-panel">
            <div className="offer-panel-head">
              <h2 id="offer-findings-heading">Findings</h2>
              <p>What the figures support — and what still needs checking.</p>
            </div>
            {result.based_on_user_corrections && (
              <p role="note" className="offer-inline-note">
                <Info size={16} aria-hidden="true" />
                <span>
                  You corrected some figures. Amounts below were recalculated from your corrections;
                  any AI explanation from the original extraction may be outdated.
                </span>
              </p>
            )}
            <ul className="offer-findings">
              {result.findings.map((finding) => {
                const meta = FINDING_KIND[finding.kind]
                const Icon = meta.icon
                return (
                  <li key={`${finding.kind}-${finding.title}`} className="offer-finding">
                    <span className={`offer-finding-kind offer-finding-kind--${finding.kind}`}>
                      <Icon size={13} aria-hidden="true" />
                      {meta.label}
                    </span>
                    <div>
                      <h3>{finding.title}</h3>
                      <p>{finding.detail}</p>
                    </div>
                  </li>
                )
              })}
            </ul>
            {result.conditional_savings.length > 0 && (
              <div className="offer-conditional">
                <h3>Conditional savings</h3>
                <p>Only applies if the charge is confirmed optional and removed.</p>
                <ul>
                  {result.conditional_savings.map((saving) => (
                    <li key={`${saving.offer}-${saving.charge_label}`}>
                      <span className="offer-conditional-lead">
                        Offer {saving.offer}: if “{saving.charge_label}” ({formatINR(saving.amount)}) is
                        confirmed optional and removed, the revised total is{' '}
                        {formatINR(saving.revised_total)}
                        {saving.savings_vs_other_offer && Number(saving.savings_vs_other_offer) > 0
                          ? ` — a saving of ${formatINR(saving.savings_vs_other_offer)} versus the other offer`
                          : saving.additional_cost_vs_other_offer &&
                              Number(saving.additional_cost_vs_other_offer) > 0
                            ? ` — still ${formatINR(saving.additional_cost_vs_other_offer)} more than the other offer`
                            : ''}
                        .
                      </span>{' '}
                      {saving.note}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </section>

          <section aria-labelledby="offer-negotiation-heading" className="offer-panel">
            <div className="offer-panel-head">
              <h2 id="offer-negotiation-heading">Negotiation opportunities</h2>
              <p>Questions to ask and a script you can adapt.</p>
            </div>
            <div className="offer-negotiation">
              <div>
                <h3>Questions to ask</h3>
                <ul className="offer-questions">
                  {result.negotiation_questions.map((question) => (
                    <li key={question}>
                      <Check size={16} aria-hidden="true" />
                      <span>{question}</span>
                    </li>
                  ))}
                </ul>
              </div>
              <div className="offer-script">
                <div className="offer-script-head">
                  <h3>Negotiation script</h3>
                  <button
                    type="button"
                    onClick={copyScript}
                    className="offer-btn offer-btn--secondary offer-copy"
                  >
                    <Copy size={16} aria-hidden="true" />
                    {copied ? 'Copied' : 'Copy script'}
                  </button>
                </div>
                <p>{result.negotiation_script}</p>
              </div>
            </div>
          </section>

          {corrections && (
            <section aria-labelledby="offer-corrections-heading" className="offer-panel">
              <div className="offer-correction-head">
                <div>
                  <h2 id="offer-corrections-heading">Check and correct the extracted figures</h2>
                  <p>
                    Extraction can misread a document. Correct anything that looks wrong, then
                    recalculate — totals are recomputed on the backend from your values, without
                    re-reading the documents.
                  </p>
                </div>
                {referenceField}
              </div>
              <div className="offer-correction-grid">
                {(['a', 'b'] as const).map((side) => (
                  <CorrectionFields
                    key={side}
                    sideLabel={side === 'a' ? 'Offer A' : 'Offer B'}
                    offer={corrections[side]}
                    disabled={recalculating}
                    onPatch={(patch) => patchOffer(side, patch)}
                    onPatchCharge={(index, patch) => patchCharge(side, index, patch)}
                    onRemoveCharge={(index) => removeCharge(side, index)}
                    onAddCharge={() => addCharge(side)}
                  />
                ))}
              </div>
              <div className="offer-recalc-row">
                <button
                  type="button"
                  onClick={handleRecalculate}
                  disabled={recalculating}
                  data-testid="recalculate-button"
                  className="offer-btn offer-btn--primary"
                >
                  {recalculating ? 'Recalculating…' : 'Recalculate totals'}
                </button>
              </div>
            </section>
          )}

          <section aria-labelledby="offer-evidence-heading" className="offer-panel">
            <div className="offer-panel-head">
              <h2 id="offer-evidence-heading">Supporting document evidence</h2>
              <p>Original excerpts are shown only where the documents provided them.</p>
            </div>
            <div className="offer-evidence">
              {(['a', 'b'] as const).map((side) => {
                const offerResult = side === 'a' ? (original ?? result).offer_a : (original ?? result).offer_b
                const texts = evidenceTexts(offerResult.source_evidence)
                return (
                  <details key={side}>
                    <summary>
                      Offer {side.toUpperCase()} — extracted text and charge sources
                    </summary>
                    <div className="offer-evidence-content">
                      {offerResult.extracted.charges
                        .filter((c) => c.source_excerpt)
                        .map((charge) => (
                          <p key={charge.label} className="offer-evidence-quote">
                            <strong>{charge.label}:</strong> “{charge.source_excerpt}”
                          </p>
                        ))}
                      {texts.slice(0, 3).map((text, index) => (
                        <p key={index} className="offer-evidence-text">
                          {text.slice(0, 600)}
                        </p>
                      ))}
                      {texts.length === 0 && offerResult.extracted.charges.every((c) => !c.source_excerpt) && (
                        <p className="offer-evidence-empty">
                          No supporting excerpts were returned for this offer. Correct the figures
                          above if anything looks off.
                        </p>
                      )}
                    </div>
                  </details>
                )
              })}
            </div>
          </section>
        </>
      )}
    </div>
  )
}

function CorrectionFields({
  sideLabel,
  offer,
  disabled,
  onPatch,
  onPatchCharge,
  onRemoveCharge,
  onAddCharge,
}: {
  sideLabel: string
  offer: ExtractedOffer
  disabled: boolean
  onPatch: (patch: Partial<ExtractedOffer>) => void
  onPatchCharge: (index: number, patch: Partial<OfferCharge>) => void
  onRemoveCharge: (index: number) => void
  onAddCharge: () => void
}) {
  const idPrefix = sideLabel.toLowerCase().replace(/\s+/g, '-')
  return (
    <fieldset disabled={disabled} className="offer-fields flex flex-col gap-4">
      <legend className="text-base font-semibold text-foreground">{sideLabel}</legend>
      <div className="offer-field-grid grid grid-cols-2 gap-3">
        <div>
          <label htmlFor={`${idPrefix}-emi`} className={labelClass}>
            Monthly EMI (₹)
          </label>
          <input
            id={`${idPrefix}-emi`}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            value={offer.monthly_emi ?? ''}
            onChange={(e) => onPatch({ monthly_emi: e.target.value.trim() === '' ? null : e.target.value })}
            className={`${inputClass} tabular-nums`}
          />
        </div>
        <div>
          <label htmlFor={`${idPrefix}-installments`} className={labelClass}>
            Installments
          </label>
          <input
            id={`${idPrefix}-installments`}
            type="number"
            min={1}
            inputMode="numeric"
            autoComplete="off"
            value={offer.installments ?? ''}
            onChange={(e) => {
              const value = parseInt(e.target.value, 10)
              onPatch({ installments: Number.isFinite(value) ? value : null })
            }}
            className={`${inputClass} tabular-nums`}
          />
        </div>
        <div>
          <label htmlFor={`${idPrefix}-down`} className={labelClass}>
            Down payment (₹)
          </label>
          <input
            id={`${idPrefix}-down`}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            value={offer.down_payment ?? ''}
            onChange={(e) => onPatch({ down_payment: e.target.value.trim() === '' ? null : e.target.value })}
            className={`${inputClass} tabular-nums`}
          />
        </div>
        <div>
          <label htmlFor={`${idPrefix}-cash`} className={labelClass}>
            Cash price (₹)
          </label>
          <input
            id={`${idPrefix}-cash`}
            type="text"
            inputMode="decimal"
            autoComplete="off"
            value={offer.cash_price ?? ''}
            onChange={(e) => onPatch({ cash_price: e.target.value.trim() === '' ? null : e.target.value })}
            className={`${inputClass} tabular-nums`}
          />
        </div>
      </div>

      <div className="offer-charges flex flex-col gap-3">
        <p className="text-sm font-medium text-foreground">Charges</p>
        {offer.charges.map((charge, index) => (
          <div
            key={`${charge.label}-${index}`}
            className="offer-charge flex flex-col gap-2 rounded-md border border-border-subtle p-3"
          >
            <div className="flex items-center gap-2">
              <label className="sr-only" htmlFor={`${idPrefix}-charge-${index}-label`}>
                {sideLabel} charge {index + 1} name
              </label>
              <input
                id={`${idPrefix}-charge-${index}-label`}
                type="text"
                value={charge.label}
                onChange={(e) => onPatchCharge(index, { label: e.target.value })}
                className={`${inputClass} flex-1`}
              />
              <button
                type="button"
                onClick={() => onRemoveCharge(index)}
                aria-label={`Remove charge ${charge.label}`}
                className="flex min-h-11 min-w-11 cursor-pointer items-center justify-center rounded-md text-muted transition-colors duration-150 hover:bg-background hover:text-error"
              >
                <X size={18} aria-hidden="true" />
              </button>
            </div>
            <div className="offer-charge-fields grid grid-cols-1 gap-2 sm:grid-cols-3">
              <div>
                <label htmlFor={`${idPrefix}-charge-${index}-amount`} className={labelClass}>
                  Amount (₹)
                </label>
                <input
                  id={`${idPrefix}-charge-${index}-amount`}
                  type="text"
                  inputMode="decimal"
                  autoComplete="off"
                  value={charge.amount}
                  onChange={(e) => onPatchCharge(index, { amount: e.target.value })}
                  className={`${inputClass} tabular-nums`}
                />
              </div>
              <div>
                <label htmlFor={`${idPrefix}-charge-${index}-mandatory`} className={labelClass}>
                  Mandatory?
                </label>
                <select
                  id={`${idPrefix}-charge-${index}-mandatory`}
                  value={charge.mandatory}
                  onChange={(e) =>
                    onPatchCharge(index, { mandatory: e.target.value as OfferCharge['mandatory'] })
                  }
                  className={inputClass}
                >
                  <option value="mandatory">Mandatory</option>
                  <option value="optional">Optional</option>
                  <option value="unknown">Not sure</option>
                </select>
              </div>
              <div>
                <label htmlFor={`${idPrefix}-charge-${index}-included`} className={labelClass}>
                  In the EMI?
                </label>
                <select
                  id={`${idPrefix}-charge-${index}-included`}
                  value={String(charge.included_in_emi)}
                  onChange={(e) =>
                    onPatchCharge(index, {
                      included_in_emi:
                        e.target.value === 'null' ? null : e.target.value === 'true',
                    })
                  }
                  className={inputClass}
                >
                  <option value="false">Payable separately</option>
                  <option value="true">Included in EMI</option>
                  <option value="null">Not sure</option>
                </select>
              </div>
            </div>
          </div>
        ))}
        <button
          type="button"
          onClick={onAddCharge}
          className="offer-add-charge inline-flex min-h-11 w-fit cursor-pointer items-center rounded-md px-2 text-sm font-semibold text-primary transition-colors duration-150 hover:bg-background"
        >
          + Add a charge
        </button>
      </div>
    </fieldset>
  )
}

/* ------------------------------------------------------------------ */
/* Bill Intelligence                                                   */
/* ------------------------------------------------------------------ */

function BillUploadSlot({
  id, label, description, icon: Icon, slot, disabled, onPick, onRemove,
}: {
  id: string
  label: string
  description: string
  icon: LucideIcon
  slot: OfferSlotState
  disabled: boolean
  onPick: (file: File) => void
  onRemove: () => void
}) {
  const [dragging, setDragging] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const chooseRef = useRef<HTMLButtonElement>(null)
  const inputId = `bill-file-${id}`
  const errorId = `${inputId}-error`
  const hintId = `${inputId}-hint`
  const describedBy = slot.error ? `${hintId} ${errorId}` : hintId

  return (
    <div
      className="bill-upload-slot"
      data-state={slot.error ? 'error' : slot.file ? 'selected' : 'empty'}
      data-dragging={dragging && !disabled}
      onDragOver={(event) => {
        event.preventDefault()
        if (!disabled && event.dataTransfer.types.includes('Files')) setDragging(true)
      }}
      onDragLeave={(event) => {
        if (!(event.relatedTarget instanceof Node && event.currentTarget.contains(event.relatedTarget))) setDragging(false)
      }}
      onDrop={(event) => {
        event.preventDefault()
        setDragging(false)
        const file = event.dataTransfer.files[0]
        if (file && !disabled) onPick(file)
      }}
    >
      <div className="bill-slot-heading">
        <span className="bill-slot-icon"><Icon size={20} aria-hidden="true" /></span>
        <div>
          <h3><label htmlFor={inputId}>{label}</label></h3>
          <span className="bill-caption">Required</span>
        </div>
      </div>
      <p className="bill-caption">{description}</p>
      <input
        ref={inputRef}
        id={inputId}
        name={id}
        type="file"
        accept={ALLOWED_EXTENSIONS.join(',')}
        className="sr-only"
        tabIndex={-1}
        disabled={disabled}
        aria-invalid={Boolean(slot.error)}
        aria-describedby={describedBy}
        onChange={(event) => {
          const file = event.currentTarget.files?.[0]
          if (file) onPick(file)
          event.currentTarget.value = ''
        }}
      />
      <div aria-live="polite">
        {slot.file && (
          <div className="bill-selected-file">
            <Check size={17} aria-hidden="true" />
            <div>
              <strong>{slot.file.name}</strong>
              <p className="bill-caption">{formatBytes(slot.file.size)} · Selected</p>
            </div>
          </div>
        )}
      </div>
      <div className="bill-slot-controls">
        <button
          ref={chooseRef}
          type="button"
          className="bill-button bill-button--secondary"
          aria-label={`${slot.file ? 'Replace file' : 'Choose file'} for ${label.toLowerCase()}`}
          aria-describedby={describedBy}
          disabled={disabled}
          onClick={() => inputRef.current?.click()}
        >
          {slot.file ? 'Replace file' : <><Upload size={16} aria-hidden="true" />Choose file</>}
        </button>
        {slot.file && (
          <button
            type="button"
            className="bill-button bill-button--remove"
            aria-label={`Remove ${label.toLowerCase()} file`}
            disabled={disabled}
            onClick={() => {
              onRemove()
              chooseRef.current?.focus()
            }}
          >
            <X size={16} aria-hidden="true" /> Remove
          </button>
        )}
      </div>
      <p id={hintId} className="bill-caption">PDF, PNG, JPG or WEBP, up to 10&nbsp;MB. You can also drop a file here.</p>
      {slot.error && <p role="alert" id={errorId} className="bill-error">{slot.error}</p>}
    </div>
  )
}

const CHARGE_STATUS_LABEL: Record<string, string> = {
  matched: 'Matched',
  amount_differs: 'Amount differs',
  amount_unknown: 'Price unknown',
  identity_uncertain: 'Possible renamed service',
  amount_conflict: 'Conflicting prices',
  unexpected: 'Not found in agreement',
  duplicate: 'Possible duplicate',
  missing_from_invoice: 'Agreed, not billed',
}


function billDifference(row: BillAnalysisResponse['charge_comparison'][number]) {
  if (row.status === 'amount_conflict') return 'Conflicting prices'
  if (!row.difference?.trim()) return '—'
  const amount = Number(row.difference)
  if (!Number.isFinite(amount)) return '—'
  const direction = amount > 0 ? ' more' : amount < 0 ? ' less' : ''
  return inrFormatter.format(Math.abs(amount)) + direction
}

// Only repair a currency prefix attached to a monetary amount in the INR display.
// Keep the original text available separately, including any OCR artefacts.
function billText(text: string) {
  return text.replace(/(?<![\w■])(?:■|₹)\s*(\d[\d,]*\.\d{2})(?![\w%])/g,
    (original, digits: string) => {
      const amount = Number(digits.replaceAll(',', ''))
      return Number.isFinite(amount) ? inrFormatter.format(amount) : original
    })
}

function billExplanation(text: string) {
  // Backend monetary prose uses ungrouped decimal strings with two paise digits.
  return billText(text).replace(/(?<![\w.,₹-])-?\d+\.\d{2}(?![\w%]|\.\d)/g,
    value => formatINR(value))
}

function billWarning(text: string) {
  if (text.startsWith('Billing period in extraction') && text.includes('recovered'))
    return 'We corrected the billing period using the dates printed on your document.'
  if (text.startsWith('Tax rate in extraction') && text.includes('recovered'))
    return 'We used the GST rate printed on your document.'
  if (text.startsWith('Provider in extraction') && text.includes('recovered'))
    return 'We used the provider named in the document heading.'
  if (text.startsWith('Account reference in extraction') && text.includes('recovered'))
    return 'We used the account reference printed on your document.'
  return billText(text)
    .replace(' in extraction was not found in the document text and was cleared.', ' was left blank because we could not confirm it in the document.')
    .replace(' in extraction was not verified against document text; preserved from extraction.', ' could not be verified. Please check the value shown.')
    .replace('No charge lines recovered from invoice text; model line items preserved.', 'We could not verify the individual invoice charges. Please check them below.')
    .replace(/^Unsupported line item (.+) was removed during reconciliation\.$/, 'We left out $1 because we could not confirm it in the document.')
}

function gstCheck(result: BillAnalysisResponse) {
  const { billed_tax: billed, correct_tax_on_billed_subtotal: correct } = result.summary
  if (billed && correct) {
    if (Number(billed) === Number(correct))
      return 'The GST calculation on your billed subtotal is correct.'
    const error = result.findings.find(f => f.category === 'tax_error')
    const direction = Number(billed) > Number(correct) ? 'more' : 'less'
    const delta = error?.amount ? ` That is ${formatINR(error.amount)} ${direction} than expected.` : ''
    return `The invoice shows ${formatINR(billed)} in GST. The calculated GST is ${formatINR(correct)}.${delta}`
  }
  return 'GST could not be verified with the available information.'
}

function billFinding(result: BillAnalysisResponse, finding: BillAnalysisResponse['findings'][number]) {
  const title = billText(finding.title)
  const amount = finding.amount ? formatINR(finding.amount) : null
  const corrected = result.based_on_user_corrections
  switch (finding.category) {
    case 'unexpected_charge':
      return {
        title: title.replace(/^Charge not in the agreement: /, 'Additional charge: '),
        amount,
        detail: corrected
          ? 'This charge is missing from the agreement details you supplied. Ask your provider to confirm whether it applies.'
          : 'We could not find this charge in the agreement. Ask your provider to confirm whether it applies.',
      }
    case 'tax_on_disputed_charges':
      return {
        title: 'Net GST difference', amount,
        detail: 'This GST depends on which charges apply. It is included in the net difference.',
      }
    case 'tax_error':
      return { title, amount, detail: gstCheck(result) }
    case 'charge_difference': {
      const row = result.charge_comparison.find(item =>
        item.status === 'amount_differs' && item.difference === finding.amount &&
        finding.title === 'Charge differs from agreement: ' + item.label)
      if (row?.agreed_amount && row.invoiced_amount && row.difference) {
        const basis = corrected ? 'Based on your corrections, you expected' : 'The agreement lists'
        return {
          title: billText(row.label), amount: billDifference(row),
          detail: `${basis} ${formatINR(row.agreed_amount)}. The invoice shows ${formatINR(row.invoiced_amount)}.`,
        }
      }
      break
    }
  }
  return { title, amount, detail: billExplanation(finding.detail) }
}

function BillEvidence({ label, source }: { label: string; source: BillAnalysisResponse['agreement_evidence'] }) {
  const texts = evidenceTexts(source)
  const original = texts.join('\n')
  const display = billText(original)
  return (
    <details className="mt-4 border-t border-border-subtle pt-4">
      <summary className="min-h-11 cursor-pointer text-sm font-semibold text-primary">{label}</summary>
      {original ? (
        <>
          <p className="whitespace-pre-wrap rounded-md bg-background p-3 text-sm leading-relaxed">{display}</p>
          {original !== display && (
            <details className="mt-3 text-sm text-muted">
              <summary>Original extracted text before currency formatting</summary>
              <p className="mt-2 whitespace-pre-wrap">{original}</p>
            </details>
          )}
        </>
      ) : <p className="text-sm text-muted">Original document text is unavailable.</p>}
    </details>
  )
}

function BillPage({ service }: { service: Service }) {
  const { current, update } = useReview('bills')
  const { result, corrections, original, error: errorMessage } = current
  const { slotA, slotB, pickFile, removeFile, processing, submissionId, start, fail } = usePairUploads('bills')
  const [copied, setCopied] = useState(false)
  const recalculating = current.busy === 'edit'
  const hasFiles = Boolean(slotA.file && slotB.file)
  function setCorrections(next: SetStateAction<Reviews['bills']['corrections']>) {
    update(prev => ({ corrections: typeof next === 'function' ? next(prev.corrections) : next }))
  }

  async function handleAnalyze() {
    if (!slotA.file || !slotB.file || !start()) return
    try {
      const response = await analyzeBill(slotA.file, slotB.file, { submissionId })
      update({ original: response, result: response, analyzedAt: Date.now(), busy: '', retryFiles: null,
        corrections: { agreement: response.agreement, invoice: response.invoice } })
    } catch (err) { fail(err) }
  }

  function patchAgreement(patch: Partial<ExtractedAgreement>) {
    setCorrections((prev) =>
      prev ? { ...prev, agreement: { ...prev.agreement, ...patch } } : prev,
    )
  }

  function patchInvoice(patch: Partial<ExtractedInvoice>) {
    setCorrections((prev) =>
      prev ? { ...prev, invoice: { ...prev.invoice, ...patch } } : prev,
    )
  }

  type ChargeListName = 'agreed_charges' | 'discounts' | 'line_items'
  type ChargeTarget = ExtractedAgreement | ExtractedInvoice

  function getCharges(target: ChargeTarget, list: ChargeListName): BillCharge[] {
    if (list === 'line_items') return (target as ExtractedInvoice).line_items
    return (target as ExtractedAgreement)[list]
  }

  function withCharges<T extends ChargeTarget>(target: T, list: ChargeListName, charges: BillCharge[]): T {
    if (list === 'line_items') return { ...target, line_items: charges } as T
    if (list === 'agreed_charges') return { ...target, agreed_charges: charges } as T
    return { ...target, discounts: charges } as T
  }

  function patchCharge(side: 'agreement' | 'invoice', list: ChargeListName, index: number, patch: Partial<BillCharge>) {
    setCorrections((prev) => {
      if (!prev) return prev
      const target = prev[side]
      const charges = getCharges(target, list).map((c: BillCharge, i: number) =>
        i === index ? { ...c, ...patch } : c,
      )
      return { ...prev, [side]: withCharges(target, list, charges) }
    })
  }

  function removeCharge(side: 'agreement' | 'invoice', list: ChargeListName, index: number) {
    setCorrections((prev) => {
      if (!prev) return prev
      const target = prev[side]
      const charges = getCharges(target, list).filter((_: BillCharge, i: number) => i !== index)
      return { ...prev, [side]: withCharges(target, list, charges) }
    })
  }

  function addCharge(side: 'agreement' | 'invoice', list: ChargeListName) {
    setCorrections((prev) => {
      if (!prev) return prev
      const target = prev[side]
      const charge: BillCharge = {
        kind: list === 'discounts' ? 'discount' : 'other',
        label: 'New charge',
        amount: '0',
        quantity: null,
        source_excerpt: null,
      }
      return { ...prev, [side]: withCharges(target, list, [...getCharges(target, list), charge]) }
    })
  }

  async function handleRecalculate() {
    if (!corrections || recalculating) return
    update({ busy: 'edit', error: '' })
    try {
      const response = await recalculateBill({
        explanation_id: result?.explanation_id,
        agreement: corrections.agreement,
        invoice: corrections.invoice,
        source_evidence_a: original?.agreement_evidence ?? null,
        source_evidence_b: original?.invoice_evidence ?? null,
      })
      update({ result: response, busy: '', corrections: { agreement: response.agreement, invoice: response.invoice } })
      setCopied(false)
    } catch {
      update({ busy: '', error: 'Could not recalculate. Check your entries and try again. Your previous results are still shown.' })
    }
  }

  async function copyDispute() {
    if (!result) return
    try {
      await navigator.clipboard.writeText(result.dispute_message)
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    } catch {
      setCopied(false)
    }
  }

  const summary = result?.summary

  return (
    <div className="bill-page tabular-nums">
      <header className="bill-intro">
        <div>
          <nav className="bill-breadcrumb" aria-label="Breadcrumb">
            <OverviewLink className="bill-back">
              <ArrowLeft size={16} aria-hidden="true" />
              Back to overview
            </OverviewLink>
            <span aria-hidden="true">/</span>
            <span>{service.title}</span>
          </nav>
          <h1>Make sure your bill matches what you agreed.</h1>
        </div>
        <div className="bill-intro-aside">
          <p className="bill-assurance">
            <ShieldCheck size={20} aria-hidden="true" />
            <span>{result ? 'Review kept in this tab.' : 'Your files are sent for analysis when you choose Check my bill.'}</span>
          </p>
          {(result || processing || current.error) && <ClearReview service="bills" label="Clear bill review" />}
        </div>
      </header>

      {!result && (
        <section aria-labelledby="bill-upload-heading" className="bill-panel bill-upload">
          <h2 id="bill-upload-heading">Add your documents</h2>
          <div className="bill-upload-grid" aria-busy={processing}>
            <BillUploadSlot
              id="agreement"
              label="Service agreement"
              description="The agreement or plan document that lists the rates and terms you accepted."
              icon={FileText}
              slot={slotA}
              disabled={processing}
              onPick={(f) => pickFile('a', f)}
              onRemove={() => removeFile('a')}
            />
            <BillUploadSlot
              id="invoice"
              label="Current invoice"
              description="The bill from your provider showing the charges you want to check."
              icon={ReceiptText}
              slot={slotB}
              disabled={processing}
              onPick={(f) => pickFile('b', f)}
              onRemove={() => removeFile('b')}
            />
          </div>
          <div className="bill-submit">
            <button
              type="button"
              onClick={handleAnalyze}
              disabled={!hasFiles || Boolean(current.busy)}
              aria-describedby="bill-check-status"
              data-testid="analyze-bill-button"
              className="bill-button bill-button--primary"
            >
              {processing ? 'Checking your bill…' : 'Check my bill'}
            </button>
            <p id="bill-check-status" role="status" className="bill-caption">
              {processing ? 'Reading your documents and comparing charges. This can take a minute.'
                : !slotA.file && !slotB.file ? 'Add both documents to check your bill.'
                : !slotA.file ? 'Add your service agreement to continue.'
                : !slotB.file ? 'Add your current invoice to continue.'
                : 'Both documents are ready.'}
            </p>
          </div>
          {errorMessage && <p role="alert" data-testid="bill-error" className="bill-error">{errorMessage}</p>}
        </section>
      )}
      <div className="sr-only" role="status">{result ? 'Bill check complete. Results are available below.' : ''}</div>

      {result && summary && (
        <>
          <section aria-labelledby="bill-summary-heading" className="bill-panel bill-summary">
            <h2 id="bill-summary-heading">
              Billed versus expected
            </h2>
            {result.based_on_user_corrections && (
              <p
                role="note"
                className="mt-3 flex items-start gap-2 rounded-md border border-warning/40 bg-background px-3 py-2.5 text-sm font-medium text-warning"
              >
                <Info size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
                These results include your corrections. Original document evidence is preserved below.
              </p>
            )}
            <dl className="bill-amounts">
              <div>
                <dt>Actual billed amount</dt>
                <dd>{summary.actual_billed_amount == null ? 'Unavailable' : formatINR(summary.actual_billed_amount)}</dd>
              </div>
              <div>
                <dt>Expected payable {result.based_on_user_corrections ? '(based on your corrections)' : '(from agreement)'}</dt>
                <dd>{summary.expected_payable_amount == null ? 'Unavailable' : formatINR(summary.expected_payable_amount)}</dd>
              </div>
            </dl>
            <div className="bill-outcomes">
              {summary.comparable && summary.potentially_disputed_amount != null ? (
                <div className="bill-outcome bill-outcome--review">
                  <h3><Info size={17} aria-hidden="true" />Potentially disputed amount</h3>
                  <p className="bill-outcome-amount">
                    {formatINR(summary.potentially_disputed_amount)}
                  </p>
                  {Number(summary.potentially_disputed_amount) > 0 && (
                    <p className="bill-caption">
                      Ask your provider to review this difference. Any adjustment depends on their review.
                    </p>
                  )}
                </div>
              ) : (
                <div className="bill-outcome bill-outcome--review">
                  <h3><Info size={17} aria-hidden="true" />Comparison unavailable</h3>
                  <p className="bill-caption">We could not reliably compare these documents. Check the provider and figures below.</p>
                </div>
              )}
              <div className="bill-outcome">
                <h3><Calculator size={17} aria-hidden="true" />Confirmed arithmetic overcharge</h3>
                <p className="bill-outcome-amount">{formatINR(summary.confirmed_arithmetic_overcharge)}</p>
                {Number(summary.confirmed_arithmetic_overcharge) > 0 && summary.comparable && (
                  <p className="bill-caption">The net difference already includes invoice errors.</p>
                )}
              </div>
            </div>
            {summary.warnings.length > 0 && (
              <ul className="mt-3 flex flex-col gap-1.5">
                {summary.warnings.map((warning) => (
                  <li key={warning} className="flex items-start gap-2 text-sm font-medium text-warning">
                    <Info size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
                    {billWarning(warning)}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <ExplanationPanel key={`${result.explanation_id}:${recalculating}`}
            service="bills" revision={result.explanation_id} suspended={recalculating} />

          <section aria-labelledby="bill-findings-heading" className="bill-panel">
            <h2 id="bill-findings-heading" className="text-lg font-semibold text-foreground">
              Findings
            </h2>
            {result.findings.length === 0 ? (
              <p className="bill-caption mt-3">No individual findings were reported for this comparison.</p>
            ) : (
              <ul className="bill-findings">
                {result.findings.map((finding, index) => {
                  const display = billFinding(result, finding)
                  const meta = FINDING_KIND[finding.kind]
                  const Icon = meta.icon
                  return (
                    <li key={`${finding.category}-${index}`} className="bill-finding">
                      <span className={`inline-flex w-fit items-center gap-1.5 rounded-full border bg-surface px-2.5 py-1 text-xs font-medium ${meta.className}`}>
                        <Icon size={13} aria-hidden="true" />
                        {meta.label}
                      </span>
                      <h3 className="bill-finding-title">
                        <span>{display.title}</span>
                        {display.amount && (
                          <span className="bill-finding-amount">{display.amount}</span>
                        )}
                      </h3>
                      <p className="max-w-prose text-sm leading-relaxed text-muted">
                        {display.detail}
                      </p>
                      {finding.evidence.length > 0 && (
                        <blockquote className="bill-finding-evidence">
                          <strong>Evidence</strong>
                          <p>{finding.evidence.map((excerpt) => `“${billText(excerpt)}”`).join(' ')}</p>
                        </blockquote>
                      )}
                    </li>
                  )
                })}
              </ul>
            )}
          </section>

          <section aria-labelledby="bill-charges-heading" className="bill-panel">
            <h2 id="bill-charges-heading" className="text-lg font-semibold text-foreground">
              Charge comparison
            </h2>
            {result.charge_comparison.length === 0 ? (
              <p className="mt-3 text-sm leading-relaxed text-muted">
                No charges are available for a reliable comparison.
              </p>
            ) : (
              <>
                <p id="bill-charge-scroll-hint" className="bill-caption bill-table-hint">Scroll across to see all charge details.</p>
                <div className="bill-table-scroll" tabIndex={0} role="region" aria-labelledby="bill-charges-heading" aria-describedby="bill-charge-scroll-hint">
                  <table className="bill-table">
                    <thead>
                      <tr>
                        <th scope="col">Charge</th>
                        <th scope="col">{result.based_on_user_corrections ? 'Expected' : 'Agreed'}</th>
                        <th scope="col">Invoiced</th>
                        <th scope="col">Difference</th>
                        <th scope="col">Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.charge_comparison.map((row, index) => (
                        <tr key={`${billText(row.label)}-${index}`}>
                          <th scope="row">
                            {row.label}
                          </th>
                          <td>{formatINR(row.agreed_amount)}</td>
                          <td>{formatINR(row.invoiced_amount)}</td>
                          <td>{billDifference(row)}</td>
                          <td>
                            {CHARGE_STATUS_LABEL[row.status] ?? row.status}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>

          <section aria-labelledby="bill-tax-heading" className="bill-panel">
            <h2 id="bill-tax-heading" className="text-lg font-semibold text-foreground">
              Tax validation
            </h2>
            <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <dt className="font-medium text-muted">Tax rate used</dt>
                <dd className="mt-1 tabular-nums text-foreground">
                  {summary.tax_rate_pct ? `${summary.tax_rate_pct}%` : '—'}
                </dd>
              </div>
              <div>
                <dt className="font-medium text-muted">GST actually billed</dt>
                <dd className="mt-1 tabular-nums text-foreground">{formatINR(summary.billed_tax)}</dd>
              </div>
              <div>
                <dt className="font-medium text-muted">Correct GST on billed subtotal</dt>
                <dd className="mt-1 tabular-nums text-foreground">
                  {formatINR(summary.correct_tax_on_billed_subtotal)}
                </dd>
              </div>
              <div>
                <dt className="font-medium text-muted">Expected GST</dt>
                <dd className="mt-1 tabular-nums text-foreground">{formatINR(summary.expected_tax)}</dd>
              </div>
              <div>
                <dt className="font-medium text-muted">Net GST difference (conditional)</dt>
                <dd className="mt-1 tabular-nums text-foreground">
                  {formatINR(summary.conditional_disputed_gst)}
                </dd>
              </div>
            </dl>
            <p className="mt-3 max-w-prose text-sm leading-relaxed text-muted">
              {gstCheck(result)}
              {result.findings.some(f => f.category === 'tax_on_disputed_charges') && (
                <span className="mt-2 block">
                  The conditional GST reflects the net difference in taxable charges, including any
                  lower charges. It is already included in the amount under review and excludes GST calculation errors.
                </span>
              )}
            </p>
          </section>

          {(result.dispute_message || result.negotiation_questions.length > 0) && (
            <section aria-labelledby="bill-dispute-heading" className="bill-panel">
              <h2 id="bill-dispute-heading" className="text-lg font-semibold text-foreground">
                Questions and dispute message
              </h2>
              {result.negotiation_questions.length > 0 && (
                <ul className="mt-3 flex flex-col gap-2">
                  {result.negotiation_questions.map((question) => (
                    <li key={billExplanation(question)} className="flex items-start gap-2 text-sm text-foreground">
                      <Check size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-primary" />
                      {billExplanation(question)}
                    </li>
                  ))}
                </ul>
              )}
              {result.dispute_message && (
                <div className="bill-dispute-message">
                  <h3>Dispute message</h3>
                  <p>{result.dispute_message}</p>
                  <button type="button" onClick={copyDispute} className="bill-button bill-button--secondary">
                    <Copy size={16} aria-hidden="true" />
                    {copied ? 'Copied' : 'Copy Message'}
                  </button>
                </div>
              )}
            </section>
          )}

          {corrections && (
            <section aria-labelledby="bill-corrections-heading" className="bill-panel">
              <h2 id="bill-corrections-heading" className="text-lg font-semibold text-foreground">
                Check and correct the extracted figures
              </h2>
              <p className="mt-2 max-w-prose text-sm leading-relaxed text-muted">
                Check the figures against your documents. Recalculate uses your edits without
                reading the documents again.
              </p>
              <div className="mt-5 grid gap-6 lg:grid-cols-2">
                <fieldset disabled={recalculating} className="flex flex-col gap-4">
                  <legend className="text-base font-semibold text-foreground">Agreement</legend>
                  <div className="grid grid-cols-2 gap-3">
                    <BillMoneyField
                      id="corr-agreement-plan"
                      label="Monthly plan charge (₹)"
                      value={corrections.agreement.monthly_plan_charge}
                      onChange={(v) => patchAgreement({ monthly_plan_charge: v })}
                    />
                    <BillMoneyField
                      id="corr-agreement-tax"
                      label="Tax rate (%)"
                      value={corrections.agreement.tax_rate_pct}
                      onChange={(v) => patchAgreement({ tax_rate_pct: v })}
                    />
                  </div>
                  <BillChargeRows
                    title="Agreed charges"
                    idPrefix="corr-agreed"
                    charges={corrections.agreement.agreed_charges}
                    onPatch={(i, p) => patchCharge('agreement', 'agreed_charges', i, p)}
                    onRemove={(i) => removeCharge('agreement', 'agreed_charges', i)}
                    onAdd={() => addCharge('agreement', 'agreed_charges')}
                  />
                  <BillChargeRows
                    title="Documented discounts / credits"
                    idPrefix="corr-ag-discounts"
                    charges={corrections.agreement.discounts}
                    onPatch={(i, p) => patchCharge('agreement', 'discounts', i, p)}
                    onRemove={(i) => removeCharge('agreement', 'discounts', i)}
                    onAdd={() => addCharge('agreement', 'discounts')}
                  />
                </fieldset>
                <fieldset disabled={recalculating} className="flex flex-col gap-4">
                  <legend className="text-base font-semibold text-foreground">Invoice</legend>
                  <div className="grid grid-cols-2 gap-3">
                    <BillMoneyField
                      id="corr-invoice-subtotal"
                      label="Subtotal (₹)"
                      value={corrections.invoice.subtotal}
                      onChange={(v) => patchInvoice({ subtotal: v })}
                    />
                    <BillMoneyField
                      id="corr-invoice-discount"
                      label="Discount applied (₹)"
                      value={corrections.invoice.discount_total}
                      onChange={(v) => patchInvoice({ discount_total: v })}
                    />
                    <BillMoneyField
                      id="corr-invoice-taxrate"
                      label="Tax rate (%)"
                      value={corrections.invoice.tax_rate_pct}
                      onChange={(v) => patchInvoice({ tax_rate_pct: v })}
                    />
                    <BillMoneyField
                      id="corr-invoice-tax"
                      label="Tax amount (₹)"
                      value={corrections.invoice.tax_amount}
                      onChange={(v) => patchInvoice({ tax_amount: v })}
                    />
                    <BillMoneyField
                      id="corr-invoice-total"
                      label="Total payable (₹)"
                      value={corrections.invoice.total_payable}
                      onChange={(v) => patchInvoice({ total_payable: v })}
                    />
                  </div>
                  <BillChargeRows
                    title="Invoice line items"
                    idPrefix="corr-lines"
                    charges={corrections.invoice.line_items}
                    onPatch={(i, p) => patchCharge('invoice', 'line_items', i, p)}
                    onRemove={(i) => removeCharge('invoice', 'line_items', i)}
                    onAdd={() => addCharge('invoice', 'line_items')}
                  />
                </fieldset>
              </div>
              <button
                type="button"
                onClick={handleRecalculate}
                disabled={recalculating}
                data-testid="bill-recalculate-button"
                className="bill-button bill-button--primary mt-6"
              >
                {recalculating ? 'Recalculating…' : 'Recalculate'}
              </button>
              <span role="status" className="sr-only">{recalculating ? 'Recalculating your bill…' : ''}</span>
              {errorMessage && <p role="alert" data-testid="bill-error" className="bill-error mt-3">{errorMessage}</p>}
            </section>
          )}

          <section aria-labelledby="bill-evidence-heading" className="bill-panel bill-evidence">
            <h2 id="bill-evidence-heading" className="text-lg font-semibold text-foreground">
              Supporting document evidence
            </h2>
            {original && <details className="mt-4 text-sm text-muted">
              <summary className="min-h-11 cursor-pointer font-semibold text-primary">Original agreement figures</summary>
              <p>Monthly plan charge · {formatINR(original.agreement.monthly_plan_charge)}</p>
              {original.agreement.agreed_charges.map((charge, index) =>
                <p key={index}>{charge.label} · {formatINR(charge.amount)}</p>)}
            </details>}
            <BillEvidence label="Service agreement" source={original?.agreement_evidence ?? null} />
            <BillEvidence label="Current invoice" source={original?.invoice_evidence ?? null} />
          </section>
        </>
      )}
    </div>
  )
}

function BillMoneyField({
  id,
  label,
  value,
  onChange,
}: {
  id: string
  label: string
  value: string | null
  onChange: (value: string | null) => void
}) {
  return (
    <div>
      <label htmlFor={id} className={labelClass}>
        {label}
      </label>
      <input
        id={id}
        name={id}
        type="text"
        inputMode="decimal"
        autoComplete="off"
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value.trim() === '' ? null : e.target.value)}
        className={`${inputClass} tabular-nums`}
      />
    </div>
  )
}

function BillChargeRows({
  title,
  idPrefix,
  charges,
  onPatch,
  onRemove,
  onAdd,
}: {
  title: string
  idPrefix: string
  charges: BillCharge[]
  onPatch: (index: number, patch: Partial<BillCharge>) => void
  onRemove: (index: number) => void
  onAdd: () => void
}) {
  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm font-medium text-foreground">{title}</p>
      {charges.map((charge, index) => (
        <div key={index} className="flex flex-col gap-2 rounded-md border border-border-subtle p-3">
          <div className="flex items-center gap-2">
            <label className="sr-only" htmlFor={`${idPrefix}-${index}-label`}>
              {title} charge {index + 1} name
            </label>
            <input
              id={`${idPrefix}-${index}-label`}
              name={`${idPrefix}-${index}-label`}
              type="text"
              autoComplete="off"
              value={charge.label}
              onChange={(e) => onPatch(index, { label: e.target.value })}
              className={`${inputClass} flex-1`}
            />
            <button
              type="button"
              onClick={() => onRemove(index)}
              aria-label={`Remove charge ${charge.label}`}
              className="flex min-h-11 min-w-11 cursor-pointer items-center justify-center rounded-md text-muted transition-colors duration-150 hover:bg-background hover:text-error"
            >
              <X size={18} aria-hidden="true" />
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <div>
              <label htmlFor={`${idPrefix}-${index}-amount`} className={labelClass}>
                Amount (₹)
              </label>
              <input
                id={`${idPrefix}-${index}-amount`}
                name={`${idPrefix}-${index}-amount`}
                type="text"
                inputMode="decimal"
                autoComplete="off"
                value={charge.amount}
                onChange={(e) => onPatch(index, { amount: e.target.value })}
                className={`${inputClass} tabular-nums`}
              />
            </div>
            <div>
              <label htmlFor={`${idPrefix}-${index}-kind`} className={labelClass}>
                Type
              </label>
              <select
                id={`${idPrefix}-${index}-kind`}
                name={`${idPrefix}-${index}-kind`}
                value={charge.kind}
                onChange={(e) => onPatch(index, { kind: e.target.value as BillCharge['kind'] })}
                className={inputClass}
              >
                <option value="plan">Plan</option>
                <option value="addon">Add-on</option>
                <option value="service">Service</option>
                <option value="discount">Discount</option>
                <option value="credit">Credit</option>
                <option value="tax">Tax</option>
                <option value="other">Other</option>
              </select>
            </div>
          </div>
        </div>
      ))}
      <button
        type="button"
        onClick={onAdd}
        className="inline-flex min-h-11 w-fit cursor-pointer items-center rounded-md px-2 text-sm font-semibold text-primary transition-colors duration-150 hover:bg-background"
      >
        + Add a charge
      </button>
    </div>
  )
}


/* ------------------------------------------------------------------ */
/* App shell                                                          */
/* ------------------------------------------------------------------ */

export default function App() {
  const { state } = useReviews()
  const navigation = useDashboardNavigation(state)
  const { route, entry } = navigation
  const [menuOpen, setMenuOpen] = useState(false)
  const [backendStatus, setBackendStatus] = useState<BackendStatus>('checking')
  const [healthAttempt, setHealthAttempt] = useState(0)
  const reduceMotion = useReducedMotion()

  // Only check on mount or when the user explicitly retries the connection.
  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false
    fetchHealth({ signal: controller.signal })
      .then(() => {
        if (!cancelled) setBackendStatus('connected')
      })
      .catch(() => {
        if (!cancelled) setBackendStatus('unavailable')
      })
    return () => {
      cancelled = true
      controller.abort()
    }
  }, [healthAttempt])

  useEffect(() => { setMenuOpen(false) }, [route, entry])

  useEffect(() => {
    document.title = `${titleFor(route)} — PaisaGuard`
  }, [route])

  const service = SERVICES.find((s) => s.id === route)

  return (
    <navigation.Provider value={navigation.controls}>
    <div className="flex min-h-screen bg-background">
      <a
        href="#main-content"
        onClick={event => {
          event.preventDefault()
          document.getElementById('main-content')?.focus()
        }}
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-md focus:bg-primary focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>

      <Sidebar route={route} />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          route={route}
          onMenu={() => setMenuOpen(true)}
          backendStatus={backendStatus}
        />

        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 sm:px-6 lg:px-8 lg:pb-10"
        >
          <motion.div
            key={route === 'overview' ? route : state[route].id}
            initial={{ opacity: 0, y: reduceMotion ? 0 : 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: reduceMotion ? 0 : 0.25, ease: [0.25, 1, 0.5, 1] }}
          >
            {navigation.notice && <p role="status" className="mb-4 text-sm text-muted">{navigation.notice}</p>}
            {route === 'overview' || !service ? (
              <OverviewPage expanded={navigation.expanded} setExpanded={navigation.setExpanded} />
            ) : route === 'offers' ? (
              <OfferPage service={service} />
            ) : route === 'bills' ? (
              <BillPage service={service} />
            ) : (
              <SubscriptionPage backendStatus={backendStatus} retryConnection={() => {
                setBackendStatus('checking')
                setHealthAttempt(attempt => attempt + 1)
              }} />
            )}
          </motion.div>
        </main>

        <footer className="border-t border-border-subtle bg-surface">
          <div className="app-footer-content mx-auto flex max-w-5xl flex-col gap-1 px-4 pt-4 text-xs text-muted sm:px-6 lg:px-8">
            <p className="font-medium text-foreground">PaisaGuard — Think before you spend.</p>
            <p>Your reviews are kept in memory while you use PaisaGuard. Refreshing or closing this page clears the reviews shown here.</p>
            <ClearReview service="all" label="Clear all financial reviews" />
            <p>
              Estimates are based on the documents you provide.
            </p>
          </div>
        </footer>
      </div>

      <MobileDrawer open={menuOpen} route={route} onClose={() => setMenuOpen(false)} />
      <BottomNav route={route} />
    </div>
    </navigation.Provider>
  )
}
