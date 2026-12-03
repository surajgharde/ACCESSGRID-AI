import { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";
import type { GeoJSONSource, Map as MapLibreMap, MapLayerMouseEvent, MapMouseEvent } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { cn } from "@/lib/utils";
import type { FeatureCollection, GeoPoint, MapIssueProperties, RouteResult } from "@/types/api";

const BASE_STYLE: maplibregl.StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxzoom: 19,
    },
  },
  layers: [{ id: "osm-base", type: "raster", source: "osm" }],
};

interface MapViewProps {
  className?: string;
  center?: [number, number];
  zoom?: number;
  issues?: FeatureCollection<MapIssueProperties>;
  destinations?: FeatureCollection;
  infrastructure?: FeatureCollection;
  recommendedRoute?: RouteResult | null;
  baselineRoute?: RouteResult | null;
  alternativeRoute?: RouteResult | null;
  pickMarker?: GeoPoint | null;
  onIssueSelect?: (issueId: string) => void;
  onMapClick?: (point: GeoPoint) => void;
  onBoundsChange?: (bbox: string) => void;
  fitRoute?: boolean;
}

function emptyCollection(): FeatureCollection {
  return { type: "FeatureCollection", features: [], count: 0 };
}

export function MapView({
  className,
  center = [73.8567, 18.5204],
  zoom = 12,
  issues,
  destinations,
  infrastructure,
  recommendedRoute,
  baselineRoute,
  alternativeRoute,
  pickMarker,
  onIssueSelect,
  onMapClick,
  onBoundsChange,
  fitRoute = false,
}: MapViewProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const callbacksRef = useRef({ onIssueSelect, onMapClick, onBoundsChange });
  callbacksRef.current = { onIssueSelect, onMapClick, onBoundsChange };
  const readyRef = useRef(false);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASE_STYLE,
      center,
      zoom,
      attributionControl: false,
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    map.addControl(new maplibregl.AttributionControl({ compact: true }), "bottom-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");

    map.on("load", () => {
      readyRef.current = true;
      map.addSource("destinations", { type: "geojson", data: emptyCollection() });
      map.addLayer({
        id: "destinations-circle",
        type: "circle",
        source: "destinations",
        paint: {
          "circle-radius": 6,
          "circle-color": "#173c3c",
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 2,
          "circle-opacity": 0.85,
        },
      });
      map.addSource("infrastructure", { type: "geojson", data: emptyCollection() });
      map.addLayer({
        id: "infrastructure-lines",
        type: "line",
        source: "infrastructure",
        layout: { "line-cap": "round", "line-join": "round" },
        paint: {
          "line-color": [
            "match",
            ["get", "condition"],
            "GOOD",
            "#2c8783",
            "FAIR",
            "#eab308",
            "POOR",
            "#f97316",
            "IMPASSABLE",
            "#e11d48",
            "#94a3b8",
          ],
          "line-width": 3,
          "line-opacity": 0.7,
        },
      });
      map.addSource("issues", {
        type: "geojson",
        data: emptyCollection(),
        cluster: true,
        clusterMaxZoom: 14,
        clusterRadius: 46,
      });
      map.addLayer({
        id: "issue-clusters",
        type: "circle",
        source: "issues",
        filter: ["has", "point_count"],
        paint: {
          "circle-color": "#216c6a",
          "circle-radius": ["step", ["get", "point_count"], 18, 10, 24, 40, 30],
          "circle-stroke-color": "rgba(255,255,255,0.9)",
          "circle-stroke-width": 2,
          "circle-opacity": 0.92,
        },
      });
      map.addLayer({
        id: "issue-cluster-count",
        type: "symbol",
        source: "issues",
        filter: ["has", "point_count"],
        layout: {
          "text-field": ["get", "point_count_abbreviated"],
          "text-size": 12,
        },
        paint: { "text-color": "#ffffff" },
      });
      map.addLayer({
        id: "issue-points",
        type: "circle",
        source: "issues",
        filter: ["!", ["has", "point_count"]],
        paint: {
          "circle-radius": 9,
          "circle-color": [
            "match",
            ["get", "severity"],
            "CRITICAL",
            "#e11d48",
            "HIGH",
            "#f97316",
            "MEDIUM",
            "#eab308",
            "LOW",
            "#0ea5e9",
            "#64748b",
          ],
          "circle-stroke-width": 2.5,
          "circle-stroke-color": "#ffffff",
          "circle-opacity": 0.95,
        },
      });
      map.addSource("pick-marker", { type: "geojson", data: emptyCollection() });
      map.addLayer({
        id: "pick-marker-circle",
        type: "circle",
        source: "pick-marker",
        paint: {
          "circle-radius": 8,
          "circle-color": "#ee8f17",
          "circle-stroke-width": 3,
          "circle-stroke-color": "#ffffff",
        },
      });
      for (const [id, source] of [
        ["recommended-route", "recommended-route"],
        ["baseline-route", "baseline-route"],
        ["alternative-route", "alternative-route"],
      ] as const) {
        map.addSource(source, { type: "geojson", data: emptyCollection() });
        map.addLayer({
          id,
          type: "line",
          source,
          layout: { "line-cap": "round", "line-join": "round" },
          paint:
            source === "baseline-route"
              ? { "line-color": "#94a3b8", "line-width": 3, "line-dasharray": [2, 2], "line-opacity": 0.8 }
              : source === "alternative-route"
                ? { "line-color": "#ee8f17", "line-width": 4, "line-opacity": 0.8 }
                : { "line-color": "#216c6a", "line-width": 5, "line-opacity": 0.95 },
        });
      }

      map.on("click", "issue-points", (event: MapLayerMouseEvent) => {
        const feature = event.features?.[0];
        const id = feature?.properties?.id as string | undefined;
        if (id) callbacksRef.current.onIssueSelect?.(id);
      });
      map.on("click", "issue-clusters", (event: MapLayerMouseEvent) => {
        const feature = event.features?.[0];
        if (!feature) return;
        const clusterId = feature.properties?.cluster_id as number | undefined;
        if (clusterId === undefined) return;
        const source = map.getSource("issues") as GeoJSONSource | undefined;
        source?.getClusterExpansionZoom(clusterId).then((nextZoom) => {
          const coordinates = (feature.geometry as { coordinates: [number, number] }).coordinates;
          map.easeTo({ center: coordinates, zoom: nextZoom });
        });
      });
      for (const layer of ["issue-points", "issue-clusters", "destinations-circle"]) {
        map.on("mouseenter", layer, () => {
          map.getCanvas().style.cursor = "pointer";
        });
        map.on("mouseleave", layer, () => {
          map.getCanvas().style.cursor = "";
        });
      }
      map.on("click", (event: MapMouseEvent) => {
        const features = map.queryRenderedFeatures(event.point, {
          layers: ["issue-points", "issue-clusters"],
        });
        if (features.length === 0) {
          callbacksRef.current.onMapClick?.({ lat: event.lngLat.lat, lon: event.lngLat.lng });
        }
      });
      map.on("moveend", () => {
        const bounds = map.getBounds();
        const bbox = `${bounds.getWest()},${bounds.getSouth()},${bounds.getEast()},${bounds.getNorth()}`;
        callbacksRef.current.onBoundsChange?.(bbox);
      });
      callbacksRef.current.onBoundsChange?.(
        `${map.getBounds().getWest()},${map.getBounds().getSouth()},${map.getBounds().getEast()},${map.getBounds().getNorth()}`,
      );
    });

    return () => {
      readyRef.current = false;
      map.remove();
      mapRef.current = null;
    };
    // Map instance is long-lived; all dynamic data is updated in effects below.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    const source = map.getSource("issues") as GeoJSONSource | undefined;
    source?.setData(issues ?? emptyCollection());
  }, [issues]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    (map.getSource("destinations") as GeoJSONSource | undefined)?.setData(
      destinations ?? emptyCollection(),
    );
  }, [destinations]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    (map.getSource("infrastructure") as GeoJSONSource | undefined)?.setData(
      infrastructure ?? emptyCollection(),
    );
  }, [infrastructure]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    const markerSource = map.getSource("pick-marker") as GeoJSONSource | undefined;
    markerSource?.setData(
      pickMarker
        ? {
            type: "FeatureCollection",
            features: [
              {
                type: "Feature",
                geometry: { type: "Point", coordinates: [pickMarker.lon, pickMarker.lat] },
                properties: {},
              },
            ],
          }
        : emptyCollection(),
    );
  }, [pickMarker]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !readyRef.current) return;
    const setRoute = (sourceId: string, route: RouteResult | null | undefined) => {
      const source = map.getSource(sourceId) as GeoJSONSource | undefined;
      source?.setData(
        route && route.geometry.length > 1
          ? {
              type: "FeatureCollection",
              features: [
                {
                  type: "Feature",
                  geometry: { type: "LineString", coordinates: route.geometry },
                  properties: {},
                },
              ],
            }
          : emptyCollection(),
      );
    };
    setRoute("recommended-route", recommendedRoute);
    setRoute("baseline-route", baselineRoute);
    setRoute("alternative-route", alternativeRoute);
    if (fitRoute && recommendedRoute && recommendedRoute.geometry.length > 1) {
      const bounds = recommendedRoute.geometry.reduce(
        (acc, coordinate) => acc.extend(coordinate),
        new maplibregl.LngLatBounds(recommendedRoute.geometry[0], recommendedRoute.geometry[0]),
      );
      map.fitBounds(bounds, { padding: 60, maxZoom: 16, duration: 600 });
    }
  }, [recommendedRoute, baselineRoute, alternativeRoute, fitRoute]);

  return <div ref={containerRef} className={cn("map-shell min-h-[320px] w-full", className)} />;
}
