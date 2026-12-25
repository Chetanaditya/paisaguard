# Page Design Specification — Offer Intelligence

> Overrides: `design-system/paisaguard/MASTER.md`
> Page: Offer Intelligence
> Status: Draft for human approval

---

## Purpose

Journey 1: Compare before buying. User submits an offer (product page link, screenshot, or deal details) and receives a financial finding: is this offer genuinely good, or are there better alternatives/hidden costs?

**Journey skeleton:** Primary Action → Document Submission → Analysis Progress → Financial Findings → Supporting Evidence → Actionable Next Steps

---

## Layout

### Desktop (1440px)

```
+------------------------------------------------------------------+
|  [Logo]              [Overview] [Findings] [Settings] [Profile]  |
|                                                                  |
|  Offer Intelligence                                              |
|  Compare before you buy.                                         |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Primary action:                                          │   |
|  │  [Paste offer link or upload screenshot]  [Compare]       │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  What we're checking                                      │   |
|  │  · Listed price vs market price                           │   |
|  │  · Hidden fees (shipping, handling, GST)                  │   |
|  │  · EMI total cost vs upfront cost                         │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Analysis: Complete                                       │   |
|  │  [●●●●●●●●●●] 100%                                        │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Finding: You could save ₹1,450 on this offer              │   |
|  │  Market average: ₹8,550  |  This offer: ₹10,000            │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Evidence                                                  │   |
|  │  · Flipkart listing (cached)                               │   |
|  │  · Amazon comparison (cached)                              │   |
|  │  [▼] Show calculation details                              │   |
|  └────────────────────────────────────────────────────────────┘   |
|                                                                  |
|  ┌────────────────────────────────────────────────────────────┐   |
|  │  Next steps                                                │   |
|  │  [Buy from Amazon]  [Set price alert]  [Share comparison]  │   |
|  └────────────────────────────────────────────────────────────┘   |
+------------------------------------------------------------------+
```

### Mobile (375px–768px)

Single column. Each journey section is a full-width card, stacked vertically. Primary action button full-width. Analysis progress bar full-width. Findings card prominent. Next steps as stacked buttons or horizontal scroll if >3.

---

## Section Specifications

### 1. Page Header

- **Heading:** "Offer Intelligence" — `--text-h1` (24px, 600), `--color-foreground`
- **Subheading:** "Compare before you buy." — `--text-body` (16px, 400), `--color-muted`
- **Breadcrumb:** Home > Offer Intelligence (optional, for deep-link orientation)
- **Skill ownership:** frontend-design (no eyebrow labels, no all-caps), web-design-guidelines (heading hierarchy, breadcrumb for 3+ levels)

### 2. Primary Action

- **One primary CTA:** `.btn-primary`, label "Compare this offer"
- **Input:** Text field for offer link, OR file upload for screenshot
- **Label:** Visible `<label>`, "Offer link or screenshot"
- **Helper text:** "Paste a product page link or upload a screenshot of the offer."
- **Input type:** `url` for link field, `accept="image/*"` for upload
- **Layout:** Input + button side by side on desktop, stacked on mobile
- **Error state:** Inline error below field, `aria-describedby` connecting error to input
- **Skill ownership:** web-design-guidelines (form labels, input types, inline validation, error placement), ui-ux-pro-max (forms & feedback)

### 3. What We're Checking (pre-submission transparency)

- **Card:** 3-4 bullet items, plain language
- **Each item:** Icon (SVG, `aria-hidden="true"`) + text label
- **Items:** Listed price vs market price · Hidden fees · EMI total cost · Return policy
- **No fabricated metrics.** These are categories checked, not results.
- **Skill ownership:** frontend-design (plain language, no jargon without definition), design-taste-frontend (one question the image should answer — "what are you checking?")

### 4. Analysis Progress

- **State indicator:** "Analysis complete" / "Analyzing…" / "Awaiting document"
- **Progress bar:** Track `--color-primary` at 10% opacity, fill `--color-success`
- **Fill:** 100% on complete; animated fill on analysis (respects `prefers-reduced-motion`)
- **No spinner longer than 5 seconds** without pause/stop
- **Skill ownership:** ui-ux-pro-max (loading states, animation-optional, progress feedback), web-design-guidelines (honor prefers-reduced-motion)

### 5. Financial Finding (primary result)

- **Card:** Prominent, white surface, 1px border, `--shadow-md`
- **Headline:** "You could save ₹1,450 on this offer" — `--text-h2` (20px, 600), `--color-success` (#15803D)
- **Comparison:** Market average ₹8,550 vs This offer ₹10,000 — tabular numerals, right-aligned
- **Savings chip:** `--color-success` background, `--color-on-success` text, "Save ₹1,450 (14%)"
- **Color never alone:** Green chip + "Save" text + downward arrow icon
- **Skill ownership:** ui-ux-pro-max (color-semantic, color-not-only, number-tabular), frontend-design (financial clarity over visual complexity)

### 6. Supporting Evidence (detail panel, collapsed by default)

- **Detail panel:** Collapsed by default; header "Show sources & calculation"
- **Evidence items:** Cached listing URLs, screenshots, terms excerpt
- **Calculation:** "₹10,000 − ₹8,550 = ₹1,450 savings" — plain language, tabular numerals
- **Progressive disclosure:** User must expand to see technical details
- **Skill ownership:** ui-ux-pro-max (progressive-disclosure), design-taste-frontend (put evidence beside the finding)

### 7. Actionable Next Steps

- **Primary action:** `.btn-primary` — "Buy from Amazon" (specific, active)
- **Secondary actions:** `.btn-secondary` / `.btn-ghost` — "Set price alert", "Share comparison", "Save for later"
- **Max 3 actions.** No button overflow.
- **Destructive separation:** If "Discard" exists, visually separated from primary actions
- **Skill ownership:** frontend-design (specific button labels), ui-ux-pro-max (primary-action, destructive-nav-separation)

---

## Accessibility

- Finding uses color + text + icon (not color alone)
- Tabular numerals on all monetary values
- `aria-live="polite"` on analysis status updates
- Focus moves to finding card when analysis completes
- Error messages include fix + next step ("Enter a valid URL" + example)
- **Skill ownership:** web-design-guidelines (aria-live, inline validation, error clarity), ui-ux-pro-max (focus-management, error-recovery)

---

## Performance Hints

- Cached listing screenshots `loading="lazy"` if below fold
- Analysis results streamed; skeleton placeholder during load (>1s operation)
- Reserve space for async finding card (CLS < 0.1)
- **Skill ownership:** vercel-react-best-practices (progressive-loading, suspense-boundaries), web-design-guidelines (image dimensions, loading states)

---

## Testability

- `data-testid` on: offer input, compare button, progress bar, finding amount, savings chip, evidence panel toggle, next-step buttons
- ARIA: `aria-valuenow` on progress bar, `aria-expanded` on evidence panel, `aria-live="polite"` on status
- Keyboard: Tab order input → button → progress → finding → evidence → next steps
- **Skill ownership:** webapp-testing (deterministic states, Playwright-ready selectors)
