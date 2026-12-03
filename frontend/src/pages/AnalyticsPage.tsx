import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, errorMessage } from "@/services/api";
import { Card, SectionTitle } from "@/components/ui/Card";
import { Alert } from "@/components/ui/Feedback";
import { Spinner } from "@/components/ui/Button";
import { Button } from "@/components/ui/Button";
import { titleCase } from "@/lib/utils";
import type { AnalyticsSummary } from "@/types/api";

interface CategoryItem {
  category: string;
  subcategory: string;
  active_issues: number;
  severity_weight_sum: number;
}
interface WardItem {
  ward_id: string;
  ward_name: string;
  issues?: number;
  active_issues: number;
  severity_weight_sum: number;
}
interface DepartmentItem {
  department_id: string;
  department_name: string;
  active_issues: number;
  pending_assignments: number;
  accepted_assignments: number;
}
interface BudgetResponse {
  plans: Array<Record<string, unknown>>;
  totals: Record<string, unknown>;
}
interface AccessibilityResponse {
  recorded: Record<string, unknown>;
  simulated: Record<string, unknown>;
}

export default function AnalyticsPage() {
  const [includeDemo, setIncludeDemo] = useState(false);
  const summary = useQuery({
    queryKey: ["analytics-summary", includeDemo],
    queryFn: () => apiFetch<AnalyticsSummary>("/analytics/summary", { query: { include_demo: includeDemo } }),
  });
  const categories = useQuery({
    queryKey: ["analytics-categories", includeDemo],
    queryFn: () => apiFetch<{ items: CategoryItem[] }>("/analytics/categories", { query: { include_demo: includeDemo } }),
  });
  const wards = useQuery({
    queryKey: ["analytics-jurisdictions", includeDemo],
    queryFn: () => apiFetch<{ items: WardItem[] }>("/analytics/jurisdictions", { query: { include_demo: includeDemo } }),
  });
  const departments = useQuery({
    queryKey: ["analytics-departments", includeDemo],
    queryFn: () => apiFetch<{ items: DepartmentItem[] }>("/analytics/departments", { query: { include_demo: includeDemo } }),
  });
  const hotspots = useQuery({
    queryKey: ["analytics-hotspots", includeDemo],
    queryFn: () => apiFetch<{ items: WardItem[] }>("/analytics/hotspots", { query: { include_demo: includeDemo } }),
  });
  const budget = useQuery({
    queryKey: ["analytics-budget", includeDemo],
    queryFn: () => apiFetch<BudgetResponse>("/analytics/budget-utilization", { query: { include_demo: includeDemo } }),
  });
  const accessibility = useQuery({
    queryKey: ["analytics-accessibility", includeDemo],
    queryFn: () =>
      apiFetch<AccessibilityResponse>("/analytics/accessibility-improvements", {
        query: { include_demo: includeDemo },
      }),
  });

  const maxCategory = Math.max(1, ...(categories.data?.items.map((item) => item.active_issues) ?? [1]));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <SectionTitle
          eyebrow="Administrative analytics"
          title="Operational evidence, not vanity metrics"
          description="Recorded results are separated from simulated repair outcomes. Overdue assignments use internal configurable targets, not legal deadlines."
        />
        <label className="flex items-center gap-2 rounded-xl border border-border bg-white px-3 py-2 text-sm">
          <input
            type="checkbox"
            checked={includeDemo}
            onChange={(event) => setIncludeDemo(event.target.checked)}
            className="h-4 w-4 rounded border-border text-primary"
          />
          Include synthetic demo records
        </label>
      </div>

      {summary.isError ? <Alert tone="error">{errorMessage(summary.error)}</Alert> : null}
      {summary.isLoading ? (
        <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
          <Spinner className="h-4 w-4" /> Calculating operational metrics…
        </div>
      ) : summary.data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {[
              ["Active issues", summary.data.totals.active_issues],
              ["Resolved issues", summary.data.totals.resolved_issues],
              ["Reopened issues", summary.data.totals.reopened_issue_count],
              ["Overdue assignments", summary.data.totals.overdue_assignments],
              ["Avg resolution (hours)", summary.data.rates.average_resolution_hours ?? "—"],
              [
                "Verified resolution rate",
                `${Math.round(Number(summary.data.rates.verified_resolution_rate ?? 0) * 100)}%`,
              ],
              ["Reopened rate", `${Math.round(Number(summary.data.rates.reopened_issue_rate ?? 0) * 100)}%`],
              ["Data scope", String(summary.data.meta.data_scope ?? "").replace(/_/g, " ")],
            ].map(([label, value]) => (
              <Card key={String(label)}>
                <p className="label">{String(label)}</p>
                <p className="mt-1 font-display text-2xl font-semibold">{String(value)}</p>
              </Card>
            ))}
          </div>
          <p className="text-xs text-muted-foreground">{String(summary.data.meta.disclaimer ?? "")}</p>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <h2 className="font-display text-lg font-semibold">Active issues by category</h2>
              <div className="mt-3 space-y-2">
                {Object.entries(summary.data.active_by_category).map(([category, count]) => (
                  <div key={category}>
                    <div className="flex justify-between text-xs">
                      <span>{titleCase(category)}</span>
                      <span className="font-semibold">{count}</span>
                    </div>
                    <div className="mt-1 h-2 overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full bg-gradient-to-r from-civic-500 to-civic-700"
                        style={{ width: `${Math.min(100, (count / maxCategory) * 100)}%` }}
                      />
                    </div>
                  </div>
                ))}
                {!Object.keys(summary.data.active_by_category).length ? (
                  <p className="text-sm text-muted-foreground">No active issues in this scope.</p>
                ) : null}
              </div>
            </Card>

            <Card>
              <h2 className="font-display text-lg font-semibold">Priority hotspots</h2>
              <div className="mt-3 space-y-2">
                {(hotspots.data?.items ?? []).map((ward) => (
                  <div key={ward.ward_id} className="flex items-center justify-between rounded-lg border border-border/60 p-2 text-sm">
                    <span>{ward.ward_name}</span>
                    <span className="chip">
                      {ward.active_issues} active · weight {ward.severity_weight_sum}
                    </span>
                  </div>
                ))}
                {!hotspots.data?.items.length ? <p className="text-sm text-muted-foreground">No hotspots yet.</p> : null}
              </div>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <h2 className="font-display text-lg font-semibold">Department workload</h2>
              <div className="mt-3 overflow-x-auto">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Department</th>
                      <th>Active</th>
                      <th>Pending</th>
                      <th>Accepted</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(departments.data?.items ?? []).map((item) => (
                      <tr key={item.department_id}>
                        <td>{item.department_name}</td>
                        <td>{item.active_issues}</td>
                        <td>{item.pending_assignments}</td>
                        <td>{item.accepted_assignments}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card>
              <h2 className="font-display text-lg font-semibold">Ward coverage</h2>
              <div className="mt-3 max-h-64 space-y-1 overflow-y-auto scrollbar-thin text-sm">
                {(wards.data?.items ?? []).map((ward) => (
                  <div key={ward.ward_id} className="flex items-center justify-between">
                    <span>{ward.ward_name}</span>
                    <span className="text-muted-foreground">
                      {ward.issues} issues · {ward.active_issues} active
                    </span>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <h2 className="font-display text-lg font-semibold">Repair budget utilisation</h2>
              <p className="mt-1 text-xs text-muted-foreground">
                Costs are user-provided estimates. No fabricated repairs are included.
              </p>
              <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
                {Object.entries(budget.data?.totals ?? {}).map(([key, value]) => (
                  <div key={key} className="rounded-lg bg-muted/50 p-2">
                    <p className="label">{titleCase(key)}</p>
                    <p className="mt-0.5 font-semibold">{String(value)}</p>
                  </div>
                ))}
              </div>
            </Card>

            <Card>
              <h2 className="font-display text-lg font-semibold">Accessibility improvements</h2>
              <p className="mt-1 text-xs text-muted-foreground">Recorded decisions separated from simulated graph outcomes.</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-900">
                  <p className="font-semibold uppercase tracking-wide">Recorded</p>
                  <pre className="mt-1 whitespace-pre-wrap font-sans">
                    {JSON.stringify(accessibility.data?.recorded ?? {}, null, 2)}
                  </pre>
                </div>
                <div className="rounded-xl border border-sky-200 bg-sky-50 p-3 text-xs text-sky-900">
                  <p className="font-semibold uppercase tracking-wide">Simulated</p>
                  <pre className="mt-1 whitespace-pre-wrap font-sans">
                    {JSON.stringify(accessibility.data?.simulated ?? {}, null, 2)}
                  </pre>
                </div>
              </div>
            </Card>
          </div>

          <Card>
            <h2 className="font-display text-lg font-semibold">Category detail</h2>
            <div className="mt-3 overflow-x-auto">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Category</th>
                    <th>Subcategory</th>
                    <th>Active issues</th>
                    <th>Severity weight</th>
                  </tr>
                </thead>
                <tbody>
                  {(categories.data?.items ?? []).map((item) => (
                    <tr key={`${item.category}-${item.subcategory}`}>
                      <td>{titleCase(item.category)}</td>
                      <td>{titleCase(item.subcategory)}</td>
                      <td>{item.active_issues}</td>
                      <td>{item.severity_weight_sum}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      ) : (
        <Alert tone="warning">Analytics require a municipal or platform administrator account.</Alert>
      )}
    </div>
  );
}
