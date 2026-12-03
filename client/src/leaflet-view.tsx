import { useEffect, useRef, useState } from 'react'
import * as L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { emptyGeo, featureLabel, lineColors, severityColors, sources, type RendererProps } from './map-data'

export default function FlatMap(props: RendererProps) {
  const holder = useRef<HTMLDivElement>(null)
  const map = useRef<L.Map | null>(null)
  const latest = useRef(props); latest.current = props
  const [ready, setReady] = useState(false)
  const [tileError, setTileError] = useState(false)
  useEffect(() => {
    if (!holder.current) return
    const initial = latest.current.initial
    const instance = L.map(holder.current, { center: [initial.center[1], initial.center[0]], zoom: initial.zoom, zoomControl: false })
    map.current = instance
    L.control.zoom({ position: 'topright' }).addTo(instance)
    L.control.scale({ imperial: false }).addTo(instance)
    const bounds = () => {
      const b = instance.getBounds(); const center = instance.getCenter()
      latest.current.onBoundsChange?.([b.getWest(), b.getSouth(), b.getEast(), b.getNorth()].map(n => n.toFixed(5)).join(','), Math.max(0, Math.min(22, Math.round(instance.getZoom()))))
      latest.current.onViewChange({ center: [center.lng, center.lat], zoom: instance.getZoom() })
    }
    instance.on('moveend', bounds)
    instance.on('click', (event: L.LeafletMouseEvent) => latest.current.onMapClick?.({ lat: event.latlng.lat, lon: event.latlng.lng }))
    bounds(); setReady(true)
    const resize = new ResizeObserver(() => instance.invalidateSize()); resize.observe(holder.current)
    return () => { resize.disconnect(); instance.remove(); map.current = null; setReady(false) }
  }, [])
  useEffect(() => {
    const instance = map.current
    if (!instance || !ready) return
    setTileError(false)
    const layers = props.basemap.layers.map(layer => L.tileLayer(layer.url, { attribution: layer.attribution, maxNativeZoom: layer.max_zoom, maxZoom: 22 }).on('tileerror', () => setTileError(true)).addTo(instance))
    return () => { for (const layer of layers) instance.removeLayer(layer) }
  }, [ready, props.basemap])
  useEffect(() => {
    const instance = map.current
    if (!instance || !ready) return
    const layers = sources.map(name => L.geoJSON(props[name] || emptyGeo, {
      style: { color: lineColors[name] || '#356c85', weight: 4, ...(name === 'baseline' ? { dashArray: '8 8' } : {}) },
      pointToLayer: (feature, latlng) => {
        const p = feature.properties || {}
        const clustered = p.cluster === true || typeof p.point_count === 'number'
        return L.circleMarker(latlng, { radius: clustered ? 16 : name === 'destinations' ? 6 : 8, color: '#fff', weight: 2, fillOpacity: 1, fillColor: name === 'issues' ? severityColors[String(p.severity)] || '#286e64' : '#356c85', bubblingMouseEvents: false })
      },
      onEachFeature: (feature, layer) => {
        const p = feature.properties || {}
        const text = document.createElement('span'); text.textContent = featureLabel(p)
        layer.bindTooltip(text)
        layer.on('click', () => {
          if (p.cluster === true || typeof p.point_count === 'number') {
            if (feature.geometry.type === 'Point') instance.setView([feature.geometry.coordinates[1], feature.geometry.coordinates[0]], instance.getZoom() + 2)
          } else if (name === 'issues' && (p.id || p.issue_id)) latest.current.onIssueSelect?.(String(p.id || p.issue_id))
          else if (name === 'destinations') layer.bindPopup(text.cloneNode(true) as HTMLElement).openPopup()
        })
      },
    }).addTo(instance))
    return () => { for (const layer of layers) instance.removeLayer(layer) }
  }, [ready, props.issues, props.destinations, props.infrastructure, props.recommended, props.baseline, props.alternative, props.points])
  useEffect(() => { if (ready && props.focus) map.current?.setView([props.focus.lat, props.focus.lon], 15) }, [ready, props.focus])
  useEffect(() => { if (ready && props.fitRoute?.length) map.current?.fitBounds(props.fitRoute.map(point => [point[1], point[0]] as L.LatLngTuple), { padding: [35, 35], maxZoom: 16 }) }, [ready, props.fitRoute])
  return <><div ref={holder} className="map-surface" data-map-renderer="leaflet" aria-label="Leaflet interactive civic map" />{tileError && <div className="map-failure" role="status">Some tiles could not load. Try another map view; your report markers remain available.</div>}</>
}
