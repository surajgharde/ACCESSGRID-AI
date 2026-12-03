import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useApi } from './api'
import { Button, Feedback, Spinner } from './ui'
import { pointBounds, type MapConfig, type MapProps, type MapViewport } from './map-data'
import type { GeoPoint } from './types'
export { emptyGeo, isPoint, pointGeo, lineGeo, asGeo, featureCollection } from './map-data'

const VectorMap = lazy(() => import('./maplibre-view'))
const FlatMap = lazy(() => import('./leaflet-view'))

export default function MapView(props: MapProps) {
  const config = useApi<MapConfig>('/map/config')
  const shell = useRef<HTMLDivElement>(null)
  const viewport = useRef<MapViewport | null>(null)
  const [engine, setEngine] = useState<'maplibre' | 'leaflet'>('maplibre')
  const [layer, setLayer] = useState('streets')
  const [tilted, setTilted] = useState(false)
  const [focus, setFocus] = useState<GeoPoint>()
  const [fit, setFit] = useState<[number, number][]>()
  const [notice, setNotice] = useState('')
  const [locating, setLocating] = useState(false)
  useEffect(() => { setFocus(props.focus) }, [props.focus])
  useEffect(() => { setFit(undefined) }, [props.fitRoute])
  const data = config.data
  const basemap = data?.basemaps.find(item => item.id === layer) || data?.basemaps[0]
  function locate() {
    if (!navigator.geolocation) { setNotice('Location is unavailable. Select an area or place a point on the map.'); return }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(position => {
      setFocus({ lat: position.coords.latitude, lon: position.coords.longitude }); setLocating(false); setNotice('Showing your device location. It has not been submitted as a report.')
    }, () => { setLocating(false); setNotice('Could not obtain location. Check permission and use HTTPS or localhost.') }, { timeout: 10000 })
  }
  const points = pointBounds([props.issues, props.destinations, props.points])
  const Renderer = engine === 'leaflet' ? FlatMap : VectorMap
  return <section ref={shell} className={`map-workspace ${props.compact ? 'compact' : ''}`} aria-label="Interactive civic map">
    <div className="map-toolbar">
      <label>Map view<select aria-label="Map view" value={basemap?.id || 'streets'} onChange={event => setLayer(event.target.value)} disabled={!basemap}>{data?.basemaps.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      <label>Renderer<select aria-label="Map renderer" value={engine} onChange={event => { setEngine(event.target.value as 'maplibre' | 'leaflet'); setNotice('') }}><option value="maplibre">MapLibre</option><option value="leaflet">Leaflet · 2D</option></select></label>
      <Button variant="outline" onClick={locate} disabled={locating}>{locating ? 'Locating…' : 'My location'}</Button>
      <Button variant="outline" disabled={!points.length} onClick={() => setFit([...points])}>Fit markers</Button>
      {data && <Button variant="outline" onClick={() => setFocus({ lon: data.center[0], lat: data.center[1] })}>City centre</Button>}
      {engine === 'maplibre' && <Button variant="outline" aria-pressed={tilted} onClick={() => setTilted(!tilted)}>Tilt view</Button>}
      <Button variant="outline" onClick={() => { if (document.fullscreenElement) void document.exitFullscreen().catch(() => setNotice('Fullscreen is unavailable.')); else if (shell.current?.requestFullscreen) void shell.current.requestFullscreen().catch(() => setNotice('Fullscreen is unavailable.')); else setNotice('Fullscreen is unavailable on this device.') }}>Fullscreen</Button>
    </div>
    {notice && <div className="map-notice" role="status">{notice}</div>}
    {config.error && <Feedback error={config.error} retry={() => void config.refetch()} />}
    <div className={`map-shell ${props.compact ? 'compact' : ''}`}>
      {data && basemap ? <Suspense fallback={<Spinner>Opening map…</Spinner>}><Renderer {...props} focus={focus || props.focus} fitRoute={fit || props.fitRoute} initial={viewport.current || { center: data.center, zoom: data.zoom }} basemap={basemap} tilted={tilted} onViewChange={view => { viewport.current = view }} onUnavailable={() => { setEngine('leaflet'); setNotice('WebGL is unavailable. Showing the Leaflet 2D map instead.') }} /></Suspense> : config.isPending ? <Spinner>Loading map settings…</Spinner> : null}
    </div>
    <div className="map-caption"><span>● Critical · ● High · ● Medium · ● Low · blue: destinations</span>{basemap?.imagery && <span>{data?.imagery_notice}</span>}<span>Tilt changes the viewing angle; it is not a surveyed 3D terrain model.</span></div>
  </section>
}
