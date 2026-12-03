import { expect, test } from '@playwright/test'

test('API map layers, neighbourhoods and DEMO filtering work in Leaflet', async ({ page }) => {
  if (!process.env.LIVE_MAP_TEST) {
    await page.route('**/api/v1/**', route => {
      const url = new URL(route.request().url())
      const point = { type: 'Feature', geometry: { type: 'Point', coordinates: [73.807, 18.56] }, properties: { id: 'demo-issue', title: 'DEMO Aundh footpath', is_demo: true, severity: 'HIGH' } }
      const layers = ['streets', 'satellite', 'hybrid'].map(id => ({ id, name: id, imagery: id !== 'streets', layers: [{ url: 'https://tiles.example/World_Imagery/{z}/{x}/{y}.png', max_zoom: 19, attribution: 'Test imagery' }, ...(id === 'hybrid' ? [{ url: 'https://tiles.example/World_Boundaries_and_Places/{z}/{x}/{y}.png', max_zoom: 19, attribution: 'Test labels' }] : [])] }))
      const json = url.pathname.endsWith('/map/config') ? { center: [73.807, 18.56], zoom: 12, city_name: 'Pune DEMO', is_demo: true, basemaps: layers, imagery_notice: 'Satellite imagery may be old; it is not live.' }
        : url.pathname.endsWith('/map/places') ? [{ id: 'area', city_id: 'city', name: 'Aundh — DEMO area', lat: 18.56, lon: 73.807, is_demo: true }]
        : url.pathname.endsWith('/cities') ? []
        : url.pathname.endsWith('/map/issues') ? { type: 'FeatureCollection', features: url.searchParams.get('include_demo') === 'false' ? [] : [point], count: url.searchParams.get('include_demo') === 'false' ? 0 : 1 }
        : { type: 'FeatureCollection', features: [], count: 0 }
      return route.fulfill({ json })
    })
    await page.route('https://tiles.example/**', route => route.fulfill({ contentType: 'image/png', body: Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aC1sAAAAASUVORK5CYII=', 'base64') }))
  }
  await page.goto('/map')
  await page.getByLabel('Map renderer').selectOption('leaflet')
  await expect(page.locator('[data-map-renderer="leaflet"]')).toBeVisible()
  expect((await page.locator('[data-map-renderer="leaflet"]').boundingBox())?.height).toBeGreaterThan(250)
  await expect(page.getByLabel('Go to neighbourhood').locator('option')).not.toHaveCount(1)
  await page.getByLabel('Go to neighbourhood').selectOption({ label: 'Aundh' })
  await expect(page.getByText('This workspace includes fictional records', { exact: false })).toBeVisible()
  await expect(page.locator('.leaflet-overlay-pane path').first()).toBeVisible()
  await page.getByLabel('Map view', { exact: true }).selectOption('satellite')
  await expect(page.getByText('Satellite imagery may be old;', { exact: false })).toBeVisible()
  await expect(page.locator('.leaflet-tile-pane img').first()).toHaveAttribute('src', /World_Imagery/)
  await page.getByLabel('Map view', { exact: true }).selectOption('hybrid')
  await expect(page.locator('.leaflet-tile-pane img[src*="World_Boundaries_and_Places"]').first()).toBeAttached()
  await expect(page.locator('.leaflet-overlay-pane path').first()).toBeVisible()
  const filtered = page.waitForResponse(response => response.url().includes('/map/issues?') && response.url().includes('include_demo=false'))
  await page.getByLabel('Include all records').uncheck()
  expect((await (await filtered).json()).features.every((feature: { properties: { is_demo: boolean } }) => !feature.properties.is_demo)).toBe(true)
  await expect(page.getByText('DEMO DATA', { exact: true })).not.toBeVisible()
})
