import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { apiFetch, apiFetchBlob, errorMessage } from "@/services/api";
import { Button, Spinner } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, SeverityBadge, StatusBadge } from "@/components/ui/Feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/Field";
import { formatDate, titleCase } from "@/lib/utils";
import type {
  AuthorityIssueDetail,
  ExternalSubmission,
  Officer,
  PriorityResult,
  VerificationEvent,
} from "@/types/api";

const TRANSITION_LABELS: Record<string, string> = {
  PUBLISHED: "Return to public pool",
  ACKNOWLEDGED: "Acknowledge",
  IN_PROGRESS: "Start work",
  RESOLUTION_SUBMITTED: "Submit resolution",
  VERIFICATION_PENDING: "Send to verification",
  RESOLVED: "Resolve",
  REOPENED: "Reopen",
  REJECTED: "Reject",
};
const EXCLUDED_AUTO_TRANSITIONS = new Set(["ASSIGNED", "RESOLUTION_SUBMITTED", "VERIFICATION_PENDING", "RESOLVED"]);

export default function AuthorityIssuePage() {
  const { issueId } = useParams();
  const { user, hasRole } = useAuth();
  const queryClient = useQueryClient();
  const admin = hasRole("MUNICIPAL_ADMIN", "PLATFORM_ADMIN");

  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [officerId, setOfficerId] = useState("");
  const [slaDays, setSlaDays] = useState("7");
  const [evidenceFile, setEvidenceFile] = useState<File | null>(null);
  const [evidenceNotes, setEvidenceNotes] = useState("");
  const [decisionOutcome, setDecisionOutcome] = useState("VERIFIED_RESOLVED");
  const [decisionNotes, setDecisionNotes] = useState("");
  const [requestMessage, setRequestMessage] = useState("");
  const [commentBody, setCommentBody] = useState("");
  const [priority, setPriority] = useState<PriorityResult | null>(null);
  const [overrideScore, setOverrideScore] = useState("80");
  const [overrideReason, setOverrideReason] = useState("");
  const [channel, setChannel] = useState("COMPLAINT_DOCUMENT");
  const [submissionNotice, setSubmissionNotice] = useState<string | null>(null);

  const issueQuery = useQuery({
    queryKey: ["authority-issue", issueId],
    queryFn: () => apiFetch<AuthorityIssueDetail>(`/authority/issues/${issueId}`),
    enabled: Boolean(issueId),
  });

  const officersQuery = useQuery({
    queryKey: ["authority-officers"],
    queryFn: () => apiFetch<Officer[]>("/authority/officers"),
    enabled: admin,
  });

  const verificationsQuery = useQuery({
    queryKey: ["verifications", issueId],
    queryFn: () => apiFetch<VerificationEvent[]>(`/authority/issues/${issueId}/verifications`),
    enabled: Boolean(issueId),
  });

  const submissionsQuery = useQuery({
    queryKey: ["external-submissions", issueId],
    queryFn: () => apiFetch<ExternalSubmission[]>(`/authority/issues/${issueId}/external-submissions`),
    enabled: Boolean(issueId),
  });

  const refreshAll = async () => {
    await queryClient.invalidateQueries({ queryKey: ["authority-issue", issueId] });
    await queryClient.invalidateQueries({ queryKey: ["verifications", issueId] });
    await queryClient.invalidateQueries({ queryKey: ["external-submissions", issueId] });
    await queryClient.invalidateQueries({ queryKey: ["authority-issues"] });
  };

  const withError = async (action: () => Promise<unknown>) => {
    setError(null);
    try {
      await action();
      await refreshAll();
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const assign = useMutation({
    mutationFn: () =>
      apiFetch(`/authority/issues/${issueId}/assign`, {
        method: "POST",
        body: {
          officer_id: officerId,
          reason: reason || undefined,
          sla_days: Number(slaDays) || undefined,
        },
      }),
    onSuccess: async () => {
      await refreshAll();
      setReason("");
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const transition = useMutation({
    mutationFn: (newStatus: string) =>
      apiFetch(`/authority/issues/${issueId}/transition`, {
        method: "POST",
        body: { new_status: newStatus, reason: reason || undefined },
      }),
    onSuccess: refreshAll,
    onError: (err) => setError(errorMessage(err)),
  });

  const respondAssignment = useMutation({
    mutationFn: (accept: boolean) =>
      apiFetch(`/authority/assignments/${issueQuery.data?.assignment_id}/respond`, {
        method: "POST",
        body: { accept, reason: reason || undefined },
      }),
    onSuccess: refreshAll,
    onError: (err) => setError(errorMessage(err)),
  });

  const submitEvidence = useMutation({
    mutationFn: async () => {
      if (!evidenceFile) throw new Error("Select an after-repair evidence file.");
      const form = new FormData();
      form.append("file", evidenceFile);
      if (evidenceNotes) form.append("notes", evidenceNotes);
      return apiFetch(`/authority/issues/${issueId}/evidence`, { method: "POST", body: form });
    },
    onSuccess: async () => {
      setEvidenceFile(null);
      setEvidenceNotes("");
      await refreshAll();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const decide = useMutation({
    mutationFn: (eventId: string) =>
      apiFetch(`/authority/verifications/${eventId}/decide`, {
        method: "POST",
        body: { outcome: decisionOutcome, notes: decisionNotes },
      }),
    onSuccess: async () => {
      setDecisionNotes("");
      await refreshAll();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const loadPriority = useMutation({
    mutationFn: () => apiFetch<PriorityResult>(`/authority/issues/${issueId}/priority?persist=true`),
    onSuccess: setPriority,
    onError: (err) => setError(errorMessage(err)),
  });

  const overridePriority = useMutation({
    mutationFn: () =>
      apiFetch<PriorityResult>(`/authority/issues/${issueId}/priority/override`, {
        method: "POST",
        body: { score: Number(overrideScore), reason: overrideReason },
      }),
    onSuccess: (result) => {
      setPriority(result);
      setOverrideReason("");
      void refreshAll();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const requestInfo = useMutation({
    mutationFn: () =>
      apiFetch(`/authority/issues/${issueId}/request-info`, {
        method: "POST",
        body: { message: requestMessage },
      }),
    onSuccess: async () => {
      setRequestMessage("");
      await refreshAll();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const addComment = useMutation({
    mutationFn: () =>
      apiFetch(`/authority/issues/${issueId}/comments`, {
        method: "POST",
        body: { body: commentBody, visibility: "INTERNAL" },
      }),
    onSuccess: async () => {
      setCommentBody("");
      await refreshAll();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  const downloadDocument = async () => {
    setError(null);
    try {
      const blob = await apiFetchBlob(`/authority/issues/${issueId}/complaint-document`);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `accessgrid-complaint-${issueQuery.data?.public_reference ?? issueId}.pdf`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(errorMessage(err));
    }
  };

  const createSubmission = useMutation({
    mutationFn: () =>
      apiFetch<ExternalSubmission>(`/authority/issues/${issueId}/external-submissions`, {
        method: "POST",
        body: { channel },
      }),
    onSuccess: async (submission) => {
      setSubmissionNotice(submission.payload?.note as string | undefined ?? "Prepared.");
      await refreshAll();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  if (issueQuery.isLoading) {
    return (
      <div className="flex items-center gap-2 py-16 text-sm text-muted-foreground">
        <Spinner className="h-4 w-4" /> Loading complaint…
      </div>
    );
  }
  if (issueQuery.isError || !issueQuery.data) {
    return (
      <div className="mx-auto max-w-xl py-12">
        <Alert tone="error">This complaint is outside your scope or not available.</Alert>
        <Link to="/authority" className="mt-4 inline-block">
          <Button variant="outline">Back to authority</Button>
        </Link>
      </div>
    );
  }

  const issue = issueQuery.data;
  const isAssignedToMe = Boolean(user?.officer_id && issue.assigned_officer_id === user.officer_id);
  const canAdminTransition = issue.allowed_next_statuses.filter((item) => !EXCLUDED_AUTO_TRANSITIONS.has(item));
  const latestVerification = verificationsQuery.data?.[0];
  const aiSuggestion = latestVerification?.ai_output?.suggested_outcome as string | undefined;
  const evidenceIsProgressOnly = Boolean(latestVerification?.ai_output?.progress_only);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-[0.16em] text-primary">
            {issue.public_reference} · {titleCase(issue.category)}/{titleCase(issue.subcategory ?? "unclassified")}
          </p>
          <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">{issue.title}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {issue.ward_name ?? "No ward"} · {issue.jurisdiction_name ?? "No jurisdiction"} ·{" "}
            {issue.department_name ?? "Manual department review"}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <StatusBadge status={issue.status} />
          <SeverityBadge severity={issue.severity} />
          <Link to={`/issues/${issue.id}`} target="_blank">
            <Button size="sm" variant="outline">
              Public view ↗
            </Button>
          </Link>
        </div>
      </div>

      {error ? <Alert tone="error">{error}</Alert> : null}

      <div className="grid gap-4 xl:grid-cols-[1fr_400px]">
        <div className="space-y-4">
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold">Complaint record</h2>
              <div className="flex flex-wrap gap-2">
                <span className="chip">{issue.confirmation_count} confirmations</span>
                <span className="chip">{issue.report_count} reports</span>
                <span className="chip">{issue.reopened_count} reopenings</span>
                {issue.is_demo ? <span className="chip">DEMO</span> : null}
              </div>
            </div>
            <p className="mt-3 whitespace-pre-wrap text-sm leading-relaxed text-muted-foreground">{issue.description}</p>
            <div className="mt-4 grid gap-2 text-xs sm:grid-cols-2 lg:grid-cols-4">
              <div className="rounded-lg bg-muted/50 p-2">
                <p className="label">Reported</p>
                <p className="mt-1 font-semibold">{formatDate(issue.first_reported_at)}</p>
              </div>
              <div className="rounded-lg bg-muted/50 p-2">
                <p className="label">Last verified</p>
                <p className="mt-1 font-semibold">{formatDate(issue.last_verified_at)}</p>
              </div>
              <div className="rounded-lg bg-muted/50 p-2">
                <p className="label">Priority</p>
                <p className="mt-1 font-semibold">{issue.priority_score ?? "Not scored"}</p>
              </div>
              <div className="rounded-lg bg-muted/50 p-2">
                <p className="label">SLA target</p>
                <p className="mt-1 font-semibold">{formatDate(issue.assignment_sla_due_at)}</p>
              </div>
            </div>
            {issue.edge_links.length ? (
              <div className="mt-4">
                <p className="label mb-1.5">Linked pedestrian edges</p>
                <div className="space-y-2">
                  {issue.edge_links.map((link) => (
                    <div key={String(link.edge_id)} className="rounded-lg border border-border/70 p-2 text-xs">
                      <p className="font-semibold">{String(link.name ?? link.edge_id)}</p>
                      <p className="text-muted-foreground">
                        {String(link.match_status)} · confidence {String(link.confidence)} · condition{" "}
                        {String(link.condition)}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
            {issue.private_media.length ? (
              <div className="mt-4">
                <p className="label mb-1.5">Private evidence ({issue.private_media.length})</p>
                <div className="flex flex-wrap gap-2 text-xs">
                  {issue.private_media.map((media) => (
                    <span key={media.id} className="chip">
                      {media.media_type} · {media.public_status} · {media.redaction_status}
                    </span>
                  ))}
                </div>
              </div>
            ) : null}
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Status history</h2>
            <ol className="mt-3 space-y-3">
              {issue.timeline.map((entry) => (
                <li key={entry.id} className="border-l border-border pl-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={entry.new_status} />
                    <span className="text-xs text-muted-foreground">{formatDate(entry.created_at)}</span>
                    <span className="chip">{titleCase(entry.actor_category)}</span>
                  </div>
                  {entry.reason ? <p className="mt-1 text-xs text-muted-foreground">{entry.reason}</p> : null}
                </li>
              ))}
            </ol>
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Verification evidence</h2>
            {verificationsQuery.data?.length ? (
              <div className="mt-3 space-y-3">
                {verificationsQuery.data.map((verification) => {
                  const suggested = verification.ai_output?.suggested_outcome as string | undefined;
                  const limitations = verification.ai_output?.evidence_limitations as string[] | undefined;
                  return (
                    <div key={verification.id} className="rounded-xl border border-border p-3 text-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="chip">{verification.verification_type}</span>
                        <span className={`chip ${verification.outcome === "PENDING" ? "bg-amber-50" : ""}`}>
                          outcome: {verification.outcome}
                        </span>
                        {suggested ? <span className="chip">AI suggestion: {suggested}</span> : null}
                        {verification.ai_output?.progress_only ? <span className="chip">progress only</span> : null}
                      </div>
                      {verification.notes ? <p className="mt-2 text-xs text-muted-foreground">{verification.notes}</p> : null}
                      {limitations?.length ? (
                        <p className="mt-1 text-xs text-amber-800">Limitations: {limitations.join("; ")}</p>
                      ) : null}
                      {admin && verification.outcome === "PENDING" && !verification.ai_output?.progress_only ? (
                        <div className="mt-3 grid gap-2 rounded-lg bg-muted/40 p-3">
                          <div className="grid gap-2 sm:grid-cols-[1fr_1fr]">
                            <Field label="Human decision">
                              <Select value={decisionOutcome} onChange={(event) => setDecisionOutcome(event.target.value)}>
                                <option value="VERIFIED_RESOLVED">Verified resolved</option>
                                <option value="PARTIALLY_RESOLVED">Partially resolved</option>
                                <option value="NOT_RESOLVED">Not resolved</option>
                                <option value="INSUFFICIENT_EVIDENCE">Insufficient evidence</option>
                              </Select>
                            </Field>
                            <Field label="Decision notes">
                              <Input value={decisionNotes} onChange={(event) => setDecisionNotes(event.target.value)} placeholder="Inspection notes" />
                            </Field>
                          </div>
                          <Button
                            size="sm"
                            loading={decide.isPending}
                            disabled={decisionNotes.trim().length < 3}
                            onClick={() => decide.mutate(verification.id)}
                          >
                            Record human verification
                          </Button>
                          <p className="text-[11px] text-muted-foreground">
                            AI cannot certify accessibility. The deciding administrator must not be the submitting
                            officer.
                          </p>
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            ) : (
              <p className="mt-2 text-sm text-muted-foreground">No completion evidence has been submitted yet.</p>
            )}
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Internal notes</h2>
            <div className="mt-3 space-y-2">
              {issue.comments.map((comment, index) => (
                <div key={`${String(comment.id)}-${index}`} className="rounded-lg border border-border/70 p-2 text-sm">
                  <p className="text-xs font-semibold text-muted-foreground">
                    {String(comment.author_name)} · {String(comment.visibility)}
                  </p>
                  <p className="mt-1">{String(comment.body)}</p>
                </div>
              ))}
              {!issue.comments.length ? <p className="text-sm text-muted-foreground">No internal notes yet.</p> : null}
            </div>
            <Textarea
              className="mt-3 min-h-[80px]"
              value={commentBody}
              onChange={(event) => setCommentBody(event.target.value)}
              placeholder="Add an internal note…"
            />
            <div className="mt-2 flex flex-wrap gap-2">
              <Button size="sm" variant="outline" loading={addComment.isPending} onClick={() => addComment.mutate()}>
                Add internal note
              </Button>
            </div>
            <div className="mt-3 border-t border-border/70 pt-3">
              <Field label="Request more information from reporters">
                <Textarea
                  className="min-h-[70px]"
                  value={requestMessage}
                  onChange={(event) => setRequestMessage(event.target.value)}
                  placeholder="What evidence or detail is needed?"
                />
              </Field>
              <Button
                size="sm"
                variant="subtle"
                className="mt-2"
                loading={requestInfo.isPending}
                disabled={requestMessage.trim().length < 3}
                onClick={() => requestInfo.mutate()}
              >
                Send information request
              </Button>
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <h2 className="font-display text-lg font-semibold">Assignment</h2>
            <p className="mt-1 text-sm text-muted-foreground">
              {issue.assigned_officer_name
                ? `Assigned to ${issue.assigned_officer_name} (${issue.assignment_status})`
                : "Not currently assigned."}
            </p>
            {isAssignedToMe && issue.assignment_status === "PENDING" ? (
              <div className="mt-3 flex gap-2">
                <Button size="sm" loading={respondAssignment.isPending} onClick={() => respondAssignment.mutate(true)}>
                  Accept assignment
                </Button>
                <Button
                  size="sm"
                  variant="outline"
                  loading={respondAssignment.isPending}
                  onClick={() => respondAssignment.mutate(false)}
                >
                  Reject
                </Button>
              </div>
            ) : null}
            {admin ? (
              <div className="mt-3 space-y-2">
                <Field label="Assign to officer">
                  <Select value={officerId} onChange={(event) => setOfficerId(event.target.value)}>
                    <option value="">Select officer…</option>
                    {(officersQuery.data ?? []).map((officer) => (
                      <option key={officer.id} value={officer.id}>
                        {officer.full_name} · {officer.employee_code ?? officer.email}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="SLA target (days)">
                  <Input type="number" min={1} max={365} value={slaDays} onChange={(event) => setSlaDays(event.target.value)} />
                </Field>
                <Button
                  className="w-full"
                  size="sm"
                  loading={assign.isPending}
                  disabled={!officerId}
                  onClick={() => assign.mutate()}
                >
                  Assign internally
                </Button>
                <p className="text-[11px] text-muted-foreground">
                  Internal assignment only — not a real government submission.
                </p>
              </div>
            ) : null}
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Workflow</h2>
            <Field label="Reason (required for many transitions)" className="mt-2">
              <Textarea
                className="min-h-[70px]"
                value={reason}
                onChange={(event) => setReason(event.target.value)}
                placeholder="Operational reason"
              />
            </Field>
            <div className="mt-2 flex flex-wrap gap-2">
              {canAdminTransition.map((next) => (
                <Button
                  key={next}
                  size="sm"
                  variant="outline"
                  loading={transition.isPending}
                  onClick={() => transition.mutate(next)}
                >
                  {TRANSITION_LABELS[next] ?? titleCase(next)}
                </Button>
              ))}
            </div>
            <div className="mt-4 border-t border-border/70 pt-3">
              <p className="label mb-1.5">Completion evidence</p>
              <input
                type="file"
                accept="image/*"
                className="block w-full text-xs file:mr-2 file:rounded-lg file:border-0 file:bg-civic-50 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-civic-800"
                onChange={(event) => setEvidenceFile(event.target.files?.[0] ?? null)}
              />
              <Textarea
                className="mt-2 min-h-[60px]"
                value={evidenceNotes}
                onChange={(event) => setEvidenceNotes(event.target.value)}
                placeholder="Evidence notes and observed repair"
              />
              <Button
                className="mt-2 w-full"
                size="sm"
                loading={submitEvidence.isPending}
                disabled={!evidenceFile}
                onClick={() => submitEvidence.mutate()}
              >
                Submit completion evidence
              </Button>
              <p className="mt-1 text-[11px] text-muted-foreground">
                Evidence enters independent verification. AI cannot close the issue automatically.
              </p>
            </div>
          </Card>

          <Card>
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-display text-lg font-semibold">Priority</h2>
              <Button size="sm" variant="outline" loading={loadPriority.isPending} onClick={() => loadPriority.mutate()}>
                Compute
              </Button>
            </div>
            {priority ? (
              <div className="mt-3 space-y-2 text-sm">
                <p className="font-display text-3xl font-semibold">{priority.priority_score.toFixed(1)}</p>
                <p className="text-xs text-muted-foreground">
                  {priority.recommended_action.replace(/_/g, " ")} · formula {priority.formula_version}
                </p>
                <div className="space-y-1">
                  {Object.entries(priority.breakdown).map(([name, component]) => (
                    <div key={name} className="flex items-center justify-between text-xs">
                      <span>{titleCase(name)}</span>
                      <span className="font-semibold">{component.contribution.toFixed(1)}</span>
                    </div>
                  ))}
                </div>
                {priority.missing_evidence.length ? (
                  <p className="text-xs text-amber-800">Missing: {priority.missing_evidence.join("; ")}</p>
                ) : null}
                {priority.manual_override ? (
                  <p className="rounded-lg bg-amber-50 p-2 text-xs text-amber-900">
                    Manual override active: {String(priority.manual_override.reason)}
                  </p>
                ) : null}
              </div>
            ) : (
              <p className="mt-2 text-sm text-muted-foreground">Compute the deterministic priority breakdown.</p>
            )}
            {admin ? (
              <div className="mt-3 border-t border-border/70 pt-3">
                <Field label="Manual override score (0–100)">
                  <Input type="number" min={0} max={100} value={overrideScore} onChange={(event) => setOverrideScore(event.target.value)} />
                </Field>
                <Field label="Override reason" className="mt-2">
                  <Input value={overrideReason} onChange={(event) => setOverrideReason(event.target.value)} />
                </Field>
                <Button
                  size="sm"
                  variant="subtle"
                  className="mt-2 w-full"
                  loading={overridePriority.isPending}
                  disabled={overrideReason.trim().length < 3}
                  onClick={() => overridePriority.mutate()}
                >
                  Apply manual override
                </Button>
              </div>
            ) : null}
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Official documents &amp; channels</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Internal assignment and document export are never represented as successful external submission.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button size="sm" variant="outline" onClick={downloadDocument}>
                Download complaint PDF
              </Button>
            </div>
            <div className="mt-3 space-y-2">
              <Field label="Prepare submission record">
                <Select value={channel} onChange={(event) => setChannel(event.target.value)}>
                  <option value="COMPLAINT_DOCUMENT">Complaint document</option>
                  <option value="INTERNAL_PORTAL">Internal authority portal</option>
                  <option value="EXTERNAL_CHANNEL">Verified external channel (if configured)</option>
                </Select>
              </Field>
              <Button size="sm" loading={createSubmission.isPending} onClick={() => createSubmission.mutate()}>
                Prepare record
              </Button>
              {submissionNotice ? <Alert tone="info">{submissionNotice}</Alert> : null}
              {submissionsQuery.data?.length ? (
                <div className="space-y-1 text-xs">
                  {submissionsQuery.data.map((submission) => (
                    <div key={submission.id} className="flex flex-wrap items-center justify-between gap-1 rounded-lg border border-border/70 p-2">
                      <span>{submission.channel}</span>
                      <span className="font-semibold">{submission.status}</span>
                    </div>
                  ))}
                </div>
              ) : null}
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
