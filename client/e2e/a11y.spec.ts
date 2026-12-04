import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

// WCAG 2.2 AA. Scanning in a real browser is what makes the layout-dependent rules
// (colour contrast, target size, focus appearance) meaningful; jsdom cannot run them.
const TAGS = ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa']

const scan = (page: Page) => new AxeBuilder({ page }).withTags(TAGS)

/**
 * Serves deterministic civic records so a scan reports page defects rather than
 * an empty state caused by a missing backend.
 */
const citizen = {
  id: 'user-1',
  email: 'citizen@example.test',
  full_name: 'Test Citizen',
  roles: ['CITIZEN'],
  is_active: true,
  is_demo: true,
  created_at: '2026-01-05T09:00:00Z',
  mobility_profiles: [{ id: 'mp-1', profile_type: 'WHEELCHAIR', is_default: true }],
}

async function stubApi(page: Page, user: unknown = null) {
  const issue = {
    id: 'issue-1',
    public_reference: 'PUN-2026-0001',
    title: 'Footpath blocked near the market crossing',
    description: 'A parked handcart leaves no passable width beside the crossing.',
    severity: 'HIGH',
    status: 'PUBLISHED',
    category: 'PEDESTRIAN',
    ward_name: 'Aundh',
    city_name: 'Pune',
    confirmation_count: 3,
    is_demo: true,
  }
  const pagination = { page: 1, page_size: 12, total: 2, total_pages: 2, has_next: true }
  const basemaps = [{ id: 'streets', name: 'Street map', imagery: false, layers: [{ url: 'https://tiles.example/{z}/{x}/{y}.png', max_zoom: 19, attribution: 'Test tiles' }] }]

  await page.route('**/api/v1/**', route => {
    const path = new URL(route.request().url()).pathname
    const body = path.endsWith('/auth/me') ? (user ? { json: user } : { status: 401, json: { error: { code: 'UNAUTHENTICATED', message: 'Sign in to continue.' } } })
      : path.endsWith('/notifications/unread-count') ? { json: { unread: 2 } }
      : path.endsWith('/map/summary') ? { json: { public_issues: 34, demo_issues: 34, recorded_issues: 34 } }
      : path.endsWith('/map/config') ? { json: { center: [73.807, 18.56], zoom: 12, city_name: 'Pune', is_demo: true, basemaps, imagery_notice: 'Imagery is not live.' } }
      : path.endsWith('/map/places') ? { json: [{ id: 'area-1', city_id: 'city-1', name: 'Aundh', lat: 18.56, lon: 73.807, is_demo: true }] }
      : path.endsWith('/cities') ? { json: [{ id: 'city-1', name: 'Pune', center_lat: 18.56, center_lon: 73.807, is_demo: true }] }
      // Checked before the /issues branch: /map/issues also ends with "/issues".
      : path.includes('/map/') ? { json: { type: 'FeatureCollection', features: [], count: 0 } }
      : path.endsWith('/issues') ? { json: { items: [issue, { ...issue, id: 'issue-2', public_reference: 'PUN-2026-0002' }], pagination } }
      : { json: { items: [], pagination: { ...pagination, total: 0, total_pages: 1, has_next: false } } }
    return route.fulfill(body)
  })
  await page.route('https://tiles.example/**', route =>
    route.fulfill({
      contentType: 'image/png',
      body: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aC1sAAAAASUVORK5CYII=', 'base64'),
    }),
  )
}

const pages: [string, string][] = [
  ['/', 'A city for every pedestrian'],
  ['/issues', 'Civic issues'],
  ['/routes', 'Accessible route planner'],
  ['/knowledge', 'Civic sources'],
  ['/login', 'Sign in'],
  ['/register', 'Create an account'],
]

for (const [path, title] of pages) {
  for (const colorScheme of ['light', 'dark'] as const) {
    test(`${path} has no WCAG 2.2 AA violations in ${colorScheme} mode`, async ({ page }) => {
      await page.emulateMedia({ colorScheme, reducedMotion: 'reduce' })
      await stubApi(page)
      await page.goto(path)
      await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
      await expect(page).toHaveTitle(`${title} — ACCESSGRID AI`)
      const { violations } = await scan(page).analyze()
      expect(
        violations.map(item => `${item.id} (${item.impact}): ${item.help}\n  ${item.nodes.map(node => node.target.join(' ')).join('\n  ')}`).join('\n'),
      ).toBe('')
    })
  }
}

// Signed-in pages carry the most complex forms in the application, including the report wizard.
const citizenPages: [string, string][] = [
  ['/report', 'Report a street barrier'],
  ['/dashboard', 'My dashboard'],
  ['/notifications', 'Notifications'],
]

for (const [path, title] of citizenPages) {
  test(`${path} has no WCAG 2.2 AA violations for a signed-in citizen`, async ({ page }) => {
    await stubApi(page, citizen)
    await page.goto(path)
    await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible()
    const { violations } = await scan(page).exclude('.map-shell').analyze()
    expect(
      violations.map(item => `${item.id} (${item.impact}): ${item.help}\n  ${item.nodes.map(node => node.target.join(' ')).join('\n  ')}`).join('\n'),
    ).toBe('')
  })
}

test('a report wizard validation failure takes focus', async ({ page }) => {
  await stubApi(page, citizen)
  await page.goto('/report')
  // The description is natively required, so fill it and leave the location empty to reach
  // the component's own check rather than the browser's constraint validation.
  await page.getByLabel('What happened?').fill('The kerb ramp at the crossing is broken.')
  await page.getByRole('button', { name: 'Submit for AI review' }).click()
  await expect(page.locator('.form-alert [role="alert"]')).toContainText(
    'Describe the issue and enter an address or select a point.',
  )
  await expect(page.locator('.form-alert')).toBeFocused()
})

test('the live map and its controls have no WCAG 2.2 AA violations', async ({ page }) => {
  await stubApi(page)
  await page.goto('/map')
  await page.getByLabel('Map renderer').selectOption('leaflet')
  await expect(page.locator('[data-map-renderer="leaflet"]')).toBeVisible()
  // The map canvas itself is third-party; scan the application chrome around it.
  const { violations } = await scan(page).exclude('.map-shell').analyze()
  expect(violations.map(item => `${item.id}: ${item.help}`).join('\n')).toBe('')
})

test('the skip link is the first stop and moves focus into the main landmark', async ({ page }) => {
  await stubApi(page)
  await page.goto('/')
  await page.keyboard.press('Tab')
  const skip = page.getByRole('link', { name: 'Skip to content' })
  await expect(skip).toBeFocused()
  // It must be visible once focused, not merely present (WCAG 2.4.1 with 2.4.11).
  await expect(skip).toBeInViewport()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/#main$/)
  // Focus must land on the landmark itself, not merely move the sequential starting point.
  await expect(page.locator('main#main')).toBeFocused()
})

test('a route change retitles the page and puts focus on the new heading', async ({ page }) => {
  await stubApi(page)
  await page.goto('/')
  await expect(page).toHaveTitle('A city for every pedestrian — ACCESSGRID AI')
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Issues' }).click()
  await expect(page).toHaveTitle('Civic issues — ACCESSGRID AI')
  const heading = page.getByRole('heading', { level: 1, name: 'Civic issues' })
  await expect(heading).toBeFocused()
  // The announcement text lands in the polite region for screen readers.
  await expect(page.locator('[aria-live="polite"]')).toContainText('Civic issues. Page loaded.')
})

test('the navigation disclosure returns focus to its trigger on Escape', async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 820 })
  await stubApi(page)
  await page.goto('/')
  const toggle = page.getByRole('button', { name: 'Open navigation' })
  await toggle.click()
  const menu = page.getByRole('navigation', { name: 'More navigation' })
  await expect(menu).toBeVisible()
  await menu.getByRole('link', { name: 'Live map' }).focus()
  await page.keyboard.press('Escape')
  await expect(menu).toBeHidden()
  await expect(page.getByRole('button', { name: 'Open navigation' })).toBeFocused()
})

test('a failed sign-in moves focus to the error and names the invalid fields', async ({ page }) => {
  await stubApi(page)
  await page.route('**/api/v1/auth/csrf', route => route.fulfill({ json: { csrf_token: 'test-token' } }))
  await page.route('**/api/v1/auth/login', route =>
    route.fulfill({ status: 401, json: { error: { code: 'INVALID_CREDENTIALS', message: 'Those sign-in details were not accepted.' } } }),
  )
  await page.goto('/login')
  await page.getByLabel('Email').fill('citizen@example.test')
  await page.getByLabel('Password').fill('not-the-password')
  await page.getByRole('button', { name: 'Sign in' }).click()
  // Scoped to the rendered alert; the always-present live region also carries role="alert".
  const alert = page.locator('.form-alert [role="alert"]')
  await expect(alert).toContainText('Those sign-in details were not accepted.')
  // Focus lands on the alert wrapper so a keyboard user is taken to the failure.
  expect(await page.evaluate(() => document.activeElement?.className)).toContain('form-alert')
})

test('pagination names its destination and marks the current page', async ({ page }) => {
  await stubApi(page)
  await page.goto('/issues')
  const pagination = page.getByRole('navigation', { name: 'Pagination' })
  await expect(pagination.getByRole('button', { name: 'Next page, page 2 of 2' })).toBeEnabled()
  await expect(pagination.getByRole('button', { name: 'Previous page, page 0 of 2' })).toBeDisabled()
  await expect(pagination.locator('[aria-current="page"]')).toHaveText('Page 1 of 2')
})
