import { displayTitle } from './display-title'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import type { FeatureCollection } from 'geojson'
import { announce } from './a11y'
import { apiBase, endpoint, useApi } from './api'
import { IssueRecord, publicImpact } from './public'
import MapView from './map-view'
import { ActionLink, Badge, Button, Empty, Feedback, Filters, PageTitle, QueryState, RecordView, list, queryParams, titleCase } from './ui'
import type { GeoPoint, Issue, Page } from './types'
import { severityColors } from './map-data'

const events=['published','assigned','acknowledged','in_progress','resolution_submitted','verification_pending','resolved','reopened','rejected','duplicate','confirmed','evidence_linked','location_changed','severity_changed']
function useIssueStream(){const client=useQueryClient();const [status,setStatus]=useState('CONNECTING');const [notice,setNotice]=useState('');useEffect(()=>{if(typeof EventSource==='undefined'){setStatus('UNAVAILABLE');return}const source=new EventSource(`${apiBase}/map/events`,{withCredentials:true});source.onopen=()=>setStatus('CONNECTED');source.onerror=()=>setStatus(source.readyState===EventSource.CLOSED?'UNAVAILABLE':'RECONNECTING');const listeners=events.map(event=>{const name=`issue.${event}`;const handle=()=>{void client.invalidateQueries({predicate:query=>query.queryKey[0]==='api'&&/^\/(map\/issues|map\/summary|issues)(?:\/|\?|$)/.test(String(query.queryKey[1]))});setNotice(`Public issue update: ${titleCase(event)}.`)};source.addEventListener(name,handle);return {name,handle}});return()=>{for(const {name,handle} of listeners)source.removeEventListener(name,handle);source.close()}},[client]);return {status,notice,dismiss:()=>setNotice('')}}
type City = { id: string; name: string; center_lat: number | null; center_lon: number | null; is_demo: boolean }
type Place = { id: string; city_id: string; name: string; lat: number; lon: number; is_demo: boolean }
type MapCollection = FeatureCollection & { count: number; truncated?: boolean }
export default function LiveMap() {
  const [bbox, setBbox] = useState('')
  const [zoom, setZoom] = useState(12)
  const [params] = useSearchParams()
  const [infra, setInfra] = useState(false)
  const [showDestinations, setShowDestinations] = useState(true)
  const [includeDemo, setIncludeDemo] = useState(true)
  const [selected, setSelected] = useState('')
  const [ward, setWard] = useState('')
  const [city, setCity] = useState('')
  const [focus, setFocus] = useState<GeoPoint>()
  const stream = useIssueStream()
  const clustered = params.get('cluster') === 'true'
  const issues = useApi<MapCollection>(endpoint('/map/issues', { bbox, zoom, city_id: city, ward_id: ward, limit: 400, include_media: false, include_demo: includeDemo, cluster: clustered, ...queryParams(params, ['category', 'severity', 'status', 'search', 'include_resolved']) }))
  const destinations = useApi<MapCollection>(endpoint('/map/destinations', { bbox, city_id: city }), showDestinations && !!bbox)
  const infrastructure = useApi<MapCollection>(endpoint('/map/infrastructure', { bbox, city_id: city }), infra && !!bbox)
  const detail = useApi<Issue>(`/map/issues/${encodeURIComponent(selected)}`, !!selected)
  const cities = useApi<City[]>('/cities')
  const places = useApi<Place[]>(endpoint('/map/places', { city_id: city }))
  const wards = useApi<Page<{ id: string; name: string; is_demo?: boolean }>>(endpoint('/wards', { city_id: city, page_size: 200 }), !!city)
  const summary = useApi<unknown>(`/areas/${encodeURIComponent(ward)}/accessibility-summary`, !!ward)
  const issueRows = useMemo(() => (issues.data?.features || []).flatMap(feature => {
    const p = feature.properties
    return p?.id ? [{ id: String(p.id), title: String(p.title || p.public_reference || 'Open issue'), severity: String(p.severity || 'UNKNOWN'), is_demo: p.is_demo === true }] : []
  }), [issues.data])
  // Filtering, panning and stream updates change the result set without any visible focus move.
  const count = issues.data?.count
  const announcedCount = useRef<number | undefined>(undefined)
  useEffect(() => {
    if (count === undefined || announcedCount.current === count) return
    const first = announcedCount.current === undefined
    announcedCount.current = count
    if (first) return
    announce(`${count} ${clustered ? (count === 1 ? 'map cluster' : 'map clusters') : (count === 1 ? 'report' : 'reports')} in the current view.`)
  }, [count, clustered])
  return <main id="main" className="page">
    <PageTitle tag="PUBLIC MAP" title="Live civic map" action={<ActionLink to="/report" variant="primary">Report an issue</ActionLink>}>Explore approved reports, neighbourhoods and destinations. Map records update from the civic API.</PageTitle>
    <section className="panel stack">
      <div className="map-place-control">
        <label className="field">City<select value={city} onChange={event => {
          setCity(event.target.value); setWard(''); setSelected('')
          const item = cities.data?.find(row => row.id === event.target.value)
          if (item?.center_lat != null && item.center_lon != null) setFocus({ lat: item.center_lat, lon: item.center_lon })
        }}><option value="">All configured cities</option>{cities.data?.map(item => <option key={item.id} value={item.id}>{displayTitle(item.name, item.is_demo)}</option>)}</select></label>
        <label className="field">Go to neighbourhood<select defaultValue="" key={city} onChange={event => {
          const place = places.data?.find(item => item.id === event.target.value)
          if (place) { setFocus({ lat: place.lat, lon: place.lon }); setSelected('') }
        }}><option value="">Choose an area</option>{places.data?.map(place => <option key={place.id} value={place.id}>{displayTitle(place.name, place.is_demo)}</option>)}</select></label>
      </div>
      {(cities.error || places.error) && <Feedback error={cities.error || places.error} retry={() => { void cities.refetch(); void places.refetch() }} />}
      <Filters map />
      <div className="actions">
        <label className="check"><input type="checkbox" checked={infra} onChange={event => setInfra(event.target.checked)} />Infrastructure</label>
        <label className="check"><input type="checkbox" checked={showDestinations} onChange={event => setShowDestinations(event.target.checked)} />Destinations</label>
        <label className="check"><input type="checkbox" checked={includeDemo} onChange={event => setIncludeDemo(event.target.checked)} />Include all records</label>
        <Badge value={stream.status} />
        <Button variant="ghost" onClick={() => { void issues.refetch(); void destinations.refetch() }}>Refresh records</Button>
      </div>
      {stream.notice && <div role="status">{stream.notice} <Button variant="ghost" onClick={stream.dismiss}>Dismiss</Button></div>}
    </section>
    <div className="map-layout">
      <aside className="panel stack" aria-label="Map issue records">
        {selected ? <><Button variant="ghost" onClick={() => setSelected('')}>Back to map results</Button><QueryState query={detail}>{detail.data && <IssueRecord key={selected} issue={detail.data} compact />}</QueryState></> : <>
          <h2 className="subheading">In this area</h2>
          <p>{issues.data ? `${issues.data.count} ${clustered ? 'map clusters' : 'reports'} in the current view` : 'Loading records…'}</p>
          {issues.data?.truncated && <Feedback>The result limit was reached. Zoom in or narrow your filters to see more records.</Feedback>}
          <QueryState query={issues}>{issueRows.length ? issueRows.map(row => <Button key={row.id} variant="outline" onClick={() => setSelected(row.id)}>{displayTitle(row.title, row.is_demo)}</Button>) : issues.data?.features.length ? <p>Select a cluster to zoom in, or turn off clustering to browse individual reports.</p> : <Empty>No public issues match this area and these filters.</Empty>}</QueryState>
          <ActionLink to="/issues">Browse public issues</ActionLink>
        </>}
        {showDestinations && destinations.error && <Feedback error={destinations.error} retry={() => void destinations.refetch()} />}
        {infra && infrastructure.error && <Feedback error={infrastructure.error} retry={() => void infrastructure.refetch()} />}
      </aside>
      <MapView issues={issues.data} destinations={showDestinations ? destinations.data : undefined} infrastructure={infra ? infrastructure.data : undefined} focus={focus} cluster={!clustered} onIssueSelect={setSelected} onBoundsChange={(value, level) => { setBbox(value); setZoom(level) }} />
    </div>
    <section className="map-key" aria-label="Map legend">{Object.entries(severityColors).map(([name, color]) => <span key={name}><i aria-hidden="true" style={{ background: color }} />{titleCase(name)}</span>)}<span><i aria-hidden="true" style={{ background: '#356c85' }} />Destinations</span></section>
    <section className="panel stack"><h2>Area accessibility summary</h2><p>Choose a city and area. Unknown infrastructure remains unknown; demo geometry is not an official ward boundary.</p>
      {city ? <QueryState query={wards}><label className="field">Filter by area<select value={ward} onChange={event => { setWard(event.target.value); setSelected('') }}><option value="">All areas</option>{list(wards.data).map(item => <option key={item.id} value={item.id}>{displayTitle(item.name, item.is_demo)}</option>)}</select></label></QueryState> : <p>Select a city above to inspect its configured areas.</p>}
      {ward && <QueryState query={summary}><RecordView data={publicImpact(summary.data)} /></QueryState>}
    </section>
  </main>
}
