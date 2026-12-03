import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, errorMessage } from "@/services/api";
import { Button, Spinner } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, EmptyState, Pagination, SeverityBadge, StatusBadge } from "@/components/ui/Feedback";
import { Input, Select } from "@/components/ui/Field";
import { formatDay, relativeTime, titleCase } from "@/lib/utils";
import type { Issue, Page } from "@/types/api";

const CATEGORIES = ["", "ROAD", "PEDESTRIAN", "SANITATION", "WATER_AND_DRAINAGE", "PUBLIC_INFRASTRUCTURE", "OTHER"];
const SEVERITIES = ["", "CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"];
const STATUSES = ["", "PUBLISHED", "ASSIGNED", "IN_PROGRESS", "VERIFICATION_PENDING", "RESOLVED", "REOPENED"];

export default function IssuesPage() {
  const [page, setPage] = useState(1);
  const [category, setCategory] = useState("");
  const [severity, setSeverity] = useState("");
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [submittedSearch, setSubmittedSearch] = useState("");

  const query = useQuery({
    queryKey: ["public-issues", page, category, severity, status, submittedSearch],
    queryFn: () =>
      apiFetch<Page<Issue>>("/issues", {
        query: {
          page,
          page_size: 12,
          category: category || undefined,
          severity: severity || undefined,
          status: status || undefined,
          search: submittedSearch || undefined,
        },
      }),
    placeholderData: (previous) => previous,
  });

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="label text-primary">Public civic record</p>
          <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">Infrastructure issues</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {query.data?.pagination.total ?? "—"} public observations. Every issue keeps its status history.
          </p>
        </div>
        <Link to="/map">
          <Button variant="outline">Open live map</Button>
        </Link>
      </div>

      <Card className="grid gap-3 md:grid-cols-[1fr_auto_auto_auto]">
        <form
          className="flex gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setPage(1);
            setSubmittedSearch(search.trim());
          }}
        >
          <Input
            placeholder="Search title or reference…"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search issues"
          />
          <Button type="submit" variant="subtle">
            Search
          </Button>
        </form>
        <Select
          aria-label="Category"
          value={category}
          onChange={(event) => {
            setCategory(event.target.value);
            setPage(1);
          }}
        >
          {CATEGORIES.map((item) => (
            <option key={item || "all"} value={item}>
              {item ? titleCase(item) : "All categories"}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Severity"
          value={severity}
          onChange={(event) => {
            setSeverity(event.target.value);
            setPage(1);
          }}
        >
          {SEVERITIES.map((item) => (
            <option key={item || "all"} value={item}>
              {item || "All severities"}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Status"
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setPage(1);
          }}
        >
          {STATUSES.map((item) => (
            <option key={item || "all"} value={item}>
              {item ? titleCase(item) : "All public statuses"}
            </option>
          ))}
        </Select>
      </Card>

      {query.isError ? <Alert tone="error">{errorMessage(query.error)}</Alert> : null}
      {query.isLoading ? (
        <div className="flex items-center gap-2 py-14 text-sm text-muted-foreground">
          <Spinner className="h-4 w-4" /> Loading public issues…
        </div>
      ) : query.data?.items.length ? (
        <>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {query.data.items.map((issue) => (
              <Link key={issue.id} to={`/issues/${issue.id}`} className="group">
                <Card className="flex h-full flex-col transition group-hover:-translate-y-0.5 group-hover:border-civic-300">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={issue.status} />
                    <SeverityBadge severity={issue.severity} />
                    {issue.is_demo ? <span className="chip">DEMO</span> : null}
                  </div>
                  <p className="mt-3 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    {issue.public_reference} · {titleCase(issue.category)}
                  </p>
                  <h2 className="mt-1 font-display text-lg font-semibold leading-snug">{issue.title}</h2>
                  <p className="mt-2 line-clamp-3 text-sm leading-relaxed text-muted-foreground">{issue.description}</p>
                  <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-4 text-xs text-muted-foreground">
                    <span>{issue.ward_name ?? "Unassigned ward"}</span>
                    <span>{issue.confirmation_count} confirmation(s)</span>
                  </div>
                  <div className="mt-2 flex items-center justify-between border-t border-border/60 pt-2 text-xs text-muted-foreground">
                    <span>Reported {formatDay(issue.first_reported_at)}</span>
                    <span>Verified {relativeTime(issue.last_verified_at)}</span>
                  </div>
                </Card>
              </Link>
            ))}
          </div>
          <Pagination
            page={query.data.pagination.page}
            totalPages={query.data.pagination.total_pages}
            onChange={setPage}
          />
        </>
      ) : (
        <EmptyState
          title="No public issues match these filters"
          description="Try a different category, severity or search term. Only moderated public issues are listed."
          action={
            <Button variant="outline" onClick={() => { setCategory(""); setSeverity(""); setStatus(""); setSearch(""); setSubmittedSearch(""); }}>
              Clear filters
            </Button>
          }
        />
      )}
    </div>
  );
}
