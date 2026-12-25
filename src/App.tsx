import { useEffect, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'framer-motion'
import {
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Calculator,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  Copy,
  FileText,
  Inbox,
  Info,
  LayoutGrid,
  ListChecks,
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
  analyzeOffers,
  fetchHealth,
  recalculateOffers,
  type BackendStatus,
  type ExtractedOffer,
  type OfferAnalysisResponse,
  type OfferCharge,
} from './api'

/* ------------------------------------------------------------------ */
/* Routing — hash based so every screen is deep-linkable and the     */
/* browser back button works without a router dependency.            */
/* ------------------------------------------------------------------ */

type RouteId = 'overview' | 'offers' | 'bills' | 'subscriptions'

interface Service {
  id: Exclude<RouteId, 'overview'>
  title: string
  tagline: string
  description: string
  icon: LucideIcon
  /** Label of the (future) primary action — shown disabled for now. */
  ctaLabel: string
  /** What the service will do, in plain language. Not implemented yet. */
  futureCapability: string
  /** Categories that will be checked — no results are claimed. */
  plannedChecks: string[]
}

const SERVICES: Service[] = [
  {
    id: 'offers',
    title: 'Offer Intelligence',
    tagline: 'Compare before you buy.',
    description:
      'Check whether a deal is genuinely a good price, or whether hidden costs make it more expensive than it looks.',
    icon: Tag,
    ctaLabel: 'Compare this offer',
    futureCapability:
      'You will be able to paste a product link or upload a screenshot of an offer, and PaisaGuard will compare the total cost against alternatives before you pay.',
    plannedChecks: [
      'Listed price vs market price',
      'Hidden fees — shipping, handling and GST',
      'EMI total cost vs paying upfront',
      'Return policy and offer terms',
    ],
  },
  {
    id: 'bills',
    title: 'Bill Intelligence',
    tagline: 'Verify before you pay.',
    description:
      'Check a utility, telecom or card bill for overcharges, duplicates or plan mismatches before you pay it.',
    icon: ReceiptText,
    ctaLabel: 'Verify this bill',
    futureCapability:
      'You will be able to upload a bill (PDF or photo) and PaisaGuard will verify each line item against your plan before you pay.',
    plannedChecks: [
      'Billing period matches usage',
      'Duplicate or pending charges',
      'Plan rate vs charged rate',
      'Late fees and surcharges',
    ],
  },
  {
    id: 'subscriptions',
    title: 'Subscription Intelligence',
    tagline: 'Eliminate recurring waste.',
    description:
      'Find subscriptions you no longer use, duplicates you are paying for twice, and price rises you were not told about.',
    icon: Repeat,
    ctaLabel: 'Find waste',
    futureCapability:
      'You will be able to scan a bank or card statement, or add subscriptions manually, and PaisaGuard will flag the recurring charges worth cancelling.',
    plannedChecks: [
      'Active vs unused subscriptions',
      'Duplicate services, e.g. two music plans',
      'Price increases since signup',
      'Free trials that convert to paid',
    ],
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

function routeFromHash(): RouteId {
  switch (window.location.hash) {
    case '#/offers':
      return 'offers'
    case '#/bills':
      return 'bills'
    case '#/subscriptions':
      return 'subscriptions'
    default:
      return 'overview'
  }
}

function hrefFor(id: RouteId): string {
  return id === 'overview' ? '#/' : `#/${id}`
}

function titleFor(id: RouteId): string {
  if (id === 'overview') return 'Overview'
  return SERVICES.find((s) => s.id === id)?.title ?? 'Overview'
}

/* ------------------------------------------------------------------ */
/* Shared styles (tokens from design-system/paisaguard/MASTER.md)    */
/* ------------------------------------------------------------------ */

const btnPrimary =
  'inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-md bg-primary px-6 text-base font-semibold text-white transition-opacity duration-150 hover:opacity-90 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:active:scale-100'
const btnSecondary =
  'inline-flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-md border-2 border-border bg-transparent px-6 text-base font-semibold text-primary transition-colors duration-150 hover:border-primary hover:bg-primary/5 active:scale-[0.98]'
const cardClass =
  'rounded-md border border-border bg-surface p-6 shadow-sm transition-[box-shadow,border-color] duration-150 hover:border-primary hover:shadow-md'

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

function Sidebar() {
  const [collapsed, setCollapsed] = useState(false)
  const [route, setRoute] = useState<RouteId>(() => routeFromHash())

  useEffect(() => {
    const onChange = () => setRoute(routeFromHash())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])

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
            Early build — the three services are being built next. No figures are shown until a
            review runs.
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
    <header className="sticky top-0 z-30 border-b border-border bg-surface">
      <div className="mx-auto flex h-16 max-w-5xl items-center gap-3 px-4 sm:px-6 lg:px-8">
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
        {backendStatus === 'connected' ? (
          <span className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-success/40 bg-surface px-3 py-1.5 text-xs font-medium text-success">
            <Check size={14} aria-hidden="true" />
            Backend connected
          </span>
        ) : backendStatus === 'unavailable' ? (
          <span className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-background px-3 py-1.5 text-xs font-medium text-muted">
            <WifiOff size={14} aria-hidden="true" />
            Backend unavailable
          </span>
        ) : (
          <span className="ml-auto inline-flex items-center gap-1.5 rounded-full border border-border-subtle bg-background px-3 py-1.5 text-xs font-medium text-muted">
            <Clock size={14} aria-hidden="true" />
            Checking backend…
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
              Early build — services are being built next.
            </p>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  )
}

function BottomNav({ route }: { route: RouteId }) {
  return (
    <nav
      aria-label="Primary mobile"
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

function scrollToServices() {
  document.getElementById('services')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function OverviewPage() {
  return (
    <div className="flex flex-col gap-8">
      <section aria-labelledby="welcome-heading">
        <h1 id="welcome-heading" className="text-2xl font-semibold leading-snug text-foreground">
          Think before you spend.
        </h1>
        <p className="mt-2 max-w-prose text-base leading-relaxed text-muted">
          Compare an offer before you buy, verify a bill before you pay, or find subscriptions you
          no longer use. Pick a service below to start — each one is being built now, and nothing
          is calculated until you submit a document.
        </p>
        <div className="mt-5 flex flex-col gap-3 sm:flex-row">
          <button type="button" onClick={scrollToServices} className={btnPrimary}>
            Start a new review
          </button>
        </div>
      </section>

      <section aria-labelledby="active-reviews-heading" className={cardClass}>
        <h2 id="active-reviews-heading" className="text-lg font-semibold text-foreground">
          Active reviews
        </h2>
        <div
          data-testid="active-reviews-empty"
          className="mt-4 flex flex-col items-start gap-3"
        >
          <span className="flex h-11 w-11 items-center justify-center rounded-full bg-background text-muted">
            <Inbox size={22} aria-hidden="true" />
          </span>
          <p className="font-medium text-foreground">No active reviews yet.</p>
          <p className="max-w-prose text-sm leading-relaxed text-muted">
            When you start a review, it will appear here with its finding and supporting evidence.
          </p>
          <button
            type="button"
            onClick={scrollToServices}
            className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-md px-2 text-sm font-semibold text-primary transition-colors duration-150 hover:bg-background"
          >
            Browse the services
            <ArrowRight size={16} aria-hidden="true" />
          </button>
        </div>
      </section>

      <section id="services" aria-labelledby="services-heading" className="scroll-mt-24">
        <h2 id="services-heading" className="text-xl font-semibold text-foreground">
          Start a review
        </h2>
        <p className="mt-1 text-sm text-muted">
          Three services, one goal: no rupee spent without a second look.
        </p>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {SERVICES.map((service) => {
            const Icon = service.icon
            return (
              <article key={service.id} data-testid={`service-card-${service.id}`} className={cardClass}>
                <span className="flex h-11 w-11 items-center justify-center rounded-md bg-background text-primary">
                  <Icon size={22} aria-hidden="true" />
                </span>
                <h3 className="mt-4 text-lg font-semibold text-foreground">{service.title}</h3>
                <p className="mt-1 text-sm font-medium text-primary">{service.tagline}</p>
                <p className="mt-2 text-sm leading-relaxed text-muted">{service.description}</p>
                <a
                  href={hrefFor(service.id)}
                  className="mt-4 inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-md px-2 text-sm font-semibold text-primary transition-colors duration-150 hover:bg-background"
                >
                  Open {service.title.replace(' Intelligence', '')} Intelligence
                  <ArrowRight size={16} aria-hidden="true" />
                </a>
              </article>
            )
          })}
        </div>
      </section>
    </div>
  )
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

function validateOfferFile(file: File): string | null {
  const lower = file.name.toLowerCase()
  if (!ALLOWED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
    return 'Unsupported file type. Upload a PDF or an image (PNG, JPG, WEBP).'
  }
  if (file.size === 0) return 'This file is empty.'
  if (file.size > MAX_FILE_BYTES) {
    return `File is ${formatBytes(file.size)} — the maximum is ${formatBytes(MAX_FILE_BYTES)}.`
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

function cloneOffer(offer: ExtractedOffer): ExtractedOffer {
  return JSON.parse(JSON.stringify(offer)) as ExtractedOffer
}

type OfferSlotState = { file: File | null; error: string | null; dragOver: boolean }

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
  const inputId = `offer-file-${label.toLowerCase().replace(/\s+/g, '-')}`
  return (
    <div
      data-testid={`offer-slot-${label}`}
      onDragOver={(e) => {
        e.preventDefault()
        if (!disabled) onPickDragChange(label, true)
      }}
      onDragLeave={() => onPickDragChange(label, false)}
      onDrop={(e) => {
        e.preventDefault()
        onPickDragChange(label, false)
        const file = e.dataTransfer.files?.[0]
        if (file && !disabled) onPick(file)
      }}
      className={`flex flex-col gap-3 rounded-md border bg-surface p-5 shadow-sm transition-colors duration-150 ${
        slot.dragOver ? 'border-primary bg-background' : 'border-border'
      }`}
    >
      <div>
        <h3 className="text-lg font-semibold text-foreground">{label}</h3>
        <p className="mt-1 text-sm text-muted">
          PDF or image, up to {formatBytes(MAX_FILE_BYTES)}. Drag and drop it here, or choose a
          file. Nothing is uploaded until you press Compare Offers.
        </p>
      </div>
      {slot.file ? (
        <div className="flex items-center gap-3">
          <FileText size={22} aria-hidden="true" className="shrink-0 text-primary" />
          <span className="min-w-0 flex-1">
            <span className="block truncate text-sm font-medium text-foreground" title={slot.file.name}>
              {slot.file.name}
            </span>
            <span className="block text-xs tabular-nums text-muted">{formatBytes(slot.file.size)}</span>
          </span>
          <button
            type="button"
            onClick={onRemove}
            disabled={disabled}
            aria-label={`Remove ${label} file`}
            className="flex min-h-11 min-w-11 cursor-pointer items-center justify-center rounded-md text-muted transition-colors duration-150 hover:bg-background hover:text-error disabled:cursor-not-allowed disabled:opacity-50"
          >
            <X size={20} aria-hidden="true" />
          </button>
        </div>
      ) : (
        <div>
          <label
            htmlFor={inputId}
            className={`${btnSecondary} ${disabled ? 'pointer-events-none opacity-50' : ''}`}
          >
            <Upload size={18} aria-hidden="true" />
            Choose file
          </label>
          <input
            id={inputId}
            type="file"
            accept=".pdf,.png,.jpg,.jpeg,.webp"
            className="sr-only"
            disabled={disabled}
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) onPick(file)
              e.target.value = ''
            }}
          />
        </div>
      )}
      {slot.error && (
        <p role="alert" className="text-sm font-medium text-error">
          {slot.error}
        </p>
      )}
    </div>
  )
}

// Drag-highlight state lives in OfferPage; this bridge keeps OfferSlot presentational.
let dragSetter: ((label: string, value: boolean) => void) | null = null
function onPickDragChange(label: string, value: boolean) {
  dragSetter?.(label, value)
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
  const [slotA, setSlotA] = useState<OfferSlotState>({ file: null, error: null, dragOver: false })
  const [slotB, setSlotB] = useState<OfferSlotState>({ file: null, error: null, dragOver: false })
  const [referencePrice, setReferencePrice] = useState('')
  const [phase, setPhase] = useState<'idle' | 'processing' | 'done' | 'error'>('idle')
  const [errorMessage, setErrorMessage] = useState<string | null>(null)
  const [result, setResult] = useState<OfferAnalysisResponse | null>(null)
  const [corrections, setCorrections] = useState<{ a: ExtractedOffer; b: ExtractedOffer } | null>(null)
  const [recalculating, setRecalculating] = useState(false)
  const [copied, setCopied] = useState(false)
  const [submissionId, setSubmissionId] = useState(() => crypto.randomUUID())

  dragSetter = (label, value) => {
    const patch = (prev: OfferSlotState) => ({ ...prev, dragOver: value })
    if (label === 'Offer A') setSlotA(patch)
    else setSlotB(patch)
  }

  const processing = phase === 'processing'
  const canCompare = Boolean(slotA.file && slotB.file && !slotA.error && !slotB.error && !processing)

  function pickFile(which: 'a' | 'b', file: File) {
    const error = validateOfferFile(file)
    const next: OfferSlotState = { file: error ? null : file, error, dragOver: false }
    if (which === 'a') setSlotA(next)
    else setSlotB(next)
    setResult(null)
    setCorrections(null)
    setPhase('idle')
    setErrorMessage(null)
    setSubmissionId(crypto.randomUUID())
  }

  function removeFile(which: 'a' | 'b') {
    const empty: OfferSlotState = { file: null, error: null, dragOver: false }
    if (which === 'a') setSlotA(empty)
    else setSlotB(empty)
    setResult(null)
    setCorrections(null)
    setPhase('idle')
    setErrorMessage(null)
    setSubmissionId(crypto.randomUUID())
  }

  async function handleCompare() {
    if (!slotA.file || !slotB.file || processing) return
    setPhase('processing')
    setErrorMessage(null)
    try {
      const response = await analyzeOffers(slotA.file, slotB.file, {
        referenceCashPrice: referencePrice.trim() || undefined,
        submissionId,
      })
      setResult(response)
      setCorrections({
        a: cloneOffer(response.offer_a.extracted),
        b: cloneOffer(response.offer_b.extracted),
      })
      setPhase('done')
    } catch (err) {
      setPhase('error')
      if (err instanceof ApiRequestError) {
        const pollHint =
          err.code === 'sarvam_poll_timeout'
            ? ' Press Compare Offers again with the same files — processing resumes instead of resubmitting the documents.'
            : ''
        setErrorMessage(`${err.message}${pollHint}`)
      } else {
        setErrorMessage('The comparison failed unexpectedly. Please try again.')
      }
    }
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
    setRecalculating(true)
    setErrorMessage(null)
    try {
      const response = await recalculateOffers({
        offer_a: corrections.a,
        offer_b: corrections.b,
        reference_cash_price: referencePrice.trim() || null,
        // Preserve genuine document evidence across recalculation (OI-003);
        // corrected fields themselves are labelled user-provided, not verified.
        source_evidence_a: result?.offer_a.source_evidence ?? null,
        source_evidence_b: result?.offer_b.source_evidence ?? null,
      })
      setResult(response)
      setCorrections({
        a: cloneOffer(response.offer_a.extracted),
        b: cloneOffer(response.offer_b.extracted),
      })
      setCopied(false)
    } catch (err) {
      setErrorMessage(
        err instanceof ApiRequestError
          ? err.message
          : 'Recalculation failed unexpectedly. Please try again.',
      )
    } finally {
      setRecalculating(false)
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

  return (
    <div className="flex flex-col gap-6">
      <div>
        <a
          href="#/"
          className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-md px-2 text-sm font-semibold text-primary transition-colors duration-150 hover:bg-surface"
        >
          <ArrowLeft size={16} aria-hidden="true" />
          Back to overview
        </a>
        <h1 className="mt-2 text-2xl font-semibold leading-snug text-foreground">{service.title}</h1>
        <p className="mt-1 text-base text-muted">{service.tagline}</p>
        <p className="mt-3 inline-flex items-center gap-1.5 rounded-full border border-success/40 bg-surface px-3 py-1.5 text-sm font-medium text-success">
          <Check size={16} aria-hidden="true" />
          Available — analysis runs only when you press Compare Offers
        </p>
      </div>

      <section aria-labelledby="offer-upload-heading" className="flex flex-col gap-4">
        <h2 id="offer-upload-heading" className="text-xl font-semibold text-foreground">
          Upload two quotations
        </h2>
        <div className="grid gap-4 md:grid-cols-2">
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
        <div className="max-w-md">
          <label htmlFor="reference-cash-price" className={labelClass}>
            Reference cash price (optional)
          </label>
          <input
            id="reference-cash-price"
            type="text"
            inputMode="decimal"
            autoComplete="off"
            placeholder="e.g. 33000…"
            value={referencePrice}
            disabled={processing}
            onChange={(e) => setReferencePrice(e.target.value)}
            className={`${inputClass} tabular-nums`}
          />
          <p className="mt-1.5 text-sm text-muted">
            Used only to show the extra cost of financing versus paying in cash.
          </p>
        </div>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
          <button
            type="button"
            onClick={handleCompare}
            disabled={!canCompare}
            data-testid="compare-offers-button"
            className={btnPrimary}
          >
            {processing ? 'Analyzing…' : 'Compare Offers'}
          </button>
          <p className="text-sm text-muted">
            {slotA.file && slotB.file
              ? 'Both quotations are ready. Compare Offers sends them for extraction and calculation.'
              : 'Add one quotation to Offer A and one to Offer B to enable comparison.'}
          </p>
        </div>
        {processing && (
          <p role="status" aria-live="polite" className="text-sm font-medium text-primary">
            Comparing offers — extracting document text and calculating totals. This can take a
            minute.
          </p>
        )}
        {phase === 'error' && errorMessage && (
          <p
            role="alert"
            data-testid="offer-error"
            className="rounded-md border border-error/40 bg-surface px-4 py-3 text-sm font-medium text-error"
          >
            {errorMessage}
          </p>
        )}
      </section>

      {result && calcA && calcB && (
        <>
          <section aria-labelledby="offer-summary-heading" className={cardClass}>
            <h2 id="offer-summary-heading" className="text-lg font-semibold text-foreground">
              Comparison summary
            </h2>
            {result.comparison.comparable && result.comparison.cheaper_offer ? (
              <p className="mt-2 text-base leading-relaxed text-foreground">
                Offer {result.comparison.cheaper_offer} is cheaper overall by{' '}
                <span className="font-semibold tabular-nums">
                  {formatINR(result.comparison.potential_savings)}
                </span>{' '}
                — total payable {formatINR(result.comparison.cheaper_offer === 'A' ? calcA.total_payable : calcB.total_payable)}{' '}
                versus {formatINR(result.comparison.cheaper_offer === 'A' ? calcB.total_payable : calcA.total_payable)}.
              </p>
            ) : (
              <p className="mt-2 text-base leading-relaxed text-foreground">
                A reliable winner cannot be declared yet. See the warnings below — a missing or
                unclear figure must be resolved first.
              </p>
            )}
            {result.comparison.warnings.length > 0 && (
              <ul className="mt-3 flex flex-col gap-1.5">
                {result.comparison.warnings.map((warning) => (
                  <li
                    key={warning}
                    className="flex items-start gap-2 text-sm font-medium text-warning"
                  >
                    <Info size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
                    {warning}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section aria-labelledby="offer-table-heading" className={cardClass}>
            <h2 id="offer-table-heading" className="text-lg font-semibold text-foreground">
              Side-by-side comparison
            </h2>
            <div className="mt-4 overflow-x-auto">
              <table className="w-full min-w-[420px] border-collapse text-left text-sm">
                <thead>
                  <tr>
                    <th scope="col" className="border-b-2 border-border px-4 py-3 font-semibold text-muted">
                      Figure
                    </th>
                    <th scope="col" className="border-b-2 border-border px-4 py-3 font-semibold text-muted">
                      Offer A{result.offer_a.extracted.provider ? ` — ${result.offer_a.extracted.provider}` : ''}
                    </th>
                    <th scope="col" className="border-b-2 border-border px-4 py-3 font-semibold text-muted">
                      Offer B{result.offer_b.extracted.provider ? ` — ${result.offer_b.extracted.provider}` : ''}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {comparisonRows.map(([label, a, b], index) => {
                    const isTotal = index === comparisonRows.length - 1
                    return (
                      <tr key={label} className={isTotal ? 'bg-background' : undefined}>
                        <th scope="row" className="border-b border-border-subtle px-4 py-3 font-medium text-foreground">
                          {label}
                        </th>
                        <td className={`border-b border-border-subtle px-4 py-3 tabular-nums ${isTotal ? 'font-semibold text-primary' : 'text-foreground'}`}>
                          {a}
                        </td>
                        <td className={`border-b border-border-subtle px-4 py-3 tabular-nums ${isTotal ? 'font-semibold text-primary' : 'text-foreground'}`}>
                          {b}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
            {(!calcA.complete || !calcB.complete) && (
              <p className="mt-3 text-sm text-muted">
                A dash means the figure could not be calculated authoritatively yet. Correct the
                extracted values below and recalculate.
              </p>
            )}
          </section>

          <section aria-labelledby="offer-findings-heading" className={cardClass}>
            <h2 id="offer-findings-heading" className="text-lg font-semibold text-foreground">
              Findings
            </h2>
            {result.based_on_user_corrections && (
              <p
                role="note"
                className="mt-3 flex items-start gap-2 rounded-md border border-warning/40 bg-background px-3 py-2.5 text-sm font-medium text-warning"
              >
                <Info size={16} aria-hidden="true" className="mt-0.5 shrink-0" />
                You corrected some figures. Amounts below were recalculated from your corrections;
                any AI explanation from the original extraction may be outdated.
              </p>
            )}
            <ul className="mt-4 flex flex-col gap-4">
              {result.findings.map((finding) => {
                const meta = FINDING_KIND[finding.kind]
                const Icon = meta.icon
                return (
                  <li key={`${finding.kind}-${finding.title}`} className="flex flex-col gap-1.5">
                    <span
                      className={`inline-flex w-fit items-center gap-1.5 rounded-full border bg-surface px-2.5 py-1 text-xs font-medium ${meta.className}`}
                    >
                      <Icon size={13} aria-hidden="true" />
                      {meta.label}
                    </span>
                    <p className="font-semibold text-foreground">{finding.title}</p>
                    <p className="max-w-prose text-sm leading-relaxed text-muted">{finding.detail}</p>
                  </li>
                )
              })}
            </ul>
            {result.conditional_savings.length > 0 && (
              <div className="mt-6 border-t border-border-subtle pt-4">
                <h3 className="text-base font-semibold text-foreground">Conditional savings</h3>
                <ul className="mt-2 flex flex-col gap-2">
                  {result.conditional_savings.map((saving) => (
                    <li key={`${saving.offer}-${saving.charge_label}`} className="text-sm leading-relaxed text-muted">
                      <span className="font-medium text-foreground">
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

          <section aria-labelledby="offer-negotiation-heading" className={cardClass}>
            <h2 id="offer-negotiation-heading" className="text-lg font-semibold text-foreground">
              Negotiation opportunities
            </h2>
            <ul className="mt-3 flex flex-col gap-2">
              {result.negotiation_questions.map((question) => (
                <li key={question} className="flex items-start gap-2 text-sm text-foreground">
                  <Check size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-primary" />
                  {question}
                </li>
              ))}
            </ul>
            <h3 className="mt-5 text-base font-semibold text-foreground">Negotiation script</h3>
            <p className="mt-2 max-w-prose whitespace-pre-wrap text-sm leading-relaxed text-foreground">
              {result.negotiation_script}
            </p>
            <button
              type="button"
              onClick={copyScript}
              className={`${btnSecondary} mt-4`}
            >
              <Copy size={16} aria-hidden="true" />
              {copied ? 'Copied' : 'Copy script'}
            </button>
          </section>

          {corrections && (
            <section aria-labelledby="offer-corrections-heading" className={cardClass}>
              <h2 id="offer-corrections-heading" className="text-lg font-semibold text-foreground">
                Check and correct the extracted figures
              </h2>
              <p className="mt-2 max-w-prose text-sm leading-relaxed text-muted">
                Extraction can misread a document. Correct anything that looks wrong, then
                recalculate — totals are recomputed on the backend from your values, without
                re-reading the documents.
              </p>
              <div className="mt-5 grid gap-6 md:grid-cols-2">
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
              <button
                type="button"
                onClick={handleRecalculate}
                disabled={recalculating}
                data-testid="recalculate-button"
                className={`${btnPrimary} mt-6`}
              >
                {recalculating ? 'Recalculating…' : 'Recalculate totals'}
              </button>
            </section>
          )}

          <section aria-labelledby="offer-evidence-heading" className={cardClass}>
            <h2 id="offer-evidence-heading" className="text-lg font-semibold text-foreground">
              Supporting document evidence
            </h2>
            {(['a', 'b'] as const).map((side) => {
              const offerResult = side === 'a' ? result.offer_a : result.offer_b
              const texts = evidenceTexts(offerResult.source_evidence)
              return (
                <details key={side} className="mt-4 border-t border-border-subtle pt-4 first:border-t-0 first:pt-0">
                  <summary className="flex min-h-11 cursor-pointer items-center text-sm font-semibold text-primary">
                    Offer {side.toUpperCase()} — extracted text and charge sources
                  </summary>
                  <div className="mt-2 flex flex-col gap-2">
                    {offerResult.extracted.charges
                      .filter((c) => c.source_excerpt)
                      .map((charge) => (
                        <p key={charge.label} className="text-sm text-muted">
                          <span className="font-medium text-foreground">{charge.label}:</span> “
                          {charge.source_excerpt}”
                        </p>
                      ))}
                    {texts.slice(0, 3).map((text, index) => (
                      <p
                        key={index}
                        className="max-w-prose whitespace-pre-wrap rounded-md bg-background p-3 text-xs leading-relaxed text-muted"
                      >
                        {text.slice(0, 600)}
                      </p>
                    ))}
                    {texts.length === 0 && offerResult.extracted.charges.every((c) => !c.source_excerpt) && (
                      <p className="text-sm text-muted">
                        No supporting excerpts were returned for this offer. Correct the figures
                        above if anything looks off.
                      </p>
                    )}
                  </div>
                </details>
              )
            })}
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
    <fieldset disabled={disabled} className="flex flex-col gap-4">
      <legend className="text-base font-semibold text-foreground">{sideLabel}</legend>
      <div className="grid grid-cols-2 gap-3">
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

      <div className="flex flex-col gap-3">
        <p className="text-sm font-medium text-foreground">Charges</p>
        {offer.charges.map((charge, index) => (
          <div
            key={`${charge.label}-${index}`}
            className="flex flex-col gap-2 rounded-md border border-border-subtle p-3"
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
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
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
          className="inline-flex min-h-11 w-fit cursor-pointer items-center rounded-md px-2 text-sm font-semibold text-primary transition-colors duration-150 hover:bg-background"
        >
          + Add a charge
        </button>
      </div>
    </fieldset>
  )
}

function ServicePage({ service }: { service: Service }) {
  const Icon = service.icon
  return (
    <div className="flex flex-col gap-6">
      <div>
        <a
          href="#/"
          className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-md px-2 text-sm font-semibold text-primary transition-colors duration-150 hover:bg-surface"
        >
          <ArrowLeft size={16} aria-hidden="true" />
          Back to overview
        </a>
        <h1 className="mt-2 text-2xl font-semibold leading-snug text-foreground">{service.title}</h1>
        <p className="mt-1 text-base text-muted">{service.tagline}</p>
        <p className="mt-3 inline-flex items-center gap-1.5 rounded-full border border-warning/40 bg-surface px-3 py-1.5 text-sm font-medium text-warning">
          <Clock size={16} aria-hidden="true" />
          Service in progress — not yet available
        </p>
      </div>

      <section
        aria-labelledby={`${service.id}-empty-heading`}
        data-testid={`${service.id}-empty-state`}
        className={cardClass}
      >
        <span className="flex h-12 w-12 items-center justify-center rounded-full bg-background text-muted">
          <Icon size={26} aria-hidden="true" />
        </span>
        <h2 id={`${service.id}-empty-heading`} className="mt-4 text-xl font-semibold text-foreground">
          {service.title} is not implemented yet
        </h2>
        <p className="mt-2 max-w-prose text-base leading-relaxed text-muted">
          {service.futureCapability}
        </p>
        <p className="mt-3 text-sm leading-relaxed text-muted">
          This page is a placeholder for the next build step. No document upload or analysis runs
          in this build, and no savings figure is shown.
        </p>

        <div className="mt-6 border-t border-border-subtle pt-5">
          <h3 className="flex items-center gap-2 text-base font-semibold text-foreground">
            <ListChecks size={18} aria-hidden="true" className="text-primary" />
            What we&rsquo;ll check
          </h3>
          <ul className="mt-3 flex flex-col gap-2">
            {service.plannedChecks.map((check) => (
              <li key={check} className="flex items-start gap-2 text-sm text-foreground">
                <Check size={16} aria-hidden="true" className="mt-0.5 shrink-0 text-success" />
                {check}
              </li>
            ))}
          </ul>
        </div>

        <div className="mt-6 flex flex-col gap-3 border-t border-border-subtle pt-5 sm:flex-row sm:items-center">
          <button type="button" disabled className={btnPrimary}>
            {service.ctaLabel}
          </button>
          <p className="text-sm text-muted">Not available yet — this action is disabled.</p>
        </div>
      </section>

      <a href="#/" className={`${btnSecondary} self-start`}>
        Return to overview
      </a>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* App shell                                                          */
/* ------------------------------------------------------------------ */

export default function App() {
  const [route, setRoute] = useState<RouteId>(() => routeFromHash())
  const [menuOpen, setMenuOpen] = useState(false)
  const [backendStatus, setBackendStatus] = useState<BackendStatus>('checking')
  const reduceMotion = useReducedMotion()

  // One health check on mount (no retries). Failure only changes the
  // top-bar status chip — the app remains fully usable with it unavailable.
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
  }, [])

  useEffect(() => {
    const onChange = () => {
      setRoute(routeFromHash())
      setMenuOpen(false)
      window.scrollTo({ top: 0 })
    }
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])

  useEffect(() => {
    document.title = `${titleFor(route)} — PaisaGuard`
  }, [route])

  const service = SERVICES.find((s) => s.id === route)

  return (
    <div className="flex min-h-screen bg-background">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-md focus:bg-primary focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to main content
      </a>

      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          route={route}
          onMenu={() => setMenuOpen(true)}
          backendStatus={backendStatus}
        />

        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto w-full max-w-5xl flex-1 px-4 py-6 pb-28 sm:px-6 lg:px-8 lg:pb-10"
        >
          <motion.div
            key={route}
            initial={{ opacity: 0, y: reduceMotion ? 0 : 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: reduceMotion ? 0 : 0.25, ease: [0.25, 1, 0.5, 1] }}
          >
            {route === 'overview' || !service ? (
              <OverviewPage />
            ) : route === 'offers' ? (
              <OfferPage service={service} />
            ) : (
              <ServicePage service={service} />
            )}
          </motion.div>
        </main>

        <footer className="border-t border-border-subtle bg-surface">
          <div className="mx-auto flex max-w-5xl flex-col gap-1 px-4 py-4 pb-24 text-xs text-muted sm:px-6 lg:px-8 lg:pb-4">
            <p className="font-medium text-foreground">PaisaGuard — Think before you spend.</p>
            <p>
              Financial services are in progress. No amount is shown until a review runs on a
              document you provide.
            </p>
          </div>
        </footer>
      </div>

      <MobileDrawer open={menuOpen} route={route} onClose={() => setMenuOpen(false)} />
      <BottomNav route={route} />
    </div>
  )
}
