"use client";

import * as React from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertCircle, Bell, Check, RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch } from "@/lib/api/http";
import { formatUtcTimestamp } from "@/lib/utils/format";
import { ApiError } from "@/types/error";
import type {
  NotificationListResponse,
  NotificationResponse,
} from "@/types/notification";

export default function NotificationsPage() {
  const queryClient = useQueryClient();
  const [selected, setSelected] = React.useState<NotificationResponse | null>(
    null
  );
  const [actionError, setActionError] = React.useState<string | null>(null);

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["notifications"],
    queryFn: () =>
      apiFetch<NotificationListResponse>("/api/notifications?limit=50&offset=0"),
    retry: false,
  });

  const markReadMutation = useMutation({
    mutationFn: (notificationId: string) =>
      apiFetch<NotificationResponse>("/api/notifications/read", {
        method: "POST",
        body: JSON.stringify({ notification_id: notificationId }),
      }),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["notifications"] });
    },
    onError: (err) => {
      setActionError(
        err instanceof ApiError
          ? `${err.status}: ${err.detail || err.title}`
          : "Unable to mark notification as read."
      );
    },
  });

  const items = data?.notifications || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-slate-900">
            Notification centre
          </h1>
          <p className="mt-0.5 text-sm text-slate-600">
            Merchant alerts returned by <code className="font-mono text-xs">GET /notifications</code>.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => void refetch()}>
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </Button>
      </div>

      {actionError ? (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-md border border-rose-200 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-800"
        >
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{actionError}</span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Bell className="h-4 w-4 text-slate-500" />
              Alerts ({data?.total ?? 0})
            </CardTitle>
          </CardHeader>
          <CardContent className="p-0">
            {isLoading ? (
              <div className="p-8 text-center text-sm text-slate-500">
                Loading notifications...
              </div>
            ) : error ? (
              <div className="space-y-3 p-8 text-center">
                <AlertCircle className="mx-auto h-6 w-6 text-amber-600" />
                <p className="text-sm font-medium text-slate-900">
                  Notifications unavailable
                </p>
                <p className="text-xs text-slate-600">
                  {error instanceof ApiError
                    ? `${error.status}: ${error.detail || error.title}`
                    : "Unable to reach backend notification service."}
                </p>
                <Button variant="secondary" size="sm" onClick={() => void refetch()}>
                  Retry
                </Button>
              </div>
            ) : items.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                No notifications for this merchant yet.
              </div>
            ) : (
              <div className="divide-y divide-slate-100">
                {items.map((item) => {
                  const isRead = item.status === "delivered";
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => setSelected(item)}
                      className={`flex w-full items-start justify-between gap-3 px-5 py-4 text-left transition-colors hover:bg-slate-50 ${
                        selected?.id === item.id ? "bg-slate-50" : ""
                      }`}
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-slate-900">
                            {item.event_type}
                          </span>
                          <Badge tone={isRead ? "emerald" : "amber"}>
                            {isRead ? "Read" : item.status}
                          </Badge>
                        </div>
                        <p className="truncate text-sm text-slate-700">
                          {item.title}
                        </p>
                        <p className="font-mono text-[11px] text-slate-500">
                          {item.channel} · {formatUtcTimestamp(item.created_at)}
                        </p>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>Notification detail</CardTitle>
            {selected && selected.status !== "delivered" ? (
              <Button
                variant="secondary"
                size="sm"
                disabled={markReadMutation.isPending}
                onClick={() => markReadMutation.mutate(selected.id)}
              >
                <Check className="h-3.5 w-3.5" />
                Mark as read
              </Button>
            ) : null}
          </CardHeader>
          <CardContent>
            {!selected ? (
              <p className="py-8 text-center text-xs text-slate-500">
                Select a notification to inspect its payload and delivery
                metadata.
              </p>
            ) : (
              <dl className="divide-y divide-slate-100 text-xs">
                <div className="py-2">
                  <dt className="text-slate-500">Title</dt>
                  <dd className="mt-0.5 font-medium text-slate-900">
                    {selected.title}
                  </dd>
                </div>
                <div className="py-2">
                  <dt className="text-slate-500">Body</dt>
                  <dd className="mt-0.5 text-slate-700">{selected.body}</dd>
                </div>
                <div className="flex justify-between py-2">
                  <dt className="text-slate-500">Event type</dt>
                  <dd className="font-mono text-slate-900">
                    {selected.event_type}
                  </dd>
                </div>
                <div className="flex justify-between py-2">
                  <dt className="text-slate-500">Channel</dt>
                  <dd className="font-mono text-slate-900">
                    {selected.channel}
                  </dd>
                </div>
                <div className="flex justify-between py-2">
                  <dt className="text-slate-500">Status</dt>
                  <dd className="font-mono text-slate-900">
                    {selected.status}
                  </dd>
                </div>
                <div className="flex justify-between py-2">
                  <dt className="text-slate-500">Created</dt>
                  <dd className="font-mono text-slate-700">
                    {formatUtcTimestamp(selected.created_at)}
                  </dd>
                </div>
              </dl>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
