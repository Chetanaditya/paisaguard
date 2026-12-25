# Page Design Specification — Landing

> Overrides: `design-system/paisaguard/MASTER.md`
> Page: Landing
> Status: Draft for human approval

---

## Purpose

Marketing entry point for PaisaGuard. Communicates the tagline ("Think before you spend.") and the three core customer journeys in three seconds. Conversion goal: user selects a journey and begins document submission.

**Not a dashboard.** No KPI strips, no metric cards, no data tables. Marketing conversion, not internal workflow.

---

## Layout

### Desktop (1440px)

```
+------------------------------------------------------------------+
|  [Logo]                                    [Get Started]  [Sign] |
|                                                                  |
|  Think before you spend.                                         |
|  PaisaGuard helps Indian consumers make smarter spending         |
|  decisions — compare offers, verify bills, cancel waste.         |
|                                                                  |
|  [Start Comparing]   [Start Verifying]   [Start Eliminating]     |
|                                                                  |
|  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐              |
|  │ Offer       │  │ Bill        │  │ Subscription  │              |
|  │ Intelligence│  │ Intelligence│  │ Intelligence  │              |
|  │ Compare     │  │ Verify      │  │ Eliminate     │              |
|  │ before      │  │ before      │  │ recurring     │              |
|  │ buying.     │  │ paying.     │  │ waste.        │              |
|  └─────────────┘  └─────────────┘  └─────────────┘              |
|                                                                  |
|  Trust signals: RBI-compliant data handling, 256-bit encryption, |
|  no data sold to third parties                                   |
+------------------------------------------------------------------+
```

### Mobile (375px)

Single column. Hero heading + tagline. One primary CTA button full-width. Three journey cards stacked vertically. Scroll to trust signals.

---

## Section Specifications

### 1. Hero (above the fold)

- **Background:** `--color-background` (#F6F7F2)
- **Max width:** 800px, centered
- **Heading:** `--text-display` (32px, 600), `--color-foreground` (#374151), line-height 1.25, `text-wrap: balance`
- **Tagline:** "Think before you spend." — positioned as a subheading, `--text-h2` (20px, 600), `--color-primary` (#102D24)
- **Body:** `--text-body` (16px, 400), `--color-muted` (#4B5563), max 60 chars per line
- **Primary CTA:** `.btn-primary`, full-width on mobile, `--color-primary` fill. Label: "Start Saving" (specific, active voice).
- **Secondary CTA:** `.btn-secondary`, outline. Label: "How It Works".
- **Motion:** Single orchestrated reveal on load — hero content fades up (opacity + translateY 8px, 400ms). No stagger on cards. Respects `prefers-reduced-motion`.
- **Skill ownership:** frontend-design (hero composition, typography as structure), design-taste-frontend (plain language opening, one subject dominates)

### 2. Three Journey Cards

- **Card:** `.card` variant, white surface, 1px border `#6B7280`, `--shadow-sm`, `--radius-md`
- **Padding:** `--space-lg` (16px) — reduced from 24px for density 4/10
- **Card heading:** `--text-h3` (18px, 600), `--color-foreground`
- **Card body:** `--text-sm` (14px, 400), `--color-muted`, one sentence each
- **Card action:** `.btn-ghost`, label matches journey verb ("Compare Offers", "Verify Bill", "Eliminate Subscriptions")
- **Layout:** 3-column grid on desktop (gap `--space-xl`), 1-column stacked on mobile
- **No icons** inside cards (avoid decorative icon-only elements); if icons used, they must have `aria-hidden="true"` and adjacent visible text
- **Skill ownership:** ui-ux-pro-max (card elevation, touch targets, state clarity), frontend-design (no card trios unless justified — here justified as three distinct journeys)

### 3. Trust Signals

- **Typography:** `--text-xs` (13px, 400), `--color-muted-light` (#9CA3AF) — large text only, acceptable at this size due to contrast exemption for small UI text paired with icons
- **Content:** "RBI-compliant data handling · 256-bit encryption · Your data is never sold"
- **Layout:** Single row, centered, thin divider lines between items
- **Skill ownership:** web-design-guidelines (no color-only meaning, text labels present)

### 4. Navigation

- **Header:** `--color-surface` background, 1px `--color-border` bottom, height 64px
- **Logo:** Wordmark only (IBM Plex Sans, 20px, 600, `--color-primary`), `aria-label="PaisaGuard home"`
- **Right:** "Get Started" (`.btn-primary`), "Sign in" (`.btn-ghost`)
- **Mobile:** Hamburger menu reveals drawer; logo + CTA remain visible
- **Skill ownership:** web-design-guidelines (skip link, heading hierarchy, `<a>` for navigation), ui-ux-pro-max (navigation patterns, active state)

---

## Copy Principles

- Active voice, sentence case, second person
- "You save ₹X" not "Savings of ₹X achieved"
- No jargon without one-line definition (EMI, APR, churn rate)
- No fabricated numbers; placeholder figures marked as illustrative
- Numerals for counts ("3 journeys" not "three journeys")

---

## Accessibility

- Skip link to main content (first focusable element)
- H1 is the tagline or hero heading; no heading level skipped
- Buttons use `<button>`; links use `<a>`
- All interactive elements keyboard-navigable, visible `:focus-visible`
- `prefers-reduced-motion` reduces hero reveal to instant final state
- `lang="en"` with `Accept-Language` / `navigator.languages` detection for multilingual support
- **Skill ownership:** web-design-guidelines (full WIG compliance), ui-ux-pro-max (accessibility CRITICAL rules)

---

## Performance Hints (design-level)

- Google Fonts: preload IBM Plex Sans wght@400,600; `font-display: swap`
- No above-the-fold images unless they carry essential information (then `fetchpriority="high"`, explicit width/height)
- Below-fold content `loading="lazy"`
- Reserve space for async content (CLS < 0.1)
- **Skill ownership:** vercel-react-best-practices (font-loading, image-optimization, critical-CSS), web-design-guidelines (image dimensions, lazy loading)

---

## Testability (design-level)

- Stable `data-testid` on: hero CTA, each journey card action, trust signal items
- Predictable ARIA roles: `role="button"` on CTA buttons, `aria-label` on icon buttons
- Focus order: logo → primary CTA → secondary CTA → journey cards (DOM order = visual order)
- **Skill ownership:** webapp-testing (deterministic states, Playwright-ready selectors, no content hidden behind fixed nav)
