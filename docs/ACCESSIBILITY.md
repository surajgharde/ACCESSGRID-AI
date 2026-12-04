# Accessibility

ACCESSGRID AI exists to document barriers that stop people moving through a city. A platform that does
that while being unusable with a keyboard or a screen reader would contradict its own purpose. This
document records what the canonical client (`client/`) does for accessibility, how it is tested, and
what is **not** covered.

Target: **WCAG 2.2 Level AA** for the canonical client.

> This is a conformance *target supported by automated checks*, not a certified audit. No third-party
> accessibility audit and no assistive-technology user testing have been performed. See
> [Not covered](#not-covered).

## What the client does

### Structure and naming

- Every route renders exactly one `<main id="main">` and one `<h1>`.
- The page title is derived from the route in `src/a11y.tsx` and matches the visible `<h1>`, so the
  browser tab and the heading agree (WCAG 2.4.2). A single-page application that never updates
  `document.title` leaves every route sharing one title; the route map prevents that.
- Landmarks: `header`, `nav` (named `Main navigation` / `More navigation` / `Pagination`), `main`,
  `aside` (named), `footer`.
- A `Skip to content` link is the first focusable element and becomes visible on focus.
- Status values are always rendered as text in addition to colour, so colour is reinforcement and
  never the message itself (WCAG 1.4.1). The map legend pairs each colour swatch with its label and
  hides the swatch from assistive technology.

### Keyboard and focus

- `useFocusTrap` (`src/a11y.tsx`) backs the confirmation dialog: it takes focus on open, confines
  <kbd>Tab</kbd> and <kbd>Shift</kbd>+<kbd>Tab</kbd> to the dialog, closes on <kbd>Escape</kbd> and
  restores focus to the element that opened it (WCAG 2.1.2, 2.4.3).
- `useFocusReturn` returns focus to the navigation toggle when the mobile disclosure closes, instead
  of dropping focus on `<body>`.
- On a route change, focus moves to the new `<h1>` rather than staying where the previous page left
  it. The heading is made focusable only for this purpose and shows no focus ring on programmatic
  focus.
- A form submission failure moves focus to the error alert, so a keyboard user is taken to the
  problem rather than being left on a submit button with the reason rendered elsewhere (WCAG 3.3.1).
- `:focus-visible` is styled globally with a 2px indicator at ≥3:1 against every surface it lands on.

### Announcements

`LiveRegionHost` mounts one polite region and one assertive region near the application root.
`announce(message)` writes to them. Messages are re-keyed, so repeating identical text is still
spoken rather than silently deduplicated by the live-region cache.

Announced today:

| Event | Message |
| --- | --- |
| Route change | `<Page title>. Page loaded.` |
| Report wizard stage change | `Step N of 3. <stage>.` |
| Live-map result count change | `<n> reports in the current view.` |
| Pagination | `Page <n> of <total>.` |

Asynchronous regions also carry native semantics: loading uses `role="status"`, failures use
`role="alert"`.

### Forms

- Every control has a `<label for>`; the required asterisk is `aria-hidden` and the required state is
  carried by the native `required` attribute, so the accessible name stays clean.
- `FieldSpec.error` sets `aria-invalid` and links the message through `aria-describedby`, chained
  after help text when both are present (WCAG 1.3.1, 3.3.1).
- Login and registration carry `autocomplete` (`email`, `current-password`, `new-password`, `name`),
  so password managers work and WCAG 3.3.8 is satisfied without a cognitive test.
- Radio and checkbox groups are wrapped in `fieldset`/`legend`.

### Colour and contrast

The palette lives in `src/styles.css` and is the single source of truth. Two findings were fixed:

| Token | Before | After | Criterion |
| --- | --- | --- | --- |
| Form-control borders | `--line` at 1.26:1 (light) / 1.49:1 (dark) | `--control` at 3.08:1 / 5.38:1 | 1.4.11 Non-text Contrast |
| Heading period | `--accent` at 2.29:1 on paper | `--accent-text` at 4.70:1 | 1.4.3 Contrast (Minimum) |

`--line` is retained for decorative panel dividers, which 1.4.11 exempts. Only boundaries that
identify a control were moved to `--control`.

### Motion and preferences

`prefers-reduced-motion: reduce` disables the animated hero grid, the spinner rotation and all
transitions (WCAG 2.3.3). The theme follows `prefers-color-scheme` and can be overridden; both light
and dark palettes are tested for contrast.

## How it is tested

Two layers, because neither alone is sufficient.

### 1. Unit layer — `client/src/a11y.test.tsx`

```bash
cd client && pnpm test
```

- `axe-core` runs the `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa` and `wcag22aa` rule sets over the
  rendered form, dialog and pagination components.
- The dialog test asserts the full focus contract: initial focus, both <kbd>Tab</kbd> wrap
  directions, <kbd>Escape</kbd>, and focus restoration to the trigger.
- The route-title test covers nested record paths and the unknown-path fallback.
- The stylesheet test parses `src/styles.css` — both the hex tokens and the `color-mix()`
  percentages — and asserts each documented pair against its threshold. Lowering `--control` from
  70% or darkening a surface fails the suite.

jsdom has no layout engine, so `color-contrast`, `target-size` and `scrollable-region-focusable` are
disabled there and covered by the browser layer instead.

### 2. Browser layer — `client/e2e/a11y.spec.ts`

```bash
cd client && npx playwright install chromium && pnpm test:e2e
```

- `@axe-core/playwright` scans home, issues, routes, knowledge, login and register **in both light
  and dark mode**; the report wizard, dashboard and notifications with a stubbed citizen session;
  and the live map with the third-party map canvas excluded.
- Keyboard journeys: the skip link, route retitling with focus on the new heading, the navigation
  disclosure returning focus on <kbd>Escape</kbd>, a failed sign-in moving focus to the alert, and a
  report-wizard validation failure taking focus.
- Pagination naming and `aria-current`.

27 browser tests run in total, 22 of them accessibility checks.

Both layers run in `.github/workflows/ci.yml` through the existing `pnpm test` and `pnpm test:e2e`
steps; no separate job is needed.

## Not covered

Stated plainly, in keeping with the honesty rules in [AGENTS.md](../AGENTS.md):

- **No third-party audit and no assistive-technology user testing.** Nothing here has been verified
  with a real screen reader, switch device or magnifier by a person who relies on one.
- **Automated rules catch a minority of real barriers.** A clean axe run is not conformance. Reading
  order, link purpose, error-message usefulness and label clarity still need human review.
- **The map canvas is third-party.** MapLibre GL and Leaflet provide their own keyboard handling,
  which has not been audited here. Markers are not individually focusable; the equivalent keyboard
  path is the issue list beside the map on `/map`, and the route planner accepts typed coordinates in
  addition to map clicks. WCAG 2.5.7 (Dragging Movements) is addressed for panning by the
  `Fit markers`, `City centre` and `My location` buttons, not by an audit of the canvas itself.
- **The municipal and admin workspaces are not scanned.** `/authority`,
  `/authority/issues/:id`, `/authority/optimization`, `/analytics` and `/admin` need an officer or
  admin session and are not covered by an axe scan. They use the same `Form`, `Field`, `RecordView`
  and `ConfirmHost` primitives, which are covered, but their own page markup is unverified.
- **The alternate `frontend/` directory and the Expo shell are out of scope.** Only `client/` has
  been worked on and tested.
- **The UI is English-only.** The report *language* field accepts Marathi and Hindi, but no interface
  strings are localised and `<html lang>` is fixed to `en`. A Marathi-speaking screen-reader user
  gets English interface text read by an English voice. This is a known gap, not a solved problem.
- **No accessibility statement page** is published in the application itself.
- **Government and AI honesty rules are unchanged.** Nothing here makes an accessibility claim about
  a physical street. The platform still cannot certify that a route is safe or passable; see
  [AGENTS.md](../AGENTS.md).

## Adding to the client

1. One `<main id="main">` and one `<h1>` per route, and add the route to the title map in
   `src/a11y.tsx`.
2. Pass `error` on a `FieldSpec` rather than rendering a loose error paragraph.
3. For a new region that swaps its contents asynchronously, call `announce()` on the change and
   consider `focusHeading()` if the swap replaces the whole panel.
4. For a new colour, add the pair to the table in `a11y.test.tsx` rather than checking it by eye.
5. Run `pnpm test` and `pnpm test:e2e` before claiming the change is done.
