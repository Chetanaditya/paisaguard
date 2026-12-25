# Page Design Specification — Subscription Intelligence

> Overrides: `design-system/paisaguard/MASTER.md`
> Page: Subscription Intelligence
> Status: Draft for human approval

---

## Purpose

Journey 3: Eliminate recurring financial waste. User connects or uploads subscription statements and receives a financial finding: which subscriptions are active, which are unused/duplicate, and how much can be saved by cancelling.

**Journey skeleton:** Primary Action → Document Submission → Analysis Progress → Financial Findings → Supporting Evidence → Actionable Next Steps

---

## Layout

### Desktop (1440px)

```
+------------------------------------------------------------------+
|  [Logo]              [Overview] [Findings] [Settings] [Profile]  |
|                                                                  |
|  Subscription Intelligence                                       |
|  Eliminate recurring financial waste.                            |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Primary action:                                          │   |
|  │  [Scan statements or add subscriptions manually]          │   |
|  │  [Find waste]                                             │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  What we're checking                                      │   |
|  │  · Active vs unused subscriptions                         │   |
|  │  · Duplicate services (e.g., two music plans)             │   |
|  │  · Price increases since signup                           │   |
|  │  · Free trials auto-converting to paid                    │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Analysis: Complete                                       │   |
|  │  [●●●●●●●●●●] 100%                                        │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Finding: ₹1,850/month in recurring waste                  │   |
|  │  4 subscriptions found  |  2 flagged for cancellation      │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Evidence                                                  │   |
|  │  · Netflix ₹499/mo (active, last charged 3 days ago)       │   |
|  │  · Spotify ₹119/mo (duplicate with family plan)            │   |
|  │  · Gym ₹1,200/mo (unused 60 days)                          │   |
|  │  [▼] Show cancellation guide                               │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Next steps                                                │   |
|  │  [Cancel Spotify]  [Cancel Gym]  [Set renewal reminders]   │   |
|  └────────────────────────────────────────────────────────────┘   |
+------------------------------------------------------------------+
```

### Mobile (375px–768px)

Single column stacked. Each subscription evidence item is a swipeable row with cancel action. Finding card prominent at top. Next steps as stacked buttons.

---

## Section Specifications

### 1. Page Header

- **Heading:** "Subscription Intelligence" — `--text-h1` (24px, 600)
- **Subheading:** "Eliminate recurring financial waste." — `--text-body` (16px, 400), `--color-muted`

### 2. Primary Action

- **Options:** "Scan statements" (file upload) OR "Add subscriptions manually" (form)
- **File upload:** PDF/image of bank/credit card statements
- **Manual form:** Service name, billing amount, billing cycle (monthly/annual), next charge date
- **Primary CTA:** `.btn-primary`, "Find waste"
- **Helper text:** "We'll scan for active subscriptions, duplicates, and price increases."
- **Skill ownership:** web-design-guidelines (form labels, input types), ui-ux-pro-max (field-grouping, input-helper-text)

### 3. What We're Checking

- **Card:** 4 bullet items
- **Items:** Active vs unused · Duplicate services · Price increases · Free trial auto-conversion
- **Skill ownership:** frontend-design (plain language)

### 4. Analysis Progress

- **State:** "Scanning…" → "Complete"
- **Progress bar:** `--color-success` fill
- **Skill ownership:** ui-ux-pro-max (loading states, animation-optional)

### 5. Financial Finding

- **Headline:** "₹1,850/month in recurring waste" — `--text-h2` (20px, 600), `--color-warning` (#B45309)
- **Stats:** "4 subscriptions found" | "2 flagged for cancellation" — tabular numerals
- **Monthly waste chip:** `--color-warning` background, "₹1,850/mo wasted"
- **Annual projection:** "₹22,200/year" — tabular numerals, smaller, `--color-muted`
- **Color + text** (warning chip + "wasted" text, not color alone)
- **Skill ownership:** ui-ux-pro-max (color-semantic, number-tabular), frontend-design (no fabricated metrics — projection clearly labelled)

### 6. Supporting Evidence (detail panel)

- **Detail panel:** Collapsed by default; "Show cancellation guide"
- **Evidence items:** Subscription rows — service, amount, cycle, last charged, status (active / duplicate / unused)
- **Table:** Reserved for financial comparison — subscription comparison with expected vs actual
- **Cancellation guide:** Plain-language steps per provider (links to provider cancellation pages)
- **Progressive disclosure:** Detailed per-subscription data hidden until expanded
- **Skill ownership:** ui-ux-pro-max (data-table, progressive-disclosure), design-taste-frontend (evidence beside finding)

### 7. Actionable Next Steps

- **Primary per flagged subscription:** `.btn-primary` — "Cancel Spotify", "Cancel Gym" (specific, active)
- **Secondary:** `.btn-secondary` — "Set renewal reminders", `.btn-ghost` — "Export cancellation letters"
- **Max 3 visible actions; overflow in menu if more**
- **Destructive separation:** Cancel buttons use `--color-error` (#B91C1C) text, visually separated from primary actions, confirmation before destructive action
- **Undo window:** "Subscription cancelled. Undo" toast for 5 seconds after cancellation
- **Skill ownership:** frontend-design (specific labels, destructive emphasis), ui-ux-pro-max (destructive-emphasis, undo-support, confirmation-dialogs)

---

## Accessibility

- Finding color + text + icon (warning not color alone)
- Tabular numerals on all monetary values
- `aria-live="polite"` on status updates and cancellation confirmations
- Cancel buttons: `aria-label="Cancel [service name]"`, confirmation dialog before destructive action
- Toast: `aria-live="polite"`, auto-dismiss 3–5s, does not steal focus
- **Skill ownership:** web-design-guidelines (aria-live, toast-accessibility), ui-ux-pro-max (toast-accessibility, undo-support)

---

## Performance Hints

- Statement scans processed server-side; results streamed to client
- Skeleton placeholder during scan (>1s operation)
- Reserve space for async evidence table (CLS < 0.1)
- **Skill ownership:** vercel-react-best-practices (async-parallel, suspense-boundaries), web-design-guidelines (content-jumping, lazy-loading)

---

## Testability

- `data-testid` on: upload input, manual form fields, find-waste button, progress bar, finding amount, waste chip, each subscription row, cancel buttons
- ARIA: `aria-valuenow` on progress, `aria-live="polite"` on status/toast, `aria-expanded` on detail panel
- Focus order: inputs → find-waste → progress → finding → evidence → next steps
- Confirmation dialog: focus moves into modal on open, returns to opener on close, Escape closes
- **Skill ownership:** webapp-testing (deterministic states, dialog-focus, Playwright selectors)
