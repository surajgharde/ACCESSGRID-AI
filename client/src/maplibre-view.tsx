import { useEffect, useRef, useState } from 'react'
import * as maplibre from 'maplibre-gl'
import type { GeoJSONSource } from 'maplibre-gl'
import mapWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import 'maplibre-gl/dist/maplibre-gl.css'
import { emptyGeo, featureLabel, sources, lineColors, type RendererProps } from './map-data'

maplibre.setWorkerUrl(mapWorkerUrl)
const severityExpression: maplibre.ExpressionSpecification = ['match', ['get', 'severity'], 'CRITICAL', '#b63850', 'HIGH', '#bd501d', 'MEDIUM', '#b66f14', 'LOW', '#246d56', '#526670']
const reducedMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches

export default function VectorMap(props: RendererProps) {
  const holder = useRef<HTMLDivElement>(null)
  const map = useRef<maplibre.Map | null>(null)
  const latest = useRef(props); latest.current = props
  const [ready, setReady] = useState(false)
  const [tileError, setTileError] = useState(false)
  const baseIds = useRef<string[]>([])
  useEffect(() => {
    if (!holder.current) return
    let instance: maplibre.Map
    try {
      instance = new maplibre.Map({ container: holder.current, center: latest.current.initial.center, zoom: latest.current.initial.zoom, attributionControl: { compact: true }, style: { version: 8, sources: {}, layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#e5ede4' } }] } })
    } catch { latest.current.onUnavailable(); return }
    map.current = instance
    instance.addControl(new maplibre.NavigationControl(), 'top-right')
    instance.addControl(new maplibre.ScaleControl({ unit: 'metric' }), 'bottom-left')
    instance.getCanvas().setAttribute('aria-label', 'Interactive civic map. Use arrow keys to pan and plus or minus to zoom.')
    const bounds = () => {
      const b = instance.getBounds(); const center = instance.getCenter()
      latest.current.onBoundsChange?.([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(n => n.toFixed(5)).join(','), Math.max(0, Math.min(22, Math.round(instance.getZoom()))))
      latest.current.onViewChange({ center: [center.lng, center.lat], zoom: instance.getZoom() })
    }
    instance.on('moveend', bounds)
    instance.on('error', event => { if ('sourceId' in event && typeof event.sourceId === 'string' && event.sourceId.startsWith('basemap-')) setTileError(true) })
    instance.on('load', () => {
      for (const name of sources) instance.addSource(name, { type: 'geojson', data: latest.current[name] || emptyGeo, ...(name === 'issues' && props.cluster !== false ? { cluster: true, clusterMaxZoom: 16, clusterRadius: 38 } : {}) })
      instance.addLayer({ id: 'infrastructure', type: 'line', source: 'infrastructure', paint: { 'line-color': ['match', ['get', 'condition'], 'GOOD', '#258566', 'FAIR', '#ae701e', 'POOR', '#b54c33', 'IMPASSABLE', '#a1344d', '#666c76'], 'line-width': 4, 'line-opacity': .85 } })
      for (const name of ['baseline', 'alternative', 'recommended'] as const) instance.addLayer({ id: name, type: 'line', source: name, layout: { 'line-join': 'round', 'line-cap': 'round' }, paint: { 'line-color': lineColors[name], 'line-width': 5, ...(name === 'baseline' ? { 'line-dasharray': [2, 2] } : {}) } })
      instance.addLayer({ id: 'destinations', type: 'circle', source: 'destinations', paint: { 'circle-radius': 6, 'circle-color': '#356c85', 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } })
      instance.addLayer({ id: 'clusters', type: 'circle', source: 'issues', filter: ['any', ['has', 'point_count'], ['==', ['get', 'cluster'], true]], paint: { 'circle-radius': 18, 'circle-color': '#286e64', 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } })
      instance.addLayer({ id: 'issues', type: 'circle', source: 'issues', filter: ['all', ['!', ['has', 'point_count']], ['!=', ['get', 'cluster'], true]], paint: { 'circle-radius': 8, 'circle-color': severityExpression, 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } })
      instance.addLayer({ id: 'points', type: 'circle', source: 'points', paint: { 'circle-radius': 8, 'circle-color': '#173c3c', 'circle-stroke-color': '#fff', 'circle-stroke-width': 2 } })
      const popup = new maplibre.Popup({ closeButton: true, maxWidth: '270px' })
      instance.on('click', event => {
        const feature = instance.queryRenderedFeatures(event.point, { layers: ['clusters', 'issues', 'destinations'] })[0]
        if (feature?.layer.id === 'clusters' && feature.geometry.type === 'Point') {
          const center: [number, number] = [feature.geometry.coordinates[0], feature.geometry.coordinates[1]]
          const zoomTo = (zoom: number) => instance.easeTo({ center, zoom, duration: reducedMotion() ? 0 : 350 })
          if (props.cluster !== false && typeof feature.properties.cluster_id === 'number') void (instance.getSource('issues') as GeoJSONSource).getClusterExpansionZoom(feature.properties.cluster_id).then(zoomTo).catch(() => zoomTo(instance.getZoom() + 2))
          else zoomTo(instance.getZoom() + 2)
          return
        }
        if (feature && feature.geometry.type === 'Point') {
          const node = document.createElement('p'); node.textContent = featureLabel(feature.properties)
          popup.setLngLat([feature.geometry.coordinates[0], feature.geometry.coordinates[1]]).setDOMContent(node).addTo(instance)
          if (feature.layer.id === 'issues') latest.current.onIssueSelect?.(String(feature.properties.id || feature.properties.issue_id || feature.id))
          return
        }
        latest.current.onMapClick?.({ lat: event.lngLat.lat, lon: event.lngLat.lng })
      })
      for (const layer of ['issues', 'clusters', 'destinations']) {
        instance.on('mouseenter', layer, () => { instance.getCanvas().style.cursor = 'pointer' })
        instance.on('mouseleave', layer, () => { instance.getCanvas().style.cursor = '' })
      }
      bounds(); setReady(true)
    })
    const resize = new ResizeObserver(() => instance.resize()); resize.observe(holder.current)
    return () => { resize.disconnect(); instance.remove(); map.current = null; baseIds.current = []; setReady(false) }
  }, [props.cluster])
  useEffect(() => {
    const instance = map.current
    if (!ready || !instance) return
    for (const id of baseIds.current) { if (instance.getLayer(id)) instance.removeLayer(id); if (instance.getSource(id)) instance.removeSource(id) }
    baseIds.current = []
    props.basemap.layers.forEach((layer, index) => {
      const id = `basemap-${index}`
      instance.addSource(id, { type: 'raster', tiles: [layer.url], tileSize: 256, maxzoom: layer.max_zoom, attribution: layer.attribution })
      instance.addLayer({ id, type: 'raster', source: id }, 'infrastructure'); baseIds.current.push(id)
    })
    setTileError(false)
  }, [ready, props.basemap])
  useEffect(() => { if (ready) for (const name of sources) (map.current?.getSource(name) as GeoJSONSource | undefined)?.setData(props[name] || emptyGeo) }, [ready, props.issues, props.destinations, props.infrastructure, props.recommended, props.baseline, props.alternative, props.points])
  useEffect(() => { if (ready) map.current?.easeTo({ pitch: props.tilted ? 50 : 0, duration: reducedMotion() ? 0 : 350 }) }, [ready, props.tilted])
  useEffect(() => { if (ready && props.focus) map.current?.easeTo({ center: [props.focus.lon, props.focus.lat], zoom: 15, duration: reducedMotion() ? 0 : 400 }) }, [ready, props.focus])
  useEffect(() => { if (!ready || !props.fitRoute?.length) return; const bounds = new maplibre.LngLatBounds(); for (const point of props.fitRoute) bounds.extend(point); map.current?.fitBounds(bounds, { padding: 48, maxZoom: 16, duration: reducedMotion() ? 0 : 450 }) }, [ready, props.fitRoute])
  return <><div ref={holder} className="map-surface" data-map-renderer="maplibre" />{tileError && <div className="map-failure" role="status">Some tiles could not load. Try another map view; your report markers remain available.</div>}</>
}
