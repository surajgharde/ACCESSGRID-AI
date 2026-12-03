import { displayTitle } from './display-title'
import type { FeatureCollection, Geometry, Position } from 'geojson'
import type { GeoPoint } from './types'

export const emptyGeo: FeatureCollection = { type: 'FeatureCollection', features: [] }
export const isPoint = (value: unknown): value is GeoPoint => !!value && typeof value === 'object' && 'lat' in value && 'lon' in value && typeof value.lat === 'number' && typeof value.lon === 'number' && Number.isFinite(value.lat) && Number.isFinite(value.lon) && Math.abs(value.lat) <= 90 && Math.abs(value.lon) <= 180
export function pointGeo(items: { id: string; location?: GeoPoint; severity?: string }[]): FeatureCollection {
  return { type: 'FeatureCollection', features: items.flatMap(item => isPoint(item.location) ? [{ type: 'Feature', geometry: { type: 'Point', coordinates: [item.location.lon, item.location.lat] }, properties: { id: item.id, severity: item.severity } }] : []) }
}
export function lineGeo(positions?: Position[]): FeatureCollection { return positions && positions.length > 1 ? { type: 'FeatureCollection', features: [{ type: 'Feature', geometry: { type: 'LineString', coordinates: positions }, properties: {} }] } : emptyGeo }
export function asGeo(data: unknown): FeatureCollection | undefined {
  if (!data || typeof data !== 'object') return undefined
  if ('type' in data && data.type === 'FeatureCollection' && 'features' in data && Array.isArray(data.features)) return data as FeatureCollection
  for (const key of ['geojson', 'feature_collection', 'data']) if (key in data) {
    const candidate: unknown = (data as Record<string, unknown>)[key]
    if (candidate !== data) { const result = asGeo(candidate); if (result) return result }
  }
  return undefined
}
export function featureCollection<T extends { id?: string; location?: GeoPoint; geometry?: Geometry; severity?: string; condition?: string; cluster?: boolean; point_count?: number; cluster_id?: number }>(items: T[]): FeatureCollection {
  return { type: 'FeatureCollection', features: items.flatMap(item => { const geometry = item.geometry || (isPoint(item.location) ? { type: 'Point' as const, coordinates: [item.location.lon, item.location.lat] } : null); return geometry ? [{ type: 'Feature', geometry, properties: { ...item, location: undefined, geometry: undefined } }] : [] }) }
}
export type Basemap = { id: string; name: string; imagery: boolean; layers: { url: string; attribution: string; max_zoom: number }[] }
export type MapConfig = { center: [number, number]; zoom: number; city_name: string | null; city_id: string | null; is_demo: boolean; basemaps: Basemap[]; imagery_notice: string }
export const sources = ['issues', 'destinations', 'infrastructure', 'recommended', 'baseline', 'alternative', 'points'] as const
export type SourceName = typeof sources[number]
export type MapProps = Partial<Record<SourceName, FeatureCollection>> & {
  onIssueSelect?: (id: string) => void
  onMapClick?: (point: GeoPoint) => void
  onBoundsChange?: (bbox: string, zoom: number) => void
  fitRoute?: [number, number][]
  focus?: GeoPoint
  compact?: boolean
  cluster?: boolean
}
export type MapViewport = { center: [number, number]; zoom: number }
export type RendererProps = MapProps & { basemap: Basemap; initial: MapViewport; tilted: boolean; onViewChange: (view: MapViewport) => void; onUnavailable: () => void }
export const severityColors: Record<string, string> = { CRITICAL: '#b63850', HIGH: '#bd501d', MEDIUM: '#b66f14', LOW: '#246d56' }
export const lineColors: Record<string, string> = { baseline: '#545d6a', alternative: '#db8119', recommended: '#23776c', infrastructure: '#356c85' }
export function featureLabel(properties: Record<string, unknown> | null): string {
  const p = properties || {}
  return [displayTitle(String(p.title || p.name || p.id || 'Map feature'), p.is_demo === true), p.severity, p.status].filter(Boolean).join(' · ')
}
export function pointBounds(collections: (FeatureCollection | undefined)[]): [number, number][] {
  return collections.flatMap(collection => (collection?.features || []).flatMap(feature => feature.geometry.type === 'Point' ? [[feature.geometry.coordinates[0], feature.geometry.coordinates[1]] as [number, number]] : []))
}
