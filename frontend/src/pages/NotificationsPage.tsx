import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiFetch, errorMessage } from "@/services/api";
import { Button, Spinner } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Alert, EmptyState, Pagination } from "@/components/ui/Feedback";
import { formatDate } from "@/lib/utils";
import type { Notification, Page } from "@/types/api";

export default function NotificationsPage() {
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const [unreadOnly, setUnreadOnly] = useState(false);

  const notifications = useQuery({
    queryKey: ["notifications", page, unreadOnly],
    queryFn: () => apiFetch<Page<Notification>>("/notifications", { query: { page, page_size: 20, unread_only: unreadOnly } }),
  });

  const markRead = useMutation({
    mutationFn: (id: string) => apiFetch(`/notifications/${id}/read`, { method: "POST" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["notifications"] });
      await queryClient.invalidateQueries({ queryKey: ["notifications-unread"] });
    },
  });

  const markAll = useMutation({
    mutationFn: () => apiFetch("/notifications/read-all", { method: "POST" }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["notifications"] });
      await queryClient.invalidateQueries({ queryKey: ["notifications-unread"] });
    },
  });

  return (
    <div className="mx-auto max-w-4xl space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="label text-primary">In-app updates</p>
          <h1 className="mt-1 font-display text-2xl font-semibold">Notifications</h1>
        </div>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2 text-sm text-muted-foreground">
            <input
              type="checkbox"
              checked={unreadOnly}
              onChange={(event) => {
                setUnreadOnly(event.target.checked);
                setPage(1);
              }}
              className="h-4 w-4 rounded border-border text-primary"
            />
            Unread only
          </label>
          <Button variant="outline" size="sm" onClick={() => markAll.mutate()} loading={markAll.isPending}>
            Mark all read
          </Button>
        </div>
      </div>

      {notifications.isError ? <Alert tone="error">{errorMessage(notifications.error)}</Alert> : null}
      {notifications.isLoading ? (
        <div className="flex items-center gap-2 py-10 text-sm text-muted-foreground">
          <Spinner className="h-4 w-4" /> Loading notifications…
        </div>
      ) : notifications.data?.items.length ? (
        <div className="space-y-3">
          {notifications.data.items.map((notification) => (
            <Card key={notification.id} className={notification.read_at ? undefined : "border-civic-200 bg-civic-50/40"}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                    {notification.type.replace(/_/g, " ")}
                  </p>
                  <h2 className="mt-1 font-display text-base font-semibold">{notification.title}</h2>
                  <p className="mt-1 text-sm text-muted-foreground">{notification.body}</p>
                  <p className="mt-2 text-xs text-muted-foreground">{formatDate(notification.created_at)}</p>
                </div>
                {!notification.read_at ? (
                  <Button size="sm" variant="outline" onClick={() => markRead.mutate(notification.id)}>
                    Mark read
                  </Button>
                ) : (
                  <span className="chip">Read</span>
                )}
              </div>
            </Card>
          ))}
          <Pagination
            page={notifications.data.pagination.page}
            totalPages={notifications.data.pagination.total_pages}
            onChange={setPage}
          />
        </div>
      ) : (
        <EmptyState title="No notifications" description="Updates about reports, assignments and verified repairs will appear here." />
      )}
    </div>
  );
}
