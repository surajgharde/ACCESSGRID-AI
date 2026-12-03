import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { apiFetch, errorMessage } from "@/services/api";
import { Button, Spinner } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, EmptyState, Pagination, SeverityBadge, StatusBadge } from "@/components/ui/Feedback";
import { Input, Select } from "@/components/ui/Field";
import { formatDate, relativeTime, titleCase } from "@/lib/utils";
import type { AuthorityIssue, Page } from "@/types/api";

const STATUSES = [
  "",
  "PENDING_REVIEW",
  "PUBLISHED",
  "ASSIGNED",
  "ACKNOWLEDGED",
  "IN_PROGRESS",
  "RESOLUTION_SUBMITTED",
  "VERIFICATION_PENDING",
  "RESOLVED",
  "REOPENED",
  "REJECTED",
  "DUPLICATE",
];
const CATEGORIES = ["", "ROAD", "PEDESTRIAN", "SANITATION", "WATER_AND_DRAINAGE", "PUBLIC_INFRASTRUCTURE", "OTHER"];
const SEVERITIES = ["", "CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"];

export default function AuthorityPage() {
  const { user, hasRole } = useAuth();
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const [search, setSearch] = useState("");
  const [submittedSearch, setSubmittedSearch] = useState("");
  const [mine, setMine] = useState(false);
  const [overdue, setOverdue] = useState(false);

  const issues = useQuery({
    queryKey: ["authority-issues", page, status, category, severity, submittedSearch, mine, overdue],
    queryFn: () =>
      apiFetch<Page<AuthorityIssue>>("/authority/issues", {
        query: {
          page,
          page_size: 20,
          status: status || undefined,
          category: category || undefined,
          severity: severity || undefined,
          search: submittedSearch || undefined,
          assigned_to_me: mine || undefined,
          sla_overdue: overdue || undefined,
        },
      }),
    placeholderData: (previous) => previous,
  });

  const admin = hasRole("MUNICIPAL_ADMIN", "PLATFORM_ADMIN");

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="label text-primary">Municipal authority</p>
          <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">Complaint operations</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {user?.city_id ? "Jurisdiction-scoped" : "Platform-wide"} issues. Internal assignment is not a government
            submission.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          {admin ? (
            <Link to="/authority/optimization">
              <Button variant="outline">Repair planning</Button>
            </Link>
          ) : null}
          <Link to="/analytics">
            <Button variant="outline">Analytics</Button>
          </Link>
        </div>
      </div>

      <Card className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        <Select
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setPage(1);
          }}
          aria-label="Status"
        >
          {STATUSES.map((item) => (
            <option key={item || "all"} value={item}>
              {item ? titleCase(item) : "All statuses"}
            </option>
          ))}
        </Select>
        <Select
          value={category}
          onChange={(event) => {
            setCategory(event.target.value);
            setPage(1);
          }}
          aria-label="Category"
        >
          {CATEGORIES.map((item) => (
            <option key={item || "all"} value={item}>
              {item ? titleCase(item) : "All categories"}
            </option>
          ))}
        </Select>
        <Select
          value={severity}
          onChange={(event) => {
            setSeverity(event.target.value);
            setPage(1);
          }}
          aria-label="Severity"
        >
          {SEVERITIES.map((item) => (
            <option key={item || "all"} value={item}>
              {item || "All severities"}
            </option>
          ))}
        </Select>
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setSubmittedSearch(search.trim());
            setPage(1);
          }}
        >
          <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search…" />
          <Button type="submit" variant="subtle">
            Find
          </Button>
        </form>
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <input
            type="checkbox"
            checked={mine}
            onChange={(event) => {
              setMine(event.target.checked);
              setPage(1);
            }}
            className="h-4 w-4 rounded border-border text-primary"
          />
          Assigned to me
        </label>
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          <input
            type="checkbox"
            checked={overdue}
            onChange={(event) => {
              setOverdue(event.target.checked);
              setPage(1);
            }}
            className="h-4 w-4 rounded border-border text-primary"
          />
          SLA overdue
        </label>
      </Card>

      {issues.isError ? <Alert tone="error">{errorMessage(issues.error)}</Alert> : null}
      {issues.isLoading ? (
        <div className="flex items-center gap-2 py-12 text-sm text-muted-foreground">
          <Spinner className="h-4 w-4" /> Loading scoped complaints…
        </div>
      ) : issues.data?.items.length ? (
        <>
          <div className="surface overflow-x-auto">
            <table className="data-table min-w-[900px]">
              <thead>
                <tr>
                  <th>Reference / issue</th>
                  <th>Status</th>
                  <th>Severity</th>
                  <th>Department</th>
                  <th>Officer / SLA</th>
                  <th>Priority</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {issues.data.items.map((issue) => {
                  const overdueSla =
                    issue.assignment_sla_due_at && new Date(issue.assignment_sla_due_at).getTime() < Date.now();
                  return (
                    <tr key={issue.id}>
                      <td>
                        <p className="font-mono text-[11px] text-muted-foreground">{issue.public_reference}</p>
                        <p className="max-w-[320px] font-semibold">{issue.title}</p>
                        <p className="text-xs text-muted-foreground">
                          {issue.ward_name ?? "No ward"} · reported {relativeTime(issue.first_reported_at)}
                        </p>
                      </td>
                      <td>
                        <StatusBadge status={issue.status} />
                      </td>
                      <td>
                        <SeverityBadge severity={issue.severity} />
                      </td>
                      <td className="text-xs">{issue.department_name ?? "Manual review"}</td>
                      <td className="text-xs">
                        <p>{issue.assigned_officer_name ?? "Unassigned"}</p>
                        <p className={overdueSla ? "font-semibold text-rose-700" : "text-muted-foreground"}>
                          {issue.assignment_sla_due_at
                            ? `${overdueSla ? "Overdue" : "Due"} ${formatDate(issue.assignment_sla_due_at)}`
                            : "No SLA"}
                        </p>
                      </td>
                      <td className="text-xs font-semibold">
                        {issue.priority_score !== null ? issue.priority_score.toFixed(1) : "—"}
                      </td>
                      <td>
                        <Link to={`/authority/issues/${issue.id}`}>
                          <Button size="sm" variant="outline">
                            Manage
                          </Button>
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Pagination page={issues.data.pagination.page} totalPages={issues.data.pagination.total_pages} onChange={setPage} />
        </>
      ) : (
        <EmptyState title="No complaints in scope" description="Adjust the filters or assignment scope." />
      )}

      <Alert tone="info">
        Service-level targets are internal, configurable operational targets. They are not legally binding deadlines.
        Internal assignment does not mean a complaint was submitted to a real government system.
      </Alert>
    </div>
  );
}
