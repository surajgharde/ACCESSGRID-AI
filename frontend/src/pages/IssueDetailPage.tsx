import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { apiFetch, errorMessage } from "@/services/api";
import { Button, Spinner } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, SeverityBadge, StatusBadge } from "@/components/ui/Feedback";
import { Field, Input } from "@/components/ui/Field";
import { formatDate, titleCase } from "@/lib/utils";
import type { IssueDetail, MobilityImpact } from "@/types/api";

export default function IssueDetailPage() {
  const { issueId } = useParams();
  const { user, hasRole } = useAuth();
  const queryClient = useQueryClient();
  const [comment, setComment] = useState("");
  const [impactEnabled, setImpactEnabled] = useState(false);

  const issueQuery = useQuery({
    queryKey: ["issue", issueId],
    queryFn: () => apiFetch<IssueDetail>(`/issues/${issueId}`),
    enabled: Boolean(issueId),
  });

  const impactQuery = useQuery({
    queryKey: ["issue-impact", issueId],
    queryFn: () => apiFetch<MobilityImpact>(`/issues/${issueId}/mobility-impact`),
    enabled: Boolean(issueId) && impactEnabled,
  });

  const confirm = useMutation({
    mutationFn: () =>
      apiFetch(`/issues/${issueId}/confirm`, { method: "POST", body: { comment: comment || undefined } }),
    onSuccess: async () => {
      setComment("");
      await queryClient.invalidateQueries({ queryKey: ["issue", issueId] });
    },
  });

  if (issueQuery.isLoading) {
    return (
      <div className="flex items-center gap-2 py-16 text-sm text-muted-foreground">
        <Spinner className="h-4 w-4" /> Loading public record…
      </div>
    );
  }
  if (issueQuery.isError || !issueQuery.data) {
    return (
      <div className="mx-auto max-w-xl py-16">
        <Alert tone="error" title="This public record is not available">
          {errorMessage(issueQuery.error)}
        </Alert>
        <Link to="/issues" className="mt-4 inline-block">
          <Button variant="outline">Back to issues</Button>
        </Link>
      </div>
    );
  }

  const issue = issueQuery.data;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-primary">
            {issue.public_reference} · {titleCase(issue.category)}
            {issue.subcategory ? ` / ${titleCase(issue.subcategory)}` : ""}
          </p>
          <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">{issue.title}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {issue.ward_name ?? "Ward unassigned"} · {issue.department_name ?? "Department under manual review"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge status={issue.status} />
          <SeverityBadge severity={issue.severity} />
          {issue.is_demo ? <span className="chip">DEMO record</span> : null}
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_340px]">
        <div className="space-y-4">
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold">The observation</h2>
              <span className="chip">{issue.confirmation_count} citizen confirmation(s)</span>
            </div>
            <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground">{issue.description}</p>
            <div className="mt-4 grid gap-3 text-xs sm:grid-cols-3">
              <div className="rounded-xl bg-muted/50 p-3">
                <p className="label">First reported</p>
                <p className="mt-1 font-semibold">{formatDate(issue.first_reported_at)}</p>
              </div>
              <div className="rounded-xl bg-muted/50 p-3">
                <p className="label">Last verified</p>
                <p className="mt-1 font-semibold">{issue.last_verified_at ? formatDate(issue.last_verified_at) : "Not verified yet"}</p>
              </div>
              <div className="rounded-xl bg-muted/50 p-3">
                <p className="label">Evidence freshness</p>
                <p className="mt-1 font-semibold">{titleCase(issue.evidence_freshness)}</p>
              </div>
            </div>
            {issue.affected_mobility_profiles.length ? (
              <div className="mt-4">
                <p className="label mb-1.5">Potentially affected mobility profiles</p>
                <div className="flex flex-wrap gap-2">
                  {issue.affected_mobility_profiles.map((profile) => (
                    <span key={profile} className="chip">
                      {titleCase(profile)}
                    </span>
                  ))}
                </div>
              </div>
            ) : null}
            {issue.public_media.length ? (
              <div className="mt-5">
                <p className="label mb-2">Approved public evidence</p>
                <div className="grid gap-3 sm:grid-cols-2">
                  {issue.public_media.map((media) =>
                    media.url && media.media_type === "IMAGE" ? (
                      <img
                        key={media.id}
                        src={media.url}
                        alt={`Approved evidence for ${issue.public_reference}`}
                        className="max-h-72 w-full rounded-xl object-cover"
                      />
                    ) : media.url && media.media_type === "AUDIO" ? (
                      <audio key={media.id} controls src={media.url} className="w-full" />
                    ) : media.url && media.media_type === "VIDEO" ? (
                      <video key={media.id} controls src={media.url} className="w-full rounded-xl" />
                    ) : null,
                  )}
                </div>
              </div>
            ) : null}
            <Alert tone="info" className="mt-4">
              {issue.map_notice}
            </Alert>
          </Card>

          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold">Status history</h2>
              <span className="text-xs text-muted-foreground">{issue.timeline.length} events</span>
            </div>
            <ol className="mt-4 space-y-4">
              {issue.timeline.map((entry) => (
                <li key={entry.id} className="relative border-l border-border pl-4">
                  <span className="absolute -left-[5px] top-1 h-2.5 w-2.5 rounded-full border-2 border-white bg-civic-500" />
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={entry.new_status} />
                    <span className="text-xs text-muted-foreground">{formatDate(entry.created_at)}</span>
                    <span className="chip">{titleCase(entry.actor_category)}</span>
                  </div>
                  {entry.reason ? <p className="mt-1 text-sm text-muted-foreground">{entry.reason}</p> : null}
                </li>
              ))}
              {!issue.timeline.length ? <p className="text-sm text-muted-foreground">No transitions recorded yet.</p> : null}
            </ol>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <h2 className="font-display text-lg font-semibold">Citizen confirmation</h2>
            {user && hasRole("CITIZEN") ? (
              <div className="mt-3 space-y-3">
                <Field label="Optional comment">
                  <Input
                    value={comment}
                    onChange={(event) => setComment(event.target.value)}
                    placeholder="What did you observe?"
                    maxLength={500}
                  />
                </Field>
                <Button className="w-full" loading={confirm.isPending} onClick={() => confirm.mutate()}>
                  Confirm this issue
                </Button>
                {confirm.isSuccess ? <Alert tone="success">Confirmed. One confirmation per account is counted.</Alert> : null}
                {confirm.isError ? <Alert tone="error">{errorMessage(confirm.error)}</Alert> : null}
              </div>
            ) : (
              <p className="mt-2 text-sm text-muted-foreground">
                <Link to="/login" className="link">
                  Sign in as a citizen
                </Link>{" "}
                to confirm this observation. Public viewing does not require an account.
              </p>
            )}
          </Card>

          <Card>
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold">Mobility impact</h2>
              {!impactEnabled ? (
                <Button size="sm" variant="outline" onClick={() => setImpactEnabled(true)}>
                  Calculate
                </Button>
              ) : null}
            </div>
            <p className="mt-2 text-xs text-muted-foreground">
              Deterministic graph model. Modelled journeys are not population counts.
            </p>
            {impactQuery.isLoading ? (
              <div className="mt-3 flex items-center gap-2 text-sm text-muted-foreground">
                <Spinner className="h-4 w-4" /> Modelling connectivity…
              </div>
            ) : null}
            {impactQuery.data ? (
              impactQuery.data.available ? (
                <div className="mt-3 space-y-2 text-sm">
                  {Object.entries(impactQuery.data.profiles).map(([profile, metrics]) => (
                    <div key={profile} className="rounded-xl border border-border/70 p-3">
                      <p className="font-semibold">{titleCase(profile)}</p>
                      <p className="text-xs text-muted-foreground">
                        Reachable destinations after:{" "}
                        <strong className="text-foreground">
                          {String(metrics.reachable_destinations_after ?? "—")}
                        </strong>{" "}
                        · modelled affected O-D pairs:{" "}
                        <strong className="text-foreground">{String(metrics.modelled_affected_od_pairs ?? 0)}</strong>
                      </p>
                      {Array.isArray(metrics.unreachable_destinations) && metrics.unreachable_destinations.length ? (
                        <p className="mt-1 text-xs text-rose-700">
                          Newly unreachable: {(metrics.unreachable_destinations as string[]).join(", ")}
                        </p>
                      ) : null}
                    </div>
                  ))}
                  <p className="text-[11px] text-muted-foreground">{impactQuery.data.disclaimer}</p>
                </div>
              ) : (
                <Alert tone="warning" className="mt-3">
                  {impactQuery.data.reason ?? "Impact could not be modelled for this issue."}
                </Alert>
              )
            ) : null}
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Plan around this issue</h2>
            <p className="mt-2 text-sm text-muted-foreground">
              Use the accessible route planner to compare a distance baseline against a profile-aware route that respects
              known barriers.
            </p>
            <Link to={`/routes?issue=${issue.id}`} className="mt-3 block">
              <Button variant="subtle" className="w-full">
                Open route planner
              </Button>
            </Link>
          </Card>
        </div>
      </div>
    </div>
  );
}
