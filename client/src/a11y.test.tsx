import { readFileSync } from 'node:fs'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import axe, { type Result } from 'axe-core'
import { afterEach, describe, expect, it } from 'vitest'
import { ConfirmHost, Field, Form, Pagination, confirmAction } from './ui'
import { LiveRegionHost, RouteAnnouncer, documentTitle, focusableWithin, routeTitle } from './a11y'
import { contrastRatio, mix, parseHex, readMixTokens, readTokens, type Rgb } from './contrast'

afterEach(cleanup)

/**
 * jsdom has no layout engine, so the rules that need geometry (contrast, target size,
 * scrollable regions) cannot run here. The stylesheet test below covers contrast
 * arithmetically and e2e/a11y.spec.ts runs the full rule set in a real browser.
 */
const layoutDependent = ['color-contrast', 'target-size', 'scrollable-region-focusable']

async function violations(container: HTMLElement) {
  const run = await axe.run(container, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
    rules: Object.fromEntries(layoutDependent.map(id => [id, { enabled: false }])),
  })
  return run.violations
}

const describeViolations = (found: Result[]) =>
  found.map(item => `${item.id}: ${item.help} (${item.nodes.length} node(s))`).join('\n')

describe('automated rule checks', () => {
  it('finds no violations in a form with help text and a field error', async () => {
    const { container } = render(
      <Form
        submit="Save corrections"
        onSubmit={() => {}}
        fields={[
          { name: 'title', label: 'Title', required: true },
          { name: 'description', label: 'Description', type: 'textarea', required: true, error: 'Describe what you observed.' },
          { name: 'severity', label: 'Severity', options: [{ value: 'HIGH', label: 'High' }], help: 'Choose the closest match.' },
        ]}
      />,
    )
    const found = await violations(container)
    expect(describeViolations(found)).toBe('')
  })

  it('finds no violations in the confirmation dialog', async () => {
    const { container } = render(<ConfirmHost />)
    confirmAction('Send the reviewed report to moderation?', () => {})
    await screen.findByRole('dialog')
    const found = await violations(container)
    expect(describeViolations(found)).toBe('')
  })

  it('finds no violations in pagination', async () => {
    const { container } = render(
      <MemoryRouter>
        <Pagination value={{ page: 2, page_size: 12, total: 40, total_pages: 4, has_next: true }} />
      </MemoryRouter>,
    )
    const found = await violations(container)
    expect(describeViolations(found)).toBe('')
  })
})

describe('field error association', () => {
  it('marks the control invalid and names the error through aria-describedby', () => {
    render(<Field spec={{ name: 'note', label: 'Reason for withdrawal', required: true, error: 'Enter a reason.', help: 'Visible to moderators.' }} />)
    const input = screen.getByRole('textbox', { name: 'Reason for withdrawal' })
    expect(input).toHaveAttribute('aria-invalid', 'true')
    const described = (input.getAttribute('aria-describedby') || '').split(' ')
    expect(described).toHaveLength(2)
    expect(described.map(id => document.getElementById(id)?.textContent)).toEqual([
      'Visible to moderators.',
      'Enter a reason.',
    ])
  })

  it('keeps the required marker out of the accessible name', () => {
    render(<Field spec={{ name: 'email', label: 'Email', type: 'email', required: true }} />)
    // The visual asterisk must not leak into the name; the required state carries the meaning.
    expect(screen.getByRole('textbox', { name: 'Email' })).toBeRequired()
  })
})

describe('form submission failures', () => {
  it('moves focus to the alert so the failure is not announced off-screen', async () => {
    const { rerender } = render(<Form submit="Sign in" onSubmit={() => {}} fields={[{ name: 'email', label: 'Email' }]} />)
    rerender(<Form submit="Sign in" onSubmit={() => {}} error={new Error('Check the information you entered.')} fields={[{ name: 'email', label: 'Email' }]} />)
    const alert = await screen.findByRole('alert')
    await waitFor(() => expect(document.activeElement).toBe(alert.parentElement))
  })
})

describe('dialog focus management', () => {
  it('takes focus, confines Tab, closes on Escape and restores the trigger', async () => {
    render(
      <>
        <button type="button" onClick={() => confirmAction('Withdraw this report?', () => {})}>Withdraw report</button>
        <ConfirmHost />
      </>,
    )
    const trigger = screen.getByRole('button', { name: 'Withdraw report' })
    trigger.focus()
    fireEvent.click(trigger)

    const dialog = await screen.findByRole('dialog')
    const cancel = screen.getByRole('button', { name: 'Cancel' })
    const confirm = screen.getByRole('button', { name: 'Confirm' })
    expect(document.activeElement).toBe(cancel)
    expect(focusableWithin(dialog)).toEqual([cancel, confirm])

    // Tab from the last control wraps to the first instead of escaping to the page behind.
    confirm.focus()
    fireEvent.keyDown(document, { key: 'Tab' })
    expect(document.activeElement).toBe(cancel)
    // Shift+Tab from the first control wraps to the last.
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    expect(document.activeElement).toBe(confirm)

    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(document.activeElement).toBe(trigger)
  })
})

describe('route titles and announcements', () => {
  it('names every route, including nested records and unknown paths', () => {
    expect(routeTitle('/')).toBe('A city for every pedestrian')
    expect(routeTitle('/map')).toBe('Live civic map')
    // The longer authority path must not be swallowed by the /authority prefix.
    expect(routeTitle('/authority/optimization')).toBe('Repair planning')
    expect(routeTitle('/authority/issues/abc-123')).toBe('Authority issue record')
    expect(routeTitle('/issues/abc-123')).toBe('Issue record')
    expect(routeTitle('/issues/')).toBe('Civic issues')
    expect(routeTitle('/no-such-page')).toBe('Page not found')
    expect(documentTitle('/map')).toBe('Live civic map — ACCESSGRID AI')
  })

  // The announcement and focus move on a real navigation are covered in e2e/a11y.spec.ts;
  // remounting the router here resets the first-render guard, so this asserts the title only.
  it('sets the document title from the route', async () => {
    const { rerender } = render(
      <>
        <LiveRegionHost />
        <MemoryRouter initialEntries={['/map']}><RouteAnnouncer /></MemoryRouter>
      </>,
    )
    expect(document.title).toBe('Live civic map — ACCESSGRID AI')

    // A second router at a different route stands in for a navigation.
    rerender(
      <>
        <LiveRegionHost />
        <main><h1>Civic issues</h1></main>
        <MemoryRouter initialEntries={['/issues']}><RouteAnnouncer /></MemoryRouter>
      </>,
    )
    await waitFor(() => expect(document.title).toBe('Civic issues — ACCESSGRID AI'))
  })

  it('announces a message again when the same text repeats', async () => {
    const { announce } = await import('./a11y')
    render(<LiveRegionHost />)
    const polite = document.querySelector('[aria-live="polite"]')!
    announce('Page 2 of 4.')
    await waitFor(() => expect(polite.textContent).toBe('Page 2 of 4.'))
    const firstNode = polite.firstElementChild
    announce('Page 2 of 4.')
    // A re-keyed child forces assistive technology to speak the repeated text.
    await waitFor(() => expect(polite.firstElementChild).not.toBe(firstNode))
  })
})

describe('pagination announcements', () => {
  it('announces the destination page when the page changes', async () => {
    render(
      <MemoryRouter>
        <LiveRegionHost />
        <Pagination value={{ page: 2, page_size: 12, total: 40, total_pages: 4, has_next: true }} />
      </MemoryRouter>,
    )
    fireEvent.click(screen.getByRole('button', { name: 'Next page, page 3 of 4' }))
    await waitFor(() => expect(document.querySelector('[aria-live="polite"]')?.textContent).toBe('Page 3 of 4.'))
  })
})

describe('stylesheet contrast', () => {
  // Vitest runs from the package root, so read the stylesheet it actually ships.
  const css = readFileSync('src/styles.css', 'utf8')
  const light = readTokens(css, ':root')
  const dark = { ...light, ...readTokens(css, ':root[data-theme=dark]') }

  // --line, --wash and --control are color-mix over --teal/--paper, so they recompute per theme.
  // The mix percentages come from the stylesheet too, so lowering one fails this test.
  const mixes = readMixTokens(css, ':root')
  const resolve = (tokens: Record<string, string>) => {
    const palette: Record<string, Rgb> = Object.fromEntries(
      Object.entries(tokens).map(([name, hex]) => [name, parseHex(hex)]),
    )
    for (const [name, { from, percent, to }] of Object.entries(mixes)) {
      palette[name] = mix(palette[from], percent, palette[to])
    }
    return palette
  }

  // [token, background, minimum ratio]. 4.5 for body text, 3 for large text and control borders.
  const pairs: [string, string, number][] = [
    ['ink', 'paper', 4.5],
    ['sub', 'paper', 4.5],
    ['sub', 'surface', 4.5],
    ['sub', 'wash', 4.5],
    ['teal', 'paper', 4.5],
    ['teal', 'surface', 4.5],
    ['teal', 'wash', 4.5],
    ['accent-text', 'paper', 3],
    ['danger', 'paper', 4.5],
    ['danger', 'surface', 4.5],
    // WCAG 1.4.11: a border that identifies a form control needs 3:1 against its backdrop.
    ['control', 'paper', 3],
    ['control', 'surface', 3],
    // The focus indicator must also stand out from every surface it lands on.
    ['teal', 'paper', 3],
    ['teal', 'surface', 3],
  ]

  for (const [theme, tokens] of [['light', light], ['dark', dark]] as const) {
    const palette = resolve(tokens)
    for (const [foreground, background, minimum] of pairs) {
      it(`${theme}: --${foreground} on --${background} meets ${minimum}:1`, () => {
        const ratio = contrastRatio(palette[foreground], palette[background])
        expect(ratio, `${ratio.toFixed(2)}:1`).toBeGreaterThanOrEqual(minimum)
      })
    }
  }

  it('reads the palette and its mixes from the stylesheet rather than a copy', () => {
    expect(light.paper).toMatch(/^#[0-9a-f]{6}$/i)
    expect(dark.paper).not.toBe(light.paper)
    // The control border and the panel divider are separate tokens on purpose: only the
    // control boundary has to meet 3:1, and conflating them is what caused the failure.
    expect(mixes.control).toMatchObject({ from: 'teal', to: 'paper' })
    expect(mixes.line.percent).toBeLessThan(mixes.control.percent)
  })
})

describe('badge tone text', () => {
  it('never relies on colour alone to convey a status', async () => {
    const { Badge } = await import('./ui')
    render(<><Badge value="CRITICAL" /><Badge value="RESOLVED" /></>)
    // Each tone carries a readable label, so colour is reinforcement rather than the message.
    expect(screen.getByText('Critical')).toBeVisible()
    expect(screen.getByText('Resolved')).toBeVisible()
  })
})
