import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "@/contexts/AuthContext";
import { MapView } from "@/components/MapView";
import { Button, Spinner } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, SeverityBadge, StatusBadge } from "@/components/ui/Feedback";
import { Field, Input, Select, Textarea } from "@/components/ui/Field";
import { apiFetch, errorMessage } from "@/services/api";
import { formatDate, titleCase } from "@/lib/utils";
import type { DraftEnvelope, GeoPoint, IssueDetail, Report } from "@/types/api";

const CATEGORY_SUBCATEGORIES: Record<string, string[]> = {
  ROAD: ["pothole", "damaged_road", "road_obstruction"],
  PEDESTRIAN: ["broken_footpath", "missing_footpath", "missing_ramp", "blocked_crossing", "damaged_tactile_paving"],
  SANITATION: ["garbage_accumulation", "overflowing_bin"],
  WATER_AND_DRAINAGE: ["waterlogging", "blocked_drain", "water_leakage"],
  PUBLIC_INFRASTRUCTURE: ["broken_streetlight", "damaged_bus_stop", "damaged_public_property"],
  OTHER: ["requires_manual_classification"],
};

const PROCESSING_STATUSES = new Set(["SUBMITTED", "AI_PROCESSING"]);

export default function ReportPage() {
  const { user, loading } = useAuth();
  const [description, setDescription] = useState("");
  const [language, setLanguage] = useState("en");
  const [address, setAddress] = useState("");
  const [location, setLocation] = useState<GeoPoint | null>(null);
  const [gpsConsent, setGpsConsent] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [report, setReport] = useState<Report | null>(null);
  const [draft, setDraft] = useState<DraftEnvelope | null>(null);
  const [issueResult, setIssueResult] = useState<{ id: string; public_reference: string; status: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [geoBusy, setGeoBusy] = useState(false);
  const [uploadIndex, setUploadIndex] = useState(0);
  const [editTitle, setEditTitle] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editSeverity, setEditSeverity] = useState("MEDIUM");
  const [editCategory, setEditCategory] = useState("ROAD");
  const [editSubcategory, setEditSubcategory] = useState("pothole");
  const [duplicateIssueId, setDuplicateIssueId] = useState<string | null>(null);
  const [confirmBusy, setConfirmBusy] = useState(false);
  const [corrected, setCorrected] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  const reportId = report?.id;
  const reportStatus = report?.status;
  const isProcessing = reportStatus ? PROCESSING_STATUSES.has(reportStatus) : false;

  useEffect(() => {
    if (!reportId || !reportStatus || !isProcessing) return;
    let cancelled = false;
    const timer = window.setInterval(async () => {
      try {
        const latest = await apiFetch<Report>(`/reports/${reportId}`);
        if (cancelled) return;
        setReport(latest);
        if (latest.status === "PENDING_CITIZEN_CONFIRMATION") {
          const envelope = await apiFetch<DraftEnvelope>(`/reports/${reportId}/draft`);
          if (cancelled) return;
          setDraft(envelope);
          hydrateEditors(envelope);
        }
      } catch (err) {
        if (!cancelled) setError(errorMessage(err));
      }
    }, 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [reportId, reportStatus, isProcessing]);

  const hydrateEditors = (envelope: DraftEnvelope) => {
    const primary = envelope.draft?.observations[envelope.draft.primary_observation_index];
    if (!primary) return;
    setEditTitle(primary.title);
    setEditDescription(primary.description);
    setEditSeverity(primary.severity);
    setEditCategory(primary.category);
    setEditSubcategory(primary.subcategory);
  };

  const useGeolocation = () => {
    if (!navigator.geolocation) {
      setError("This browser does not expose a geolocation API. Select the location on the map.");
      return;
    }
    setGeoBusy(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocation({ lat: position.coords.latitude, lon: position.coords.longitude });
        setGpsConsent(true);
        setGeoBusy(false);
      },
      () => {
        setGeoBusy(false);
        setError("GPS permission was denied or unavailable. Select the location manually on the map.");
      },
      { enableHighAccuracy: true, timeout: 10_000 },
    );
  };

  const onFiles = (list: FileList | null) => {
    if (!list) return;
    const next = Array.from(list).slice(0, 6);
    setFiles(next);
  };

  const createAndSubmit = async () => {
    setError(null);
    if (!description.trim() || description.trim().length < 10) {
      setError("Add a description of at least 10 characters.");
      return;
    }
    if (!location) {
      setError("A verified location is required. Use GPS with consent or click the map.");
      return;
    }
    setBusy(true);
    setUploadIndex(0);
    try {
      let current = report;
      if (!current) {
        current = await apiFetch<Report>("/reports", {
          method: "POST",
          body: {
            description,
            language,
            location,
            address_text: address || undefined,
            gps_consent: gpsConsent,
          },
        });
        setReport(current);
      }
      for (let index = 0; index < files.length; index += 1) {
        setUploadIndex(index + 1);
        const form = new FormData();
        form.append("file", files[index]);
        await apiFetch(`/reports/${current.id}/media`, { method: "POST", body: form });
      }
      const submitted = await apiFetch<Report>(`/reports/${current.id}/submit`, { method: "POST" });
      setReport(submitted);
      if (submitted.status === "PENDING_CITIZEN_CONFIRMATION") {
        const envelope = await apiFetch<DraftEnvelope>(`/reports/${submitted.id}/draft`);
        setDraft(envelope);
        hydrateEditors(envelope);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
      setUploadIndex(0);
    }
  };

  const retryAnalysis = async () => {
    if (!report) return;
    setBusy(true);
    setError(null);
    try {
      const latest = await apiFetch<Report>(`/reports/${report.id}/analyze`, { method: "POST" });
      setReport(latest);
      if (latest.status === "PENDING_CITIZEN_CONFIRMATION") {
        const envelope = await apiFetch<DraftEnvelope>(`/reports/${latest.id}/draft`);
        setDraft(envelope);
        hydrateEditors(envelope);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const saveCorrections = async () => {
    if (!report || !draft) return;
    setBusy(true);
    setError(null);
    try {
      const primaryIndex = draft.draft?.primary_observation_index ?? 0;
      const envelope = await apiFetch<DraftEnvelope>(`/reports/${report.id}/draft`, {
        method: "PATCH",
        body: {
          observations: [
            {
              index: primaryIndex,
              title: editTitle,
              description: editDescription,
              severity: editSeverity,
              category: editCategory,
              subcategory: editSubcategory,
            },
          ],
        },
      });
      setDraft(envelope);
      hydrateEditors(envelope);
      setCorrected(true);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const confirmReport = async () => {
    if (!report) return;
    setConfirmBusy(true);
    setError(null);
    try {
      const result = await apiFetch<{
        report: Report;
        issue: { id: string; public_reference: string; status: string } | null;
      }>(`/reports/${report.id}/confirm`, {
        method: "POST",
        body: { accept: true, duplicate_issue_id: duplicateIssueId ?? undefined },
      });
      setReport(result.report);
      setIssueResult(result.issue);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setConfirmBusy(false);
    }
  };

  if (loading) {
    return <div className="py-16 text-center text-sm text-muted-foreground">Checking your session…</div>;
  }
  if (!user) {
    return (
      <div className="mx-auto max-w-xl py-14">
        <Card>
          <h1 className="font-display text-2xl font-semibold">Sign in to submit a civic report</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Reports require a citizen account so you can review the AI draft, correct it and follow the issue status.
            Public map browsing does not require an account.
          </p>
          <div className="mt-4 flex gap-2">
            <Link to="/login">
              <Button>Sign in</Button>
            </Link>
            <Link to="/register">
              <Button variant="outline">Create account</Button>
            </Link>
          </div>
        </Card>
      </div>
    );
  }

  const primary = draft?.draft?.observations[draft.draft.primary_observation_index];
  const observationCount = draft?.draft?.observations.length ?? 0;

  return (
    <div className="space-y-5">
      <div>
        <p className="label text-primary">Citizen report</p>
        <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">Report an infrastructure problem</h1>
        <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
          Upload evidence and a verified location. Gemini proposes a structured draft; you review and correct it before
          confirmation. Raw uploads remain private unless a moderator explicitly approves publication.
        </p>
      </div>

      {error ? (
        <Alert tone="error" title="Could not complete the action">
          {error}
        </Alert>
      ) : null}

      {!report ? (
        <div className="grid gap-4 xl:grid-cols-[1fr_1.05fr]">
          <Card className="space-y-4">
            <Field label="What is the issue? (Marathi, Hindi or English)" hint="Describe only what you observed. Do not include personal data of other people.">
              <Textarea
                required
                value={description}
                onChange={(event) => setDescription(event.target.value)}
                placeholder="Large pothole beside the school gate; wheelchair users detour onto the road…"
                maxLength={5000}
              />
            </Field>
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Language">
                <Select value={language} onChange={(event) => setLanguage(event.target.value)}>
                  <option value="en">English</option>
                  <option value="mr">मराठी (Marathi)</option>
                  <option value="hi">हिन्दी (Hindi)</option>
                </Select>
              </Field>
              <Field label="Address text (optional)">
                <Input value={address} onChange={(event) => setAddress(event.target.value)} placeholder="Landmark or street" />
              </Field>
            </div>
            <Field label="Evidence files" hint="Up to 6 files: images, short video or audio. Maximum 25 MB each.">
              <input
                ref={fileRef}
                type="file"
                accept="image/*,video/*,audio/*"
                multiple
                className="block w-full text-sm text-muted-foreground file:mr-3 file:rounded-lg file:border-0 file:bg-civic-50 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-civic-800"
                onChange={(event) => onFiles(event.target.files)}
              />
            </Field>
            {files.length ? (
              <div className="flex flex-wrap gap-2">
                {files.map((file) => (
                  <span key={file.name} className="chip">
                    {file.name} · {(file.size / 1024).toFixed(0)} KB
                  </span>
                ))}
              </div>
            ) : null}
            <label className="flex items-start gap-2 rounded-xl border border-border/70 bg-muted/30 p-3 text-xs text-muted-foreground">
              <input
                type="checkbox"
                checked={gpsConsent}
                onChange={(event) => setGpsConsent(event.target.checked)}
                className="mt-0.5 h-4 w-4 rounded border-border text-primary"
              />
              I consent to using my device GPS location for this report. If GPS is unavailable I will select the
              location manually on the map.
            </label>
            <div className="flex flex-wrap gap-2">
              <Button variant="outline" type="button" onClick={useGeolocation} loading={geoBusy}>
                Use my location
              </Button>
              <span className="self-center text-xs text-muted-foreground">
                {location ? `Selected ${location.lat.toFixed(5)}, ${location.lon.toFixed(5)}` : "No location selected"}
              </span>
            </div>
            <Alert tone="warning">
              Gemini cannot reliably infer an exact location from a street photograph. The location always comes from
              you.
            </Alert>
          </Card>

          <Card className="p-0">
            <div className="flex items-center justify-between border-b border-border/70 px-4 py-3">
              <div>
                <p className="label text-primary">Location evidence</p>
                <p className="text-sm font-medium">Click the map to place the report</p>
              </div>
              {location ? (
                <span className="chip">
                  {location.lat.toFixed(4)}, {location.lon.toFixed(4)}
                </span>
              ) : null}
            </div>
            <MapView
              className="h-[430px] w-full rounded-b-2xl"
              pickMarker={location}
              onMapClick={(point) => setLocation(point)}
              zoom={13}
            />
          </Card>
        </div>
      ) : isProcessing ? (
        <Card className="mx-auto max-w-2xl text-center">
          <Spinner className="mx-auto h-8 w-8 text-primary" />
          <h2 className="mt-3 font-display text-xl font-semibold">Analysing your report</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Evidence and description are being processed{uploadIndex ? ` (uploaded ${uploadIndex})` : ""}. The structured
            draft will appear here. Failure is shown explicitly and can be retried.
          </p>
          <p className="mt-4 text-xs text-muted-foreground">Report {report.id}</p>
        </Card>
      ) : null}

      {report?.status === "AI_FAILED" ? (
        <Card>
          <h2 className="font-display text-lg font-semibold text-rose-800">AI analysis failed</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            {report.latest_analysis?.error_message ?? "The analysis failed and remains visible."}
          </p>
          <div className="mt-3 flex gap-2">
            <Button onClick={retryAnalysis} loading={busy}>
              Retry analysis
            </Button>
          </div>
        </Card>
      ) : null}

      {draft?.draft && !issueResult ? (
        <div className="grid gap-4 xl:grid-cols-[1.2fr_0.8fr]">
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="label text-primary">AI-assisted structured draft</p>
                <h2 className="mt-1 font-display text-xl font-semibold">Review before confirming</h2>
              </div>
              <div className="flex flex-wrap gap-2">
                <StatusBadge status={draft.report_status} />
                {draft.mode ? <span className="chip">{draft.mode.toUpperCase()} mode</span> : null}
                <span className="chip">{observationCount} observation(s)</span>
              </div>
            </div>
            <div className="mt-4 space-y-4">
              {draft.draft.observations.map((observation, index) => (
                <div
                  key={`${observation.subcategory}-${index}`}
                  className={`rounded-xl border p-4 ${
                    index === draft.draft?.primary_observation_index ? "border-civic-300 bg-civic-50/40" : "border-border"
                  }`}
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <SeverityBadge severity={observation.severity} />
                    <span className="chip">{titleCase(observation.category)}</span>
                    <span className="chip">{titleCase(observation.subcategory)}</span>
                    <span className="chip">confidence: {observation.confidence}</span>
                    {observation.requires_human_review ? <span className="chip">human review required</span> : null}
                  </div>
                  <h3 className="mt-2 font-display text-base font-semibold">{observation.title}</h3>
                  <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{observation.description}</p>
                  <div className="mt-2 grid gap-2 text-xs text-muted-foreground sm:grid-cols-2">
                    <div>
                      <span className="font-semibold text-foreground">Visible evidence: </span>
                      {observation.visible_evidence.join("; ") || "None listed"}
                    </div>
                    <div>
                      <span className="font-semibold text-foreground">Missing information: </span>
                      {observation.missing_information.join("; ") || "None listed"}
                    </div>
                  </div>
                  {observation.uncertainty_notes.length ? (
                    <p className="mt-2 text-xs text-amber-800">{observation.uncertainty_notes.join(" · ")}</p>
                  ) : null}
                </div>
              ))}
            </div>
            <div className="mt-5 rounded-xl border border-border bg-muted/30 p-4">
              <h3 className="font-display text-base font-semibold">Correct the primary observation</h3>
              <p className="mt-1 text-xs text-muted-foreground">
                Your corrections are stored with the analysis run and replace the AI wording before confirmation.
              </p>
              <div className="mt-3 grid gap-3">
                <Field label="Title">
                  <Input value={editTitle} onChange={(event) => setEditTitle(event.target.value)} maxLength={140} />
                </Field>
                <Field label="Description">
                  <Textarea value={editDescription} onChange={(event) => setEditDescription(event.target.value)} />
                </Field>
                <div className="grid gap-3 sm:grid-cols-3">
                  <Field label="Severity">
                    <Select value={editSeverity} onChange={(event) => setEditSeverity(event.target.value)}>
                      {["UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"].map((item) => (
                        <option key={item}>{item}</option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Category">
                    <Select
                      value={editCategory}
                      onChange={(event) => {
                        const next = event.target.value;
                        setEditCategory(next);
                        setEditSubcategory(CATEGORY_SUBCATEGORIES[next]?.[0] ?? "requires_manual_classification");
                      }}
                    >
                      {Object.keys(CATEGORY_SUBCATEGORIES).map((item) => (
                        <option key={item}>{item}</option>
                      ))}
                    </Select>
                  </Field>
                  <Field label="Subcategory">
                    <Select value={editSubcategory} onChange={(event) => setEditSubcategory(event.target.value)}>
                      {(CATEGORY_SUBCATEGORIES[editCategory] ?? []).map((item) => (
                        <option key={item}>{item}</option>
                      ))}
                    </Select>
                  </Field>
                </div>
                <Button variant="outline" onClick={saveCorrections} loading={busy}>
                  {corrected ? "Save corrections again" : "Save corrections"}
                </Button>
                {corrected ? <p className="text-xs font-medium text-emerald-700">Corrections saved.</p> : null}
              </div>
            </div>
          </Card>

          <div className="space-y-4">
            <Card>
              <h2 className="font-display text-lg font-semibold">AI limitations</h2>
              <ul className="mt-2 space-y-2 text-xs text-muted-foreground">
                {draft.disclaimers.map((disclaimer) => (
                  <li key={disclaimer} className="flex gap-2">
                    <span className="mt-0.5 text-primary">•</span>
                    {disclaimer}
                  </li>
                ))}
              </ul>
              {primary?.possible_public_hazards.length ? (
                <div className="mt-3 rounded-xl border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
                  <p className="font-semibold">Possible public hazards</p>
                  <p className="mt-1">{primary.possible_public_hazards.join(" · ")}</p>
                </div>
              ) : null}
            </Card>

            <Card>
              <h2 className="font-display text-lg font-semibold">Nearby existing issues</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                Reports are preserved individually. Linking adds evidence and a confirmation; ambiguous candidates are
                never merged automatically.
              </p>
              <div className="mt-3 space-y-2">
                {(draft.duplicate_candidates ?? []).map((candidate) => (
                  <label
                    key={candidate.issue_id}
                    className={`flex cursor-pointer gap-3 rounded-xl border p-3 ${
                      duplicateIssueId === candidate.issue_id ? "border-civic-400 bg-civic-50" : "border-border"
                    }`}
                  >
                    <input
                      type="radio"
                      name="duplicate"
                      className="mt-1 h-4 w-4"
                      checked={duplicateIssueId === candidate.issue_id}
                      onChange={() => setDuplicateIssueId(candidate.issue_id)}
                    />
                    <span className="min-w-0">
                      <span className="block text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                        {candidate.public_reference} · {Math.round(candidate.similarity_score * 100)}% match
                      </span>
                      <span className="block truncate font-medium">{candidate.title}</span>
                      <span className="block text-xs text-muted-foreground">
                        {candidate.distance_m ? `${Math.round(candidate.distance_m)} m away` : "distance unknown"} ·{" "}
                        {candidate.reasons.join(", ")}
                      </span>
                    </span>
                  </label>
                ))}
                {!draft.duplicate_candidates?.length ? (
                  <p className="text-sm text-muted-foreground">No nearby candidate was found.</p>
                ) : null}
              </div>
              {duplicateIssueId ? (
                <button className="mt-2 text-xs font-semibold text-primary" onClick={() => setDuplicateIssueId(null)}>
                  Clear duplicate link
                </button>
              ) : null}
            </Card>

            <Card>
              <h2 className="font-display text-lg font-semibold">Confirm and send to moderation</h2>
              <p className="mt-1 text-sm text-muted-foreground">
                {duplicateIssueId
                  ? "Your report will be linked to the selected public issue as additional evidence."
                  : "A new draft civic issue will be created and sent for moderation. It is not public until approved."}
              </p>
              <Button className="mt-3 w-full" loading={confirmBusy} onClick={confirmReport}>
                {duplicateIssueId ? "Confirm and link as evidence" : "Confirm and submit for moderation"}
              </Button>
              <button
                className="mt-2 w-full rounded-lg border border-border px-3 py-2 text-xs font-semibold text-muted-foreground"
                onClick={async () => {
                  if (!report) return;
                  setConfirmBusy(true);
                  try {
                    await apiFetch(`/reports/${report.id}/confirm`, {
                      method: "POST",
                      body: { accept: false, note: "Withdrawn by citizen during review" },
                    });
                    setReport({ ...report, status: "REJECTED" });
                  } catch (err) {
                    setError(errorMessage(err));
                  } finally {
                    setConfirmBusy(false);
                  }
                }}
              >
                Withdraw this report
              </button>
            </Card>
          </div>
        </div>
      ) : null}

      {issueResult ? (
        <Card className="mx-auto max-w-xl text-center">
          <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-100 text-2xl text-emerald-700">
            ✓
          </div>
          <h2 className="mt-3 font-display text-xl font-semibold">Confirmed and sent for moderation</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            Issue <strong>{issueResult.public_reference}</strong> is now in <strong>{titleCase(issueResult.status)}</strong>.
            It will appear on the public map only after a moderator approval.
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            <Link to="/dashboard">
              <Button variant="outline">My dashboard</Button>
            </Link>
            <Link to={`/issues/${issueResult.id}`}>
              <Button>Try public record</Button>
            </Link>
          </div>
        </Card>
      ) : null}

      {report && !draft && !isProcessing && report.status === "REJECTED" ? (
        <Card className="mx-auto max-w-xl text-center">
          <h2 className="font-display text-xl font-semibold">Report withdrawn</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            The report was not submitted. You can start a new report from the dashboard.
          </p>
          <Link to="/dashboard" className="mt-4 inline-block">
            <Button>Open dashboard</Button>
          </Link>
        </Card>
      ) : null}

      <div className="text-xs text-muted-foreground">
        Last local update: {formatDate(new Date().toISOString())}. AI output is not a calibrated probability and never
        certifies safety or accessibility.
      </div>
    </div>
  );
}
