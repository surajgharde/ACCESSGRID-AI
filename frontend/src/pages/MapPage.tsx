import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { useIssueStream } from "@/hooks/useIssueStream";
import { MapView } from "@/components/MapView";
import { Button, Spinner } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, EmptyState, SeverityBadge, StatusBadge } from "@/components/ui/Feedback";
import { Field, Select } from "@/components/ui/Field";
import { apiFetch, errorMessage } from "@/services/api";
import { formatDate, relativeTime, titleCase } from "@/lib/utils";
import type { FeatureCollection, IssueDetail, MapIssueProperties, Pagination } from "@/types/api";

interface IssueListResponse {
  items: IssueDetail[];
  pagination: Pagination;
}

const CATEGORIES = [
  ["", "All categories"],
  ["ROAD", "Road"],
  ["PEDESTRIAN", "Pedestrian"],
  ["SANITATION", "Sanitation"],
  ["WATER_AND_DRAINAGE", "Water & drainage"],
  ["PUBLIC_INFRASTRUCTURE", "Public infrastructure"],
  ["OTHER", "Other"],
];

const SEVERITIES = [
  ["", "All severities"],
  ["CRITICAL", "Critical"],
  ["HIGH", "High"],
  ["MEDIUM", "Medium"],
  ["LOW", "Low"],
  ["UNKNOWN", "Unknown"],
];

const STATUSES = [
  ["", "All public statuses"],
  ["PUBLISHED", "Published"],
  ["ASSIGNED", "Assigned"],
  ["IN_PROGRESS", "In progress"],
  ["VERIFICATION_PENDING", "Verification pending"],
  ["RESOLVED", "Resolved"],
  ["REOPENED", "Reopened"],
];

export default function MapPage() {
  const { user, hasRole } = useAuth();
  const queryClient = useQueryClient();
  const [bbox, setBbox] = useState<string | undefined>(undefined);
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("");
  const [includeResolved, setIncludeResolved] = useState(true);
  const [showInfrastructure, setShowInfrastructure] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [liveNotice, setLiveNotice] = useState<string | null>(null);
  const [confirmMessage, setConfirmMessage] = useState("");

  const issuesQuery = useQuery({
    queryKey: ["map-issues", bbox, category, severity, status, includeResolved],
    queryFn: () =>
      apiFetch<FeatureCollection<MapIssueProperties>>("/map/issues", {
        query: {
          bbox,
          category: category || undefined,
          severity: severity || undefined,
          status: status || undefined,
          include_resolved: includeResolved,
          limit: 500,
        },
      }),
    placeholderData: (previous) => previous,
  });

  const destinationsQuery = useQuery({
    queryKey: ["map-destinations"],
    queryFn: () => apiFetch<FeatureCollection>("/map/destinations"),
  });

  const infrastructureQuery = useQuery({
    queryKey: ["map-infrastructure"],
    queryFn: () => apiFetch<FeatureCollection>("/map/infrastructure"),
    enabled: showInfrastructure,
  });

  const detailQuery = useQuery({
    queryKey: ["issue", selectedId],
    queryFn: () => apiFetch<IssueDetail>(`/issues/${selectedId}`),
    enabled: Boolean(selectedId),
  });

  const confirmMutation = useMutation({
    mutationFn: () =>
      apiFetch(`/issues/${selectedId}/confirm`, {
        method: "POST",
        body: { comment: confirmMessage || undefined },
      }),
    onSuccess: async () => {
      setConfirmMessage("");
      await queryClient.invalidateQueries({ queryKey: ["issue", selectedId] });
      await queryClient.invalidateQueries({ queryKey: ["map-issues"] });
    },
  });

  const stream = useIssueStream({
    bbox,
    category: category || undefined,
    onEvent: (event) => {
      setLiveNotice(
        `${titleCase(event.event.replace("issue.", ""))}: ${event.public_reference ?? "issue"} ${
          event.status ? `is now ${titleCase(event.status)}` : "updated"
        }`,
      );
      void queryClient.invalidateQueries({ queryKey: ["map-issues"] });
      if (event.issue_id && event.issue_id === selectedId) {
        void queryClient.invalidateQueries({ queryKey: ["issue", selectedId] });
      }
    },
  });

  const counts = useMemo(() => {
    const features = issuesQuery.data?.features ?? [];
    const points = features.filter((feature) => !feature.properties.cluster);
    return {
      visible: points.length,
      critical: points.filter((feature) => feature.properties.severity === "CRITICAL").length,
    };
  }, [issuesQuery.data]);

  const activeStreamLabel =
    stream.status === "connected" ? "Live updates on" : stream.status === "connecting" ? "Connecting…" : "Reconnecting…";

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="label text-primary">Public civic map</p>
          <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">Live infrastructure observations</h1>
          <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
            Only moderated public issues appear. Reporter identity is never shown. Unknown conditions stay unknown.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span className="chip">
            <span
              className={`h-2 w-2 rounded-full ${
                stream.status === "connected" ? "bg-emerald-500" : "bg-amber-500"
              }`}
            />
            {activeStreamLabel}
          </span>
          <span className="chip">{counts.visible} visible</span>
          <span className="chip">{counts.critical} critical</span>
          <span className="chip">
            {issuesQuery.isFetching ? <Spinner className="h-3 w-3" /> : null} synced
          </span>
        </div>
      </div>

      {issuesQuery.isError ? (
        <Alert tone="error" title="The public map could not refresh">
          {errorMessage(issuesQuery.error)}
        </Alert>
      ) : null}
      {liveNotice ? (
        <div className="flex items-center justify-between gap-3 rounded-xl border border-civic-200 bg-civic-50 px-4 py-2 text-sm text-civic-900">
          <span>⚡ {liveNotice}</span>
          <button className="text-xs font-semibold uppercase tracking-wide" onClick={() => setLiveNotice(null)}>
            dismiss
          </button>
        </div>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-[1fr_330px]">
        <div className="relative overflow-hidden rounded-2xl border border-border bg-white shadow-soft">
          <div className="flex flex-wrap items-center gap-2 border-b border-border/70 bg-white/90 p-3">
            <Select
              aria-label="Category filter"
              className="h-9 w-auto min-w-[150px] py-1.5 text-xs"
              value={category}
              onChange={(event) => setCategory(event.target.value)}
            >
              {CATEGORIES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Severity filter"
              className="h-9 w-auto min-w-[130px] py-1.5 text-xs"
              value={severity}
              onChange={(event) => setSeverity(event.target.value)}
            >
              {SEVERITIES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Status filter"
              className="h-9 w-auto min-w-[150px] py-1.5 text-xs"
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              {STATUSES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
            <label className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
              <input
                type="checkbox"
                checked={includeResolved}
                onChange={(event) => setIncludeResolved(event.target.checked)}
                className="h-4 w-4 rounded border-border text-primary"
              />
              Show resolved
            </label>
            <label className="flex items-center gap-2 text-xs font-medium text-muted-foreground">
              <input
                type="checkbox"
                checked={showInfrastructure}
                onChange={(event) => setShowInfrastructure(event.target.checked)}
                className="h-4 w-4 rounded border-border text-primary"
              />
              Pedestrian network
            </label>
          </div>
          <MapView
            className="h-[58vh] min-h-[430px]"
            issues={issuesQuery.data}
            destinations={destinationsQuery.data}
            infrastructure={showInfrastructure ? infrastructureQuery.data : undefined}
            onBoundsChange={(nextBbox) => setBbox(nextBbox)}
            onIssueSelect={(id) => setSelectedId(id)}
          />
          <div className="pointer-events-none absolute bottom-3 left-1/2 flex -translate-x-1/2 gap-2 rounded-full border border-border/70 bg-white/90 px-3 py-1.5 text-[10px] font-medium text-muted-foreground shadow-sm backdrop-blur sm:text-xs">
            <span className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-rose-600" /> critical
            </span>
            <span className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-orange-500" /> high
            </span>
            <span className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-yellow-500" /> medium
            </span>
            <span className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-sky-500" /> low
            </span>
            <span className="flex items-center gap-1">
              <span className="h-2 w-2 rounded-full bg-civic-900" /> destination
            </span>
          </div>
        </div>

        <div className="space-y-3">
          {selectedId ? (
            <Card className="max-h-[calc(58vh+56px)] overflow-y-auto scrollbar-thin">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="label text-primary">{detailQuery.data?.public_reference ?? "Issue detail"}</p>
                  <h2 className="mt-1 font-display text-lg font-semibold">
                    {detailQuery.data?.title ?? "Loading…"}
                  </h2>
                </div>
                <button
                  onClick={() => setSelectedId(null)}
                  className="rounded-lg border border-border px-2 py-1 text-xs font-semibold text-muted-foreground"
                  aria-label="Close issue detail"
                >
                  ✕
                </button>
              </div>
              {detailQuery.isError ? (
                <Alert tone="error" className="mt-3">
                  {errorMessage(detailQuery.error)}
                </Alert>
              ) : detailQuery.isLoading ? (
                <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                  <Spinner className="h-4 w-4" /> Loading public record…
                </div>
              ) : detailQuery.data ? (
                <div className="mt-3 space-y-3 text-sm">
                  <div className="flex flex-wrap gap-2">
                    <StatusBadge status={detailQuery.data.status} />
                    <SeverityBadge severity={detailQuery.data.severity} />
                    <span className="chip">{titleCase(detailQuery.data.category)}</span>
                    {detailQuery.data.is_demo ? <span className="chip">DEMO</span> : null}
                  </div>
                  <p className="leading-relaxed text-muted-foreground">{detailQuery.data.description}</p>
                  <dl className="grid grid-cols-2 gap-2 text-xs">
                    <div>
                      <dt className="label">Confirmations</dt>
                      <dd className="mt-0.5 font-semibold">{detailQuery.data.confirmation_count}</dd>
                    </div>
                    <div>
                      <dt className="label">Evidence freshness</dt>
                      <dd className="mt-0.5 font-semibold">{titleCase(detailQuery.data.evidence_freshness)}</dd>
                    </div>
                    <div>
                      <dt className="label">Ward</dt>
                      <dd className="mt-0.5 font-semibold">{detailQuery.data.ward_name ?? "—"}</dd>
                    </div>
                    <div>
                      <dt className="label">Last verified</dt>
                      <dd className="mt-0.5 font-semibold">{relativeTime(detailQuery.data.last_verified_at)}</dd>
                    </div>
                  </dl>
                  {detailQuery.data.public_media.length ? (
                    <div>
                      <p className="label mb-1">Approved public evidence</p>
                      <div className="grid grid-cols-2 gap-2">
                        {detailQuery.data.public_media.slice(0, 2).map((media) =>
                          media.url && media.media_type === "IMAGE" ? (
                            <img
                              key={media.id}
                              src={media.url}
                              alt="Approved civic evidence"
                              className="h-24 w-full rounded-lg object-cover"
                            />
                          ) : null,
                        )}
                      </div>
                    </div>
                  ) : null}
                  <div className="rounded-xl border border-border/70 bg-muted/40 p-3 text-xs text-muted-foreground">
                    {detailQuery.data.map_notice}
                  </div>
                  {user && hasRole("CITIZEN") ? (
                    <div className="rounded-xl border border-border/70 p-3">
                      <p className="label mb-1.5">Confirm this issue</p>
                      <div className="flex gap-2">
                        <input
                          className="field h-9 py-1.5 text-xs"
                          placeholder="Optional comment"
                          value={confirmMessage}
                          onChange={(event) => setConfirmMessage(event.target.value)}
                          maxLength={500}
                        />
                        <Button
                          size="sm"
                          loading={confirmMutation.isPending}
                          onClick={() => confirmMutation.mutate()}
                        >
                          Confirm
                        </Button>
                      </div>
                      {confirmMutation.isSuccess ? (
                        <p className="mt-2 text-xs font-medium text-emerald-700">Confirmation recorded.</p>
                      ) : null}
                      {confirmMutation.isError ? (
                        <p className="mt-2 text-xs text-rose-700">{errorMessage(confirmMutation.error)}</p>
                      ) : null}
                    </div>
                  ) : null}
                  <div className="flex flex-wrap gap-2">
                    <Link to={`/issues/${detailQuery.data.id}`}>
                      <Button size="sm" variant="outline">
                        Open full record
                      </Button>
                    </Link>
                    <Link to={`/routes?issue=${detailQuery.data.id}`}>
                      <Button size="sm" variant="ghost">
                        Plan an accessible route
                      </Button>
                    </Link>
                  </div>
                </div>
              ) : null}
            </Card>
          ) : (
            <Card>
              <p className="label text-primary">Reading the map</p>
              <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
                Click any observation to open its moderated public record. Clusters zoom in. Switch on the pedestrian
                network to inspect known surface conditions and verification status.
              </p>
              <div className="mt-4 space-y-2 text-xs text-muted-foreground">
                <p>• Resolved issues remain visible as history unless you hide them.</p>
                <p>• A marker does not guarantee that a route is safe or accessible.</p>
                <p>• Approved public evidence is separate from private citizen uploads.</p>
              </div>
            </Card>
          )}

          <Card>
            <div className="mb-2 flex items-center justify-between">
              <p className="label">Nearby essentials</p>
              <span className="text-xs text-muted-foreground">{destinationsQuery.data?.count ?? 0}</span>
            </div>
            <div className="max-h-40 space-y-1.5 overflow-y-auto scrollbar-thin text-xs">
              {(destinationsQuery.data?.features ?? []).slice(0, 20).map((feature) => (
                <div key={String(feature.properties.id)} className="flex items-center justify-between gap-2">
                  <span className="truncate font-medium">{String(feature.properties.name)}</span>
                  <span className="shrink-0 text-muted-foreground">{titleCase(String(feature.properties.type))}</span>
                </div>
              ))}
              {!destinationsQuery.data?.features.length ? (
                <p className="text-muted-foreground">No essential destinations imported for this city yet.</p>
              ) : null}
            </div>
          </Card>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
        <span>Map data © OpenStreetMap contributors. Pedestrian attributes may be incomplete or unverified.</span>
        <span>Last panel update {formatDate(new Date().toISOString())}</span>
      </div>
    </div>
  );
}
