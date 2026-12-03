import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { MapView } from "@/components/MapView";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, SeverityBadge } from "@/components/ui/Feedback";
import { Field, Input, Select } from "@/components/ui/Field";
import { apiFetch, errorMessage } from "@/services/api";
import { titleCase } from "@/lib/utils";
import type { GeoPoint, IssueDetail, MobilityProfile, RoutePlanResponse, RouteResult } from "@/types/api";

const PROFILES: Array<[MobilityProfile, string]> = [
  ["GENERAL", "General pedestrian"],
  ["WHEELCHAIR", "Wheelchair user"],
  ["ELDERLY", "Elderly pedestrian"],
  ["STROLLER", "Parent using stroller"],
];

function coordinateInput(point: GeoPoint | null): string {
  return point ? `${point.lat},${point.lon}` : "";
}

function parseCoordinate(value: string): GeoPoint | null {
  const [latRaw, lonRaw] = value.split(",").map((part) => Number(part.trim()));
  if (!Number.isFinite(latRaw) || !Number.isFinite(lonRaw)) return null;
  if (latRaw < -90 || latRaw > 90 || lonRaw < -180 || lonRaw > 180) return null;
  return { lat: latRaw, lon: lonRaw };
}

function RouteCard({ route, title }: { route: RouteResult | null; title: string }) {
  if (!route) return null;
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-display text-lg font-semibold">{title}</h2>
        <span className="chip">{route.accessibility_aware ? "profile-aware" : "distance baseline"}</span>
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2 text-center">
        <div className="rounded-xl bg-muted/50 p-2">
          <p className="font-display text-lg font-semibold">{route.distance_m ? `${Math.round(route.distance_m)} m` : "—"}</p>
          <p className="text-[10px] uppercase tracking-wide text-muted-foreground">distance</p>
        </div>
        <div className="rounded-xl bg-muted/50 p-2">
          <p className="font-display text-lg font-semibold">
            {route.duration_minutes ? `${Math.round(route.duration_minutes)} min` : "—"}
          </p>
          <p className="text-[10px] uppercase tracking-wide text-muted-foreground">walking time</p>
        </div>
        <div className="rounded-xl bg-muted/50 p-2">
          <p className="font-display text-lg font-semibold">{route.known_obstacles.length}</p>
          <p className="text-[10px] uppercase tracking-wide text-muted-foreground">known issues</p>
        </div>
      </div>
      {route.explanation.length ? (
        <ul className="mt-3 space-y-1.5 text-xs text-muted-foreground">
          {route.explanation.map((line) => (
            <li key={line} className="flex gap-2">
              <span className="text-primary">•</span>
              {line}
            </li>
          ))}
        </ul>
      ) : null}
      {route.known_obstacles.length ? (
        <div className="mt-3 space-y-2">
          <p className="label">Known obstacles on this route</p>
          {route.known_obstacles.map((obstacle, index) => (
            <div key={`${String(obstacle.issue_id)}-${index}`} className="flex flex-wrap items-center gap-2 rounded-lg border border-amber-200 bg-amber-50 p-2 text-xs text-amber-900">
              <SeverityBadge severity={String(obstacle.severity ?? "UNKNOWN")} />
              <span className="font-medium">{String(obstacle.title ?? obstacle.subcategory ?? "Infrastructure issue")}</span>
            </div>
          ))}
        </div>
      ) : null}
      {route.unknown_condition_segments.length ? (
        <div className="mt-3 rounded-lg border border-sky-200 bg-sky-50 p-2 text-xs text-sky-900">
          {route.unknown_condition_segments.length} segment(s) have unknown or unverified conditions:{" "}
          {route.unknown_condition_segments.map((segment) => String(segment.name ?? segment.edge_id)).join(", ")}
        </div>
      ) : null}
      {route.avoided_barriers.length ? (
        <p className="mt-3 text-xs text-emerald-800">Avoids: {route.avoided_barriers.join("; ")}</p>
      ) : null}
    </Card>
  );
}

export default function RoutePlannerPage() {
  const [searchParams] = useSearchParams();
  const issueId = searchParams.get("issue");
  const [origin, setOrigin] = useState<GeoPoint | null>(null);
  const [destination, setDestination] = useState<GeoPoint | null>(null);
  const [originText, setOriginText] = useState("");
  const [destinationText, setDestinationText] = useState("");
  const [pickMode, setPickMode] = useState<"origin" | "destination">("origin");
  const [profile, setProfile] = useState<MobilityProfile>("GENERAL");
  const [avoidStairs, setAvoidStairs] = useState(false);
  const [avoidUnverified, setAvoidUnverified] = useState(false);
  const [result, setResult] = useState<RoutePlanResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [geoBusy, setGeoBusy] = useState(false);

  const issueQuery = useQuery({
    queryKey: ["route-issue", issueId],
    queryFn: () => apiFetch<IssueDetail>(`/issues/${issueId}`),
    enabled: Boolean(issueId),
  });

  useEffect(() => {
    if (issueQuery.data?.location) {
      setDestination(issueQuery.data.location);
      setDestinationText(coordinateInput(issueQuery.data.location));
      setPickMode("origin");
    }
  }, [issueQuery.data]);

  const setPoint = (point: GeoPoint) => {
    if (pickMode === "origin") {
      setOrigin(point);
      setOriginText(coordinateInput(point));
    } else {
      setDestination(point);
      setDestinationText(coordinateInput(point));
    }
  };

  const useMyLocation = () => {
    if (!navigator.geolocation) {
      setError("Geolocation is unavailable in this browser.");
      return;
    }
    setGeoBusy(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        const point = { lat: position.coords.latitude, lon: position.coords.longitude };
        setOrigin(point);
        setOriginText(coordinateInput(point));
        setGeoBusy(false);
      },
      () => {
        setGeoBusy(false);
        setError("Could not read your GPS location. Select the origin on the map.");
      },
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  };

  const plan = async () => {
    setError(null);
    if (!origin || !destination) {
      setError("Select both an origin and a destination.");
      return;
    }
    setBusy(true);
    try {
      const response = await apiFetch<RoutePlanResponse>("/routes/plan", {
        method: "POST",
        body: {
          origin,
          destination,
          profile,
          preferences: {
            avoid_stairs: avoidStairs,
            avoid_unverified: avoidUnverified,
          },
        },
      });
      setResult(response);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <div>
        <p className="label text-primary">Infrastructure-aware navigation</p>
        <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">Plan an accessible pedestrian route</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
          Compare a distance baseline with a mobility-profile-aware route. Known stairs, missing ramps, blocked crossings
          and narrow segments are hard barriers. Unknown conditions remain visible and are never assumed safe.
        </p>
      </div>

      {issueQuery.data ? (
        <Alert tone="info" title={`Routing toward ${issueQuery.data.public_reference}`}>
          Destination pre-filled with the public issue location. Choose an origin; the model does not guarantee
          accessibility or safety.
        </Alert>
      ) : null}

      {error ? <Alert tone="error">{error}</Alert> : null}

      <div className="grid gap-4 xl:grid-cols-[1fr_390px]">
        <Card className="p-0">
          <div className="flex flex-wrap items-center gap-2 border-b border-border/70 p-3">
            <span className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${pickMode === "origin" ? "bg-primary text-white" : "bg-muted text-muted-foreground"}`}>
              Click map: origin
            </span>
            <button
              className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${pickMode === "destination" ? "bg-primary text-white" : "bg-muted text-muted-foreground"}`}
              onClick={() => setPickMode("destination")}
            >
              Click map: destination
            </button>
            <span className="text-xs text-muted-foreground">Markers shown for origin only; route geometry shows both.</span>
          </div>
          <MapView
            className="h-[480px]"
            pickMarker={origin}
            recommendedRoute={result?.recommended ?? null}
            baselineRoute={result?.baseline ?? null}
            alternativeRoute={result?.alternative ?? null}
            onMapClick={setPoint}
            fitRoute
          />
        </Card>

        <div className="space-y-4">
          <Card>
            <h2 className="font-display text-lg font-semibold">Journey</h2>
            <div className="mt-3 space-y-3">
              <Field label="Origin (lat,lon)">
                <div className="flex gap-2">
                  <Input
                    value={originText}
                    onChange={(event) => {
                      setOriginText(event.target.value);
                      const parsed = parseCoordinate(event.target.value);
                      if (parsed) setOrigin(parsed);
                    }}
                    placeholder="18.5204,73.8567"
                  />
                  <Button type="button" variant="outline" size="sm" onClick={useMyLocation} loading={geoBusy}>
                    GPS
                  </Button>
                </div>
              </Field>
              <Field label="Destination (lat,lon)">
                <Input
                  value={destinationText}
                  onChange={(event) => {
                    setDestinationText(event.target.value);
                    const parsed = parseCoordinate(event.target.value);
                    if (parsed) setDestination(parsed);
                  }}
                  placeholder="18.5100,73.8100"
                />
              </Field>
              <Field label="Mobility profile">
                <Select value={profile} onChange={(event) => setProfile(event.target.value as MobilityProfile)}>
                  {PROFILES.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </Field>
              <div className="space-y-2 text-xs text-muted-foreground">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={avoidStairs}
                    onChange={(event) => setAvoidStairs(event.target.checked)}
                    className="h-4 w-4 rounded border-border text-primary"
                  />
                  Treat all stairs as hard barriers
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={avoidUnverified}
                    onChange={(event) => setAvoidUnverified(event.target.checked)}
                    className="h-4 w-4 rounded border-border text-primary"
                  />
                  Require verified condition evidence
                </label>
              </div>
              <Button className="w-full" onClick={plan} loading={busy}>
                Plan route
              </Button>
            </div>
          </Card>

          {result ? (
            result.recommended ? (
              <Alert tone="success" title={`Recommended ${titleCase(profile)} route`}>
                {result.recommended.distance_m ? `${Math.round(result.recommended.distance_m)} m` : ""} ·{" "}
                {result.recommended.duration_minutes ? `${Math.round(result.recommended.duration_minutes)} min` : ""}
                {result.baseline?.distance_m
                  ? ` vs baseline ${Math.round(result.baseline.distance_m)} m`
                  : ""}
              </Alert>
            ) : (
              <Alert tone="warning" title="No compatible route found">
                {result.no_route_reason}
              </Alert>
            )
          ) : null}
          <p className="text-[11px] leading-relaxed text-muted-foreground">
            ACCESSGRID does not guarantee that a route is physically safe or fully accessible. Pedestrian attributes may
            be incomplete, outdated or wrong. Use field conditions and official guidance.
          </p>
        </div>
      </div>

      {result ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <RouteCard route={result.recommended} title="Recommended" />
          <RouteCard route={result.baseline} title="Distance baseline" />
          <RouteCard route={result.alternative} title="Alternative" />
        </div>
      ) : null}
    </div>
  );
}
