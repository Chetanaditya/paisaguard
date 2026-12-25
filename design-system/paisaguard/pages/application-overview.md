# Page Design Specification — Application Overview

> Overrides: `design-system/paisaguard/MASTER.md`
> Page: Application Overview
> Status: Draft for human approval

---

## Purpose

Entry point after onboarding/authentication. Shows the user's active journeys, recent findings, and quick-entry buttons for the three core journeys. Not a KPI dashboard — no metric strips, no status strips at the top.

**Not:** Sidebar + Filterable Data Table + Detail Panel (the old app-shell pattern).
**Is:** Task-first overview with journey cards and quick actions.

---

## Layout

### Desktop (≥1024px)

```
+------------------------------------------------------------------+
|  [Logo]              [Overview] [Findings] [Settings] [Profile]  |
|                                                                  |
|  Welcome back, [Name].                                           |
|  You have 2 active reviews and ₹4,200 identified savings.        |
|                                                                  |
|  [Start a new review]  [View all findings]                       |
|                                                                  |
|  ┌ Active Reviews ┐  ┌ Quick Start ┐                             |
|  │                │  │             │                             |
|  │ Offer Review   │  │ ┌───────┐   │                             |
|  │ · Flipkart     │  │ │Offer  │   │                             |
|  │ · Analysis...  │  │ │Intel  │   │                             |
|  │ [View finding] │  │ └───────┘   │                             |
|  │                │  │ ┌───────┐   │                             |
|  │ Bill Review    │  │ │ Bill  │   │                             |
|  │ · Analysis...  │  │ │Intel  │   │                             |
|  │ [View finding] │  │ └───────┘   │                             |
|  └────────────────┘  │ ┌───────┐   │                             |
|                      │ │ Subs  │   │                             |
|                      │ │ Intel │   │                             |
|                      │ └───────┘   │                             |
|                      └─────────────┘                             |
+------------------------------------------------------------------+
```

### Mobile (375px–768px)

- Sidebar collapses to bottom tab bar (max 5 items) or top app bar with drawer
- Active Reviews and Quick Start stack vertically
- Journey cards full-width, stacked
- "Start a new review" as a floating action or prominent button at top of list

---

## Section Specifications

### 1. Header / App Shell

- **Background:** `--color-surface` (#FFFFFF), 1px `--color-border` (#6B7280) bottom
- **Height:** 64px
- **Left:** Logo wordmark, `aria-label="PaisaGuard home"`
- **Center (desktop only):** Navigation tabs — Overview (active), Findings, Settings
- **Right:** Profile avatar (`--radius-full`, 36×36px), notification bell (icon button, `aria-label="Notifications"`)
- **Mobile:** Top app bar with navigation icon (hamburger) opening drawer; profile in drawer
- **Skill ownership:** ui-ux-pro-max (navigation patterns, bottom-nav-limit, nav-label-icon, nav-state-active), web-design-guidelines (skip link, `<a>` for navigation)

### 2. Welcome + Context Summary

- **Background:** `--color-background` (#F6F7F2), full-width band
- **Padding:** `--space-xl` (24px) vertical, `--space-lg` (16px) horizontal
- **Greeting:** "Welcome back, [Name]." — `--text-h3` (18px, 600), `--color-foreground`
- **Context line:** "You have 2 active reviews and ₹4,200 identified savings this month." — `--text-body` (16px, 400), `--color-muted` (#4B5563)
- **Financial value:** `font-variant-numeric: tabular-nums` on ₹4,200
- **No KPI strip.** Context is a single sentence, not a row of metric cards.
- **Skill ownership:** frontend-design (typography as structure, no unnecessary labels), ui-ux-pro-max (number-tabular, line-length-control)

### 3. Primary Actions

- **Two buttons side by side (desktop), stacked (mobile):**
  - `.btn-primary`: "Start a new review" — opens journey selector
  - `.btn-secondary`: "View all findings" — opens findings list
- **Gap:** `--space-md` (12px)
- **Skill ownership:** frontend-design (specific button labels, active voice)

### 4. Active Reviews (task list)

- **Card:** `.card`, white surface, 1px border, `--shadow-sm`
- **Each review item:**
  - Journey type badge (Offer / Bill / Subscription) — text label only, no color-only meaning
  - Merchant / biller name: `--text-body` (16px, 500), `--color-foreground`
  - Status: "Analysis complete" / "Awaiting document" / "In progress" — `--text-sm` (14px, 400), `--color-muted`
  - Action: `.btn-ghost`, "View finding" or "Upload document"
- **Empty state:** "No active reviews. Start a new review above." + primary action button
- **Skill ownership:** design-taste-frontend (plain language, one question per card), ui-ux-pro-max (empty states, progressive disclosure)

### 5. Quick Start (journey entry points)

- **Three journey shortcut cards:**
  - Offer Intelligence — "Compare before buying"
  - Bill Intelligence — "Verify before paying"
  - Subscription Intelligence — "Eliminate recurring waste"
- **Each:** icon + heading + one-line description + `.btn-ghost` action
- **Icons:** SVG from consistent set, `aria-hidden="true"` if decorative (adjacent text already labels)
- **Skill ownership:** design-taste-frontend (group the words, one subject per card), ui-ux-pro-max (icon-context, state-clarity)

---

## Navigation Behavior

- **Desktop:** Persistent sidebar or top nav; current location visually highlighted (`--color-primary` text, `--color-background` pill background)
- **Mobile:** Bottom tab bar max 5 items (Overview, Findings, Subscriptions, Bills, Profile); each item has icon + text label
- **Back behavior:** Predictable; preserves scroll position and filter state
- **Deep linking:** All key screens reachable via URL; filters and tabs reflected in query params
- **Skill ownership:** web-design-guidelines (URL reflects state, deep linking), ui-ux-pro-max (back-behavior, deep-linking, state-preservation)

---

## Accessibility

- Heading hierarchy: H1 (page title) → H2 (section headings) → H3 (card headings)
- Skip link to main content
- All buttons `<button>`, all navigation `<a>`
- Focus order matches visual order
- Active state in nav uses color + weight + background (not color alone)
- `aria-label` on icon-only buttons (notification bell, menu)
- **Skill ownership:** web-design-guidelines (WIG accessibility rules), ui-ux-pro-max (focus-states, keyboard-nav, color-not-only)

---

## Performance Hints

- Below-fold content (Active Reviews card) `loading="lazy"` if images present
- Fonts preloaded (shared with landing)
- No layout reads in render path; flex/grid over JS measurement
- **Skill ownership:** vercel-react-best-practices (lazy-loading, reduce-reflows), web-design-guidelines (image dimensions, performance)

---

## Testability

- `data-testid` on: journey-type badges, status labels, "View finding" buttons, quick-start cards
- ARIA roles predictable: `role="button"` on action buttons, `aria-expanded` on collapsible sections
- Keyboard focus returns to initiating control after modal/drawer close
- No content hidden behind fixed navbar; `scroll-margin-top` on heading anchors
- **Skill ownership:** webapp-testing (deterministic states, Playwright selectors, focus-not-obscured)
