# Page Design Specification — Bill Intelligence

> Overrides: `design-system/paisaguard/MASTER.md`
> Page: Bill Intelligence
> Status: Draft for human approval

---

## Purpose

Journey 2: Verify before paying. User submits a bill (utility, telecom, DTH, credit card statement) and receives a financial finding: is this bill correct, or are there overcharges, duplicate charges, or plan mismatches?

**Journey skeleton:** Primary Action → Document Submission → Analysis Progress → Financial Findings → Supporting Evidence → Actionable Next Steps

---

## Layout

### Desktop (1440px)

```
+------------------------------------------------------------------+
|  [Logo]              [Overview] [Findings] [Settings] [Profile]  |
|                                                                  |
|  Bill Intelligence                                               |
|  Verify before you pay.                                          |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Primary action:                                          │   |
|  │  [Upload bill PDF or photo]  [Verify bill]                │   |
|  │  Helper: Electricity, broadband, mobile, credit card      │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  What we're checking                                      │   |
|  │  · Billing period matches usage                           │   |
|  │  · Duplicate or pending charges                           │   |
|  │  · Plan rate vs charged rate                              │   |
|  │  · Late fees and surcharges                               │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Analysis: Complete                                       │   |
|  │  [●●●●●●●●●●] 100%                                        │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Finding: ₹320 overcharged this month                      │   |
|  │  Billed: ₹1,420  |  Should be: ₹1,100                      │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Evidence                                                  │   |
|  │  · July electricity bill (page 2)                          │   |
|  │  · Tariff plan PDF                                         │   |
|  │  [▼] Show line-item breakdown                              │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Next steps                                                │   |
|  │  [Raise dispute with provider]  [Download complaint letter]│   |
|  │  [Schedule follow-up reminder]                             │   |
|  └────────────────────────────────────────────────────────────┘   |
+------------------------------------------------------------------+
```

### Mobile (375px–768px)

Single column, stacked journey cards. Upload area full-width. Finding card takes prominence. Next steps as stacked full-width buttons.

---

## Section Specifications

### 1. Page Header

- **Heading:** "Bill Intelligence" — `--text-h1` (24px, 600)
- **Subheading:** "Verify before you pay." — `--text-body` (16px, 400), `--color-muted`

### 2. Primary Action

- **Input:** File upload (PDF, image) for bill document
- **Label:** "Upload your bill" — visible `<label>`
- **Accept:** `.pdf`, `image/*`
- **Max file size:** 10MB (helper text)
- **Primary CTA:** `.btn-primary`, "Verify bill" — disabled until file selected
- **Error state:** Inline error below field if invalid file type or size
- **Submit button stays enabled until request starts; spinner during request** (no pre-disabled submit)
- **Skill ownership:** web-design-guidelines (submit button behavior, file inputs), ui-ux-pro-max (loading-buttons, submit-not-pre-disabled)

### 3. What We're Checking

- **Card:** 4 bullet items, plain language
- **Items:** Billing period vs usage · Duplicate charges · Plan rate vs charged · Late fees & surcharges
- **Skill ownership:** frontend-design (plain language), design-taste-frontend (plain language opening)

### 4. Analysis Progress

- **State:** "Verifying…" with progress bar; "Complete" with result
- **Progress bar:** `--color-success` fill; respects `prefers-reduced-motion`
- **No autoplay motion >5 seconds** without pause/stop/hide controls
- **Skill ownership:** ui-ux-pro-max (loading states, animation-optional)

### 5. Financial Finding

- **Headline:** "₹320 overcharged this month" — `--text-h2` (20px, 600), `--color-warning` (#B45309) for overcharge, `--color-success` for correct bill
- **Comparison:** Billed ₹1,420 vs Should be ₹1,100 — tabular numerals, right-aligned
- **Overcharge chip:** `--color-warning` background, `--color-on-warning` text, "Overcharged ₹320"
- **Correct bill variant:** `--color-success` background, "Bill verified — no overcharges"
- **Color + text + icon** (warning triangle + "Overcharged" text)
- **Skill ownership:** ui-ux-pro-max (color-semantic, color-not-only, number-tabular), frontend-design (financial clarity)

### 6. Supporting Evidence (detail panel)

- **Detail panel:** Collapsed by default
- **Evidence:** Bill page references, tariff plan excerpts, line-item breakdown table
- **Table:** Reserved for financial comparison — line items with expected vs charged amounts
- **Progressive disclosure:** Technical details hidden until expanded
- **Skill ownership:** ui-ux-pro-max (progressive-disclosure, data-table), design-taste-frontend (evidence beside finding)

### 7. Actionable Next Steps

- **Primary:** `.btn-primary` — "Raise dispute with provider"
- **Secondary:** `.btn-secondary` — "Download complaint letter", `.btn-ghost` — "Schedule follow-up reminder"
- **Max 3 actions**
- **Skill ownership:** frontend-design (specific button labels, active voice: "Raise dispute" not "Submit")

---

## Accessibility

- Finding color + text + icon (warning not color alone)
- Tabular numerals on all monetary values
- `aria-live="polite"` on status updates
- File input has visible label, correct `accept`, `autocomplete` off for non-auth
- Error messages state cause + fix ("Invalid file type. Upload PDF or image.")
- **Skill ownership:** web-design-guidelines (aria-live, form labels, input types), ui-ux-pro-max (error-clarity, error-recovery)

---

## Performance Hints

- Bill PDF/images `loading="lazy"` if rendered below fold
- Skeleton placeholder during analysis (>1s operation)
- Reserve space for async content (CLS < 0.1)
- **Skill ownership:** vercel-react-best-practices (progressive-loading), web-design-guidelines (image dimensions, lazy-load-below-fold)

---

## Testability

- `data-testid` on: file input, verify button, progress bar, finding amount, overcharge chip, evidence toggle, dispute button
- ARIA: `aria-valuenow` on progress, `aria-expanded` on evidence panel, `aria-live="polite"` on status
- Focus order: file input → verify button → progress → finding → evidence → next steps
- **Skill ownership:** webapp-testing (deterministic states, Playwright selectors)
