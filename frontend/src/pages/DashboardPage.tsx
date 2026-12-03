import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { apiFetch, errorMessage } from "@/services/api";
import { Button, Spinner } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, EmptyState, Pagination, StatusBadge } from "@/components/ui/Feedback";
import { Field, Select } from "@/components/ui/Field";
import { formatDate, titleCase } from "@/lib/utils";
import type { MobilityProfile, Notification, Page, Report } from "@/types/api";

export default function DashboardPage() {
  const { user, refresh } = useAuth();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [profileType, setProfileType] = useState<MobilityProfile>(
    (user?.mobility_profiles?.find((profile) => profile.is_default)?.profile_type as MobilityProfile) ?? "GENERAL",
  );

  const reports = useQuery({
    queryKey: ["my-reports", page],
    queryFn: () => apiFetch<Page<Report>>("/reports/me", { query: { page, page_size: 8 } }),
  });

  const notifications = useQuery({
    queryKey: ["notifications-preview"],
    queryFn: () => apiFetch<Page<Notification>>("/notifications", { query: { page: 1, page_size: 5 } }),
  });

  const saveProfile = useMutation({
    mutationFn: () =>
      apiFetch("/auth/mobility-profile", {
        method: "PUT",
        body: { profile_type: profileType, preferences: {}, is_default: true },
      }),
    onSuccess: async () => {
      await refresh();
    },
  });

  const markRead = useMutation({
    mutationFn: (id: string) => apiFetch(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["notifications-preview"] });
      await queryClient.invalidateQueries({ queryKey: ["notifications-unread"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="label text-primary">Citizen dashboard</p>
          <h1 className="mt-1 font-display text-2xl font-semibold md:text-3xl">Hello, {user?.full_name?.split(" ")[0]}</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            Track your reports, review AI drafts and keep your accessibility preferences current.
          </p>
        </div>
        <div className="flex gap-2">
          <Link to="/report">
            <Button>New report</Button>
          </Link>
          <Link to="/map">
            <Button variant="outline">Live map</Button>
          </Link>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_330px]">
        <div className="space-y-4">
          <Card>
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-semibold">My reports</h2>
              <span className="text-xs text-muted-foreground">{reports.data?.pagination.total ?? "—"} total</span>
            </div>
            {reports.isLoading ? (
              <div className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
                <Spinner className="h-4 w-4" /> Loading your reports…
              </div>
            ) : reports.data?.items.length ? (
              <div className="mt-3 divide-y divide-border/60">
                {reports.data.items.map((report) => (
                  <div key={report.id} className="py-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge status={report.status} />
                      {report.is_demo ? <span className="chip">DEMO</span> : null}
                      <span className="text-xs text-muted-foreground">{formatDate(report.created_at)}</span>
                    </div>
                    <p className="mt-1 font-medium">{report.title ?? report.description?.slice(0, 80) ?? "Report draft"}</p>
                    <p className="mt-0.5 line-clamp-2 text-sm text-muted-foreground">{report.description}</p>
                    {report.latest_analysis?.status === "FAILED" ? (
                      <p className="mt-1 text-xs text-rose-700">
                        Analysis failed: {report.latest_analysis.error_message ?? report.latest_analysis.error_code}
                      </p>
                    ) : null}
                    {report.status === "PENDING_CITIZEN_CONFIRMATION" ? (
                      <p className="mt-1 text-xs font-medium text-amber-800">
                        AI draft ready — open the report flow to review and confirm.
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            ) : (
              <div className="py-6">
                <EmptyState
                  title="No reports yet"
                  description="Start with a photo, a short video, an audio note or a written description."
                  action={
                    <Link to="/report">
                      <Button>Report an issue</Button>
                    </Link>
                  }
                />
              </div>
            )}
            {reports.data ? (
              <Pagination
                page={reports.data.pagination.page}
                totalPages={reports.data.pagination.total_pages}
                onChange={setPage}
              />
            ) : null}
          </Card>

          <Card>
            <div className="flex items-center justify-between">
              <h2 className="font-display text-lg font-semibold">Recent notifications</h2>
              <Link to="/notifications" className="link text-xs">
                View all
              </Link>
            </div>
            {notifications.data?.items.length ? (
              <ul className="mt-3 space-y-2">
                {notifications.data.items.map((notification) => (
                  <li
                    key={notification.id}
                    className={`rounded-xl border p-3 ${
                      notification.read_at ? "border-border/60" : "border-civic-200 bg-civic-50/50"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold">{notification.title}</p>
                        <p className="mt-0.5 text-xs text-muted-foreground">{notification.body}</p>
                      </div>
                      {!notification.read_at ? (
                        <button
                          className="text-[10px] font-bold uppercase tracking-wide text-primary"
                          onClick={() => markRead.mutate(notification.id)}
                        >
                          Read
                        </button>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-3 text-sm text-muted-foreground">No notifications yet.</p>
            )}
          </Card>
        </div>

        <div className="space-y-4">
          <Card>
            <h2 className="font-display text-lg font-semibold">Default mobility profile</h2>
            <p className="mt-1 text-xs text-muted-foreground">
              Used to pre-select route planning. You can change it for any individual journey.
            </p>
            <Field label="Profile" className="mt-3">
              <Select value={profileType} onChange={(event) => setProfileType(event.target.value as MobilityProfile)}>
                <option value="GENERAL">General pedestrian</option>
                <option value="WHEELCHAIR">Wheelchair user</option>
                <option value="ELDERLY">Elderly pedestrian</option>
                <option value="STROLLER">Parent using stroller</option>
              </Select>
            </Field>
            <Button className="mt-3 w-full" variant="outline" loading={saveProfile.isPending} onClick={() => saveProfile.mutate()}>
              Save preference
            </Button>
            {saveProfile.isSuccess ? <p className="mt-2 text-xs font-medium text-emerald-700">Preference saved.</p> : null}
            {saveProfile.isError ? <p className="mt-2 text-xs text-rose-700">{errorMessage(saveProfile.error)}</p> : null}
          </Card>

          <Card>
            <h2 className="font-display text-lg font-semibold">Your account</h2>
            <dl className="mt-2 space-y-2 text-sm">
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Email</dt>
                <dd className="truncate font-medium">{user?.email}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Roles</dt>
                <dd className="font-medium">{user?.roles.map(titleCase).join(", ")}</dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-muted-foreground">Account type</dt>
                <dd className="font-medium">{user?.is_demo ? "Demo (synthetic)" : "Standard"}</dd>
              </div>
            </dl>
          </Card>

          <Alert tone="info" title="Privacy reminder">
            Raw uploads stay private. Approved public evidence is a separate moderation decision. Reporter identity is
            never shown on the public map.
          </Alert>
        </div>
      </div>
    </div>
  );
}
