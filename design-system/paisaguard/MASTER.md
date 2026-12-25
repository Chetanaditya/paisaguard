# Design System Master File

> **LOGIC:** When building a specific page, first check `design-system/pages/[page-name].md`.
> If that file exists, its rules **override** this Master file.
> If not, strictly follow the rules below.

---

**Project:** PaisaGuard
**Generated:** 2026-12-25 18:40:22
**Category:** Consumer Financial Decision Intelligence Agent
**Positioning:** Consumer-facing agent that helps Indian consumers make smarter spending decisions
**Tagline:** Think before you spend.
**Design Dials:** Motion 3/10 (Restrained / Purposeful) | Density 4/10 (Spacious / Task-first)

---

## Global Rules

### Color Palette

| Role | Hex | CSS Variable | Contrast vs Background (#F6F7F2) | Contrast vs Surface (#FFFFFF) |
|------|-----|--------------|----------------------------------|-------------------------------|
| Background | `#F6F7F2` | `--color-background` | — | 1.08:1 |
| Surface | `#FFFFFF` | `--color-surface` | 1.08:1 | — |
| Primary | `#102D24` | `--color-primary` | 13.71:1 ✅ AAA | 14.76:1 ✅ AAA |
| On Primary | `#FFFFFF` | `--color-on-primary` | 13.71:1 ✅ AAA | 14.76:1 ✅ AAA |
| Success (Savings) | `#15803D` | `--color-success` | 4.66:1 ✅ AA | 5.02:1 ✅ AA |
| On Success | `#FFFFFF` | `--color-on-success` | 4.66:1 ✅ AA | 5.02:1 ✅ AA |
| Warning | `#B45309` | `--color-warning` | 4.66:1 ✅ AA | 5.02:1 ✅ AA |
| On Warning | `#FFFFFF` | `--color-on-warning` | 4.66:1 ✅ AA | 5.02:1 ✅ AA |
| Error | `#B91C1C` | `--color-error` | 6.01:1 ✅ AA | 6.47:1 ✅ AA |
| On Error | `#FFFFFF` | `--color-on-error` | 6.01:1 ✅ AA | 6.47:1 ✅ AA |
| Foreground (headings/body) | `#374151` | `--color-foreground` | 9.57:1 ✅ AAA | 10.31:1 ✅ AAA |
| Muted (secondary text) | `#4B5563` | `--color-muted` | 7.02:1 ✅ AAA | 7.56:1 ✅ AAA |
| Muted Light (placeholder/disabled) | `#9CA3AF` | `--color-muted-light` | 2.36:1 ⚠️ Large text / disabled only | 2.54:1 ⚠️ Large text / disabled only |
| Border (input, focus, component edges) | `#6B7280` | `--color-border` | 4.49:1 ✅ 3:1 UI | 4.83:1 ✅ 3:1 UI |
| Border (subtle divider, decorative only) | `#CBD5E1` | `--color-border-subtle` | 1.37:1 ⚠️ Decorative only, pair with shadow | 1.47:1 ⚠️ Decorative only |

**Color Notes:** Premium light mode default. Dark mode is a documented optional future enhancement — not implemented in this version. All semantic colors (success/warning/error) meet WCAG AA (4.5:1) for normal text on both background and surface. White text on all semantic colors meets AA. Border `#6B7280` meets WCAG 1.4.11 (3:1) against both background and surface for UI component boundaries.

### Typography

- **Heading Font:** IBM Plex Sans
- **Body Font:** IBM Plex Sans
- **Mood:** clear, trustworthy, calm, accessible, consumer-friendly, Indian-market appropriate
- **Google Fonts:** [IBM Plex Sans](https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@300;400;500;600;700&display=swap)

**CSS Import:**
```css
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@300;400;500;600;700&display=swap');
```

**Tabular Numerals:** All financial values (prices, savings amounts, EMIs, totals, transaction amounts) MUST use `font-variant-numeric: tabular-nums` to prevent layout shift when values change. Apply via `.tabular-nums` utility or directly on amount displays.

**Type Scale:**

| Role | Size | Weight | Usage |
|------|------|--------|-------|
| `--text-display` | 32px / 2rem | 600 | Landing hero heading |
| `--text-h1` | 24px / 1.5rem | 600 | Page headings |
| `--text-h2` | 20px / 1.25rem | 600 | Section headings |
| `--text-h3` | 18px / 1.125rem | 500 | Card headings, subsection labels |
| `--text-body` | 16px / 1rem | 400 | Body text, minimum readable size |
| `--text-body-md` | 15px / 0.9375rem | 400 | Supporting text, helper text |
| `--text-sm` | 14px / 0.875rem | 400 | Captions, labels |
| `--text-xs` | 13px / 0.8125rem | 400 | Fine print, timestamps |
| `--text-label` | 14px / 0.875rem | 500 | Form labels, navigation labels |

**Line Height:** 1.5–1.75 for body text. Headings 1.2–1.35.
**Max Line Length:** 60–75 characters (desktop), 35–60 characters (mobile).

### Spacing Variables

*Density: 4/10 — Spacious / Task-first*

| Token | Value | Usage |
|-------|-------|-------|
| `--space-xs` | `4px` / `0.25rem` | Tight gaps, icon spacing |
| `--space-sm` | `8px` / `0.5rem` | Icon gaps, inline spacing |
| `--space-md` | `12px` / `0.75rem` | Standard padding, form field gaps |
| `--space-lg` | `16px` / `1rem` | Section padding, card padding |
| `--space-xl` | `24px` / `1.5rem` | Large gaps, section margins |
| `--space-2xl` | `32px` / `2rem` | Hero padding, major section margins |
| `--space-3xl` | `48px` / `3rem` | Hero vertical padding, landmark spacing |

### Shadow Depths (Light Mode)

| Level | Value | Usage |
|-------|-------|-------|
| `--shadow-sm` | `0 1px 3px rgba(16, 45, 36, 0.08)` | Subtle card lift, input focus |
| `--shadow-md` | `0 4px 6px rgba(16, 45, 36, 0.10)` | Cards, detail panels |
| `--shadow-lg` | `0 10px 15px rgba(16, 45, 36, 0.12)` | Modals, drawers, overlays |

Shadows use the primary hue (`#102D24`) at low opacity for a unified light-mode elevation system — no neutral grays.

### Corner Radius

| Token | Value | Usage |
|-------|-------|-------|
| `--radius-sm` | `6px` | Inputs, buttons, small badges |
| `--radius-md` | `10px` | Cards, detail panels |
| `--radius-lg` | `16px` | Modals, drawers, hero cards |
| `--radius-full` | `9999px` | Avatars, pills, chips |

---

## Contrast Verification (WCAG 2.1 / 2.2)

Verified combinations before finalizing tokens:

| Foreground | Background | Ratio | Requirement | Status |
|------------|------------|-------|-------------|--------|
| `#102D24` (Primary) | `#F6F7F2` (Background) | 13.71:1 | 4.5:1 AA / 7:1 AAA | ✅ AAA |
| `#102D24` (Primary) | `#FFFFFF` (Surface) | 14.76:1 | 4.5:1 AA / 7:1 AAA | ✅ AAA |
| `#374151` (Foreground) | `#F6F7F2` (Background) | 9.57:1 | 4.5:1 AA | ✅ AAA |
| `#374151` (Foreground) | `#FFFFFF` (Surface) | 10.31:1 | 4.5:1 AA | ✅ AAA |
| `#4B5563` (Muted) | `#F6F7F2` (Background) | 7.02:1 | 4.5:1 AA | ✅ AAA |
| `#4B5563` (Muted) | `#FFFFFF` (Surface) | 7.56:1 | 4.5:1 AA | ✅ AAA |
| `#15803D` (Success) | `#F6F7F2` (Background) | 4.66:1 | 4.5:1 AA | ✅ AA |
| `#15803D` (Success) | `#FFFFFF` (Surface) | 5.02:1 | 4.5:1 AA | ✅ AA |
| `#B45309` (Warning) | `#F6F7F2` (Background) | 4.66:1 | 4.5:1 AA | ✅ AA |
| `#B45309` (Warning) | `#FFFFFF` (Surface) | 5.02:1 | 4.5:1 AA | ✅ AA |
| `#B91C1C` (Error) | `#F6F7F2` (Background) | 6.01:1 | 4.5:1 AA | ✅ AA |
| `#B91C1C` (Error) | `#FFFFFF` (Surface) | 6.47:1 | 4.5:1 AA | ✅ AA |
| `#FFFFFF` on `#102D24` | — | 14.76:1 | 4.5:1 AA | ✅ AAA |
| `#FFFFFF` on `#15803D` | — | 5.02:1 | 4.5:1 AA | ✅ AA |
| `#FFFFFF` on `#B45309` | — | 5.02:1 | 4.5:1 AA | ✅ AA |
| `#FFFFFF` on `#B91C1C` | — | 6.47:1 | 4.5:1 AA | ✅ AA |
| `#6B7280` (Border) | `#FFFFFF` (Surface) | 4.83:1 | 3:1 UI component | ✅ Pass |
| `#6B7280` (Border) | `#F6F7F2` (Background) | 4.49:1 | 3:1 UI component | ✅ Pass |

**Notes:**
- `#9CA3AF` (Muted Light) at 2.36:1 / 2.54:1 does NOT meet 4.5:1 for normal text. Restricted to placeholder text, disabled states, and large text (18px+ / 14px bold) only.
- `#CBD5E1` (Subtle Border) at 1.37:1 / 1.47:1 is decorative only. Never used as the sole boundary of an interactive component — always paired with `--shadow-sm` or a stronger border.
- Color is never used alone to convey meaning; every semantic state (success/warning/error) pairs color with an icon and/or text label.

---

## Component Specs

### Buttons

```css
/* Primary Button — filled, one primary action per screen */
.btn-primary {
  background: #102D24;
  color: #FFFFFF;
  border: none;
  padding: 12px 24px;
  border-radius: 10px;
  font-weight: 600;
  font-size: 16px;
  font-family: inherit;
  cursor: pointer;
  transition: opacity 150ms ease, transform 150ms ease;
}

.btn-primary:hover {
  opacity: 0.9;
}

.btn-primary:active {
  transform: scale(0.98);
}

.btn-primary:focus-visible {
  outline: 2px solid #102D24;
  outline-offset: 2px;
}

/* Secondary Button — outline, visually subordinate */
.btn-secondary {
  background: transparent;
  color: #102D24;
  border: 2px solid #6B7280;
  padding: 12px 24px;
  border-radius: 10px;
  font-weight: 600;
  font-size: 16px;
  font-family: inherit;
  cursor: pointer;
  transition: border-color 150ms ease, opacity 150ms ease;
}

.btn-secondary:hover {
  border-color: #102D24;
  background: rgba(16, 45, 36, 0.05);
}

/* Ghost Button — text-only, for tertiary actions */
.btn-ghost {
  background: transparent;
  color: #4B5563;
  border: none;
  padding: 8px 16px;
  border-radius: 6px;
  font-weight: 500;
  font-size: 14px;
  font-family: inherit;
  cursor: pointer;
  transition: background 150ms ease, color 150ms ease;
}

.btn-ghost:hover {
  background: #F6F7F2;
  color: #102D24;
}
```

**Button sizing:** Minimum touch target 44×44px (extend hit area beyond visual bounds if needed). One primary CTA per screen; secondary actions visually subordinate.

### Cards

```css
.card {
  background: #FFFFFF;
  border: 1px solid #6B7280;
  border-radius: 10px;
  padding: 24px;
  box-shadow: var(--shadow-sm);
  transition: box-shadow 150ms ease, border-color 150ms ease;
}

.card:hover {
  box-shadow: var(--shadow-md);
  border-color: #102D24;
}
```

Cards use white surface on light background with a visible border for separation — no heavy shadows or glow.

### Inputs

```css
.input {
  padding: 12px 16px;
  border: 1px solid #6B7280;
  border-radius: 10px;
  font-size: 16px;
  font-family: inherit;
  background: #FFFFFF;
  color: #374151;
  transition: border-color 150ms ease, box-shadow 150ms ease;
  min-height: 44px;
}

.input:focus {
  border-color: #102D24;
  outline: none;
  box-shadow: 0 0 0 3px rgba(16, 45, 36, 0.10);
}

.input:disabled {
  background: #F6F7F2;
  color: #9CA3AF;
  cursor: not-allowed;
}

.input::placeholder {
  color: #9CA3AF;
}
```

Inputs declare `type`, `inputmode`, `autocomplete`, and visible `<label>`. Placeholder ends with `…` and shows example pattern. Error state uses `--color-error` border with inline error text below field.

### Detail Panels (Source Evidence & Financial Explanations)

Detail panels surface supporting evidence and financial explanations via progressive disclosure. Default state: collapsed. Header shows a summary with a chevron; content expands inline.

```css
.detail-panel {
  background: #FFFFFF;
  border: 1px solid #6B7280;
  border-radius: 10px;
  overflow: hidden;
}

.detail-panel-header {
  padding: 16px 24px;
  font-weight: 600;
  font-size: 16px;
  color: #102D24;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.detail-panel-content {
  padding: 0 24px 24px;
  color: #374151;
  line-height: 1.6;
}

.detail-panel-content[hidden] {
  display: none;
}
```

Evidence items (receipts, statements, offer terms) render as compact row items with icon + label + value. Financial explanations use plain language, no jargon without a one-line definition.

### Tables (Financial Comparison & Transaction Analysis Only)

Reserved for financial comparison and transaction analysis — not for general layout.

```css
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

th {
  text-align: left;
  font-weight: 600;
  font-size: 13px;
  color: #4B5563;
  padding: 12px 16px;
  border-bottom: 2px solid #6B7280;
}

td {
  padding: 12px 16px;
  border-bottom: 1px solid #CBD5E1;
  color: #374151;
}

.amount {
  font-variant-numeric: tabular-nums;
  text-align: right;
  font-weight: 500;
}
```

Financial values use tabular numerals and right-alignment. Avoid tables for non-tabular content.

### Sidebar Navigation (Collapsible)

Collapsible sidebar retained where appropriate (application overview, savings dashboard). Sidebar toggles between expanded and icon-only states. Navigation items have both icon and text label (icon-only nav harms discoverability). Current location visually highlighted.

```css
.sidebar {
  background: #FFFFFF;
  border-right: 1px solid #6B7280;
  width: 260px;
  transition: width 200ms ease;
}

.sidebar.collapsed {
  width: 72px;
}

.nav-item {
  padding: 12px 16px;
  border-radius: 10px;
  color: #4B5563;
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 12px;
}

.nav-item.active {
  background: #F6F7F2;
  color: #102D24;
  font-weight: 600;
}
```

On mobile (below 768px), sidebar converts to a bottom sheet or drawer; primary navigation uses bottom tab bar (max 5 items) or top app bar.

### Progress / Analysis State Indicators

Used in customer journeys to show document submission → analysis progress → findings. States: idle, uploading, analyzing, complete, error. Progress bar uses `--color-primary` track with `--color-success` fill on completion. No animated spinners longer than 5 seconds without pause/stop controls.

### Empty States

Empty states show a helpful message and a primary action — never broken UI. Illustration optional; if used, one SVG only, no decorative clutter.

---

## Page Patterns

### Pattern: Task-First Customer Journey

**Conversion Strategy:** Consumer task completion — optimize for clarity, trust, and action rather than scan speed or data density.

**CTA Placement:** One clear primary action per page, positioned where the user's attention naturally lands after reading the finding.

**Section Order:**
1. Context / heading (what this journey is about)
2. Primary action (the one thing the user should do next)
3. Document submission (upload / enter details)
4. Analysis progress (status indicator, what's happening)
5. Financial findings (the result — savings, overcharge, waste identified)
6. Supporting evidence (source documents, terms, calculations)
7. Actionable next steps (what to do with the finding)

**Journey Structure (all three core journeys share this skeleton):**
- Primary Action → Document Submission → Analysis Progress → Financial Findings → Supporting Evidence → Actionable Next Steps

### Pattern: Landing Page

Marketing conversion. Hero with tagline + primary CTA. Three journey cards (Offer / Bill / Subscription Intelligence). Trust signals. No dashboard chrome, no KPI strips.

### Pattern: Application Overview

Entry point after onboarding. Shows active journeys, recent findings, and quick-entry buttons for the three journeys. Not a KPI dashboard — no metric strips at top.

---

## Motion

**Motion Dial: 3/10 — Restrained / Purposeful**

Motion is used only to show cause-effect relationships, never for decoration. One orchestrated moment per page maximum (e.g., a single reveal on load). All hover/active/expanded/collapsed transitions are smooth, not instant (150–300ms).

**Motion Tokens:**

| Token | Value | Usage |
|-------|-------|-------|
| `--dur-fast` | `150ms` | Hover, focus, micro-interactions |
| `--dur-base` | `250ms` | State changes, expand/collapse |
| `--dur-slow` | `400ms` | Page-level reveals, modal open |
| `--ease-out` | `cubic-bezier(0.25, 1, 0.5, 1)` | Deceleration when arriving |
| `--ease-linear` | `linear` | Constant-rate progress (loading, rotation) |

**Rules:**
- Animate `transform` and `opacity` only — never `width`, `height`, `top`, `left`.
- Honor `prefers-reduced-motion: reduce` — skip non-essential motion, render final state immediately.
- Animations are interruptible; user tap cancels in-progress animation.
- Exit animations shorter than enter (~60–70% of enter duration).
- Stagger list entrances by 30–50ms per item, max 5 items per stagger group.
- No `back.out` easing (overshoot reads as sloppy on informational UI).
- No hover transitions on every card; no fade-and-slide-up on each section (generic AI default).
- Motion that answers a person's action (opening, expanding, confirming) is welcome when it shows what changed.

---

## Experience Principles

1. **Consumer-first, not enterprise-dashboard-first.** Every screen is designed for a first-time Indian consumer, not a financial analyst.
2. **Immediately understandable.** A new user grasps the offer in three seconds; the primary action is obvious.
3. **Financial clarity over visual complexity.** No decorative components, no generic AI chatbot layouts, no fabricated financial metrics.
4. **Progressive disclosure.** Technical and financial details hidden behind detail panels until requested.
5. **Multilingual and voice-accessible.** Support Indian languages; voice input/output considered throughout.
6. **Distinctive brand identity.** Not mistaken for any other fintech or dashboard template.
7. **Mobile-first responsiveness.** Designed at 375px first, scaled to 1440px.
8. **No fabricated financial metrics.** All numbers tied to real evidence.
9. **No generic AI chatbot layouts.** Conversational elements, if any, are task-integrated, not a side widget.
10. **No excessive decorative components.** Every structural device encodes information.

---

## Anti-Patterns (Do NOT Use)

- ❌ Dark mode default (light mode is default; dark is optional future)
- ❌ OLED / deep black backgrounds
- ❌ KPI-first dashboard architecture (metric strips, status strips at top)
- ❌ Density above 5/10 (cramped spacing, small touch targets)
- ❌ Emojis as icons — use SVG icons (Heroicons, Lucide)
- ❌ Missing `cursor:pointer` on clickable elements
- ❌ Layout-shifting hovers (scale transforms that shift layout)
- ❌ Low contrast text — 4.5:1 minimum for normal text
- ❌ Instant state changes (0ms transitions)
- ❌ Invisible focus states
- ❌ Color-only meaning (every semantic state needs icon + text)
- ❌ Generic AI chatbot side widget
- ❌ Fabricated financial metrics
- ❌ `transition: all` — list properties explicitly
- ❌ `outline: none` without `:focus-visible` replacement
- ❌ `<div onClick>` — use `<button>` for actions, `<a>` for navigation
- ❌ Images without `alt` text (or `alt=""` if decorative)
- ❌ Auto-rotating carousels without pause controls
- ❌ Disabling zoom (`user-scalable=no`, `maximum-scale=1`)
- ❌ Numbered markers (01/02/03) unless content is a true sequence
- ❌ All-caps labels
- ❌ Accenting a single word in a headline
- ❌ Unnecessary typographic labels above content (eyebrows)
- ❌ Card trios, badges, glow, gradient washes as decoration
- ❌ Preset purple or neon accents
- ❌ Cream/tan "AI-generated" warm backgrounds

---

## Skill Responsibility Mapping

| Skill | Responsibility | Applied To |
|-------|---------------|------------|
| **design-taste-frontend** | Art direction, page structure, plain language, local responsive browser check | Page layouts, section ordering, hero structure, responsive wireframes (375/768/1024/1440), plain-language copy guidance |
| **frontend-design** | Distinctive visual identity, typography, layout, anti-templated choices | Color token decisions, type scale, layout concepts, avoidance of AI-generated defaults (no cream bg, no all-caps eyebrows, no card trios) |
| **ui-ux-pro-max** | Accessibility, interaction, responsive layout, typography, color, charts, animation | WCAG contrast verification, touch targets (44×44px), focus states, reduced motion, navigation patterns, tabular numerals, animation tokens |
| **vercel-react-best-practices** | Performance-conscious design guidance (font loading, lazy loading, bundle hints) | Font preload strategy (`font-display: swap`, preload critical weights), lazy-loading hints for below-fold images, reserved space for async content (CLS < 0.1) |
| **web-design-guidelines** | Web Interface Guidelines compliance audit | Semantic HTML, ARIA labels, form labels, skip links, heading hierarchy, image dimensions, `Intl.*` for currency/dates, URL state reflection, safe areas |
| **webapp-testing** | Testability design (deterministic states, ARIA, selectors) | Stable `data-testid` attributes, predictable ARIA roles, no content hidden behind fixed navs, keyboard-navigable focus order, Playwright-ready selectors |

---

## Pre-Delivery Checklist

Before delivering any UI code, verify:

- [ ] No emojis used as icons (use SVG: Heroicons/Lucide)
- [ ] All icons from consistent icon set (one stroke width, one corner radius)
- [ ] `cursor:pointer` on all clickable elements
- [ ] Hover states with smooth transitions (150–300ms), `transition: all` never used
- [ ] Light mode text contrast 4.5:1 minimum (normal), 3:1 (large text / UI components)
- [ ] Focus states visible (`:focus-visible`) for keyboard navigation
- [ ] `prefers-reduced-motion` respected — non-essential motion skipped
- [ ] Responsive breakpoints: 375px, 768px, 1024px, 1440px; mobile-first
- [ ] No content hidden behind fixed navbars / sticky headers
- [ ] No horizontal scroll on mobile
- [ ] Touch targets minimum 44×44px; 8px+ gap between targets
- [ ] Tabular numerals on all financial values (`font-variant-numeric: tabular-nums`)
- [ ] Semantic color never used alone — always paired with icon and/or text
- [ ] One primary CTA per screen; secondary actions visually subordinate
- [ ] Skip link to main content; heading hierarchy h1→h6 without skipping
- [ ] Images have `alt` text; decorative images `alt=""` with `aria-hidden="true"`
- [ ] Form inputs have visible `<label>`, correct `type`, `autocomplete`, `inputmode`
- [ ] Currency/numbers formatted with `Intl.NumberFormat`; dates with `Intl.DateTimeFormat`
- [ ] URL reflects state (filters, tabs, expanded panels in query params)
- [ ] `color-scheme: light` on `<html>`; `<meta name="theme-color">` matches background
- [ ] `font-display: swap` on Google Fonts; critical weights preloaded
- [ ] Below-fold images `loading="lazy"`; explicit width/height to prevent CLS
- [ ] Destructive actions require confirmation or undo window
- [ ] Empty states show message + action, never broken UI
- [ ] No fabricated financial metrics; all figures traceable to evidence
- [ ] No generic AI chatbot layout; no excessive decorative components
