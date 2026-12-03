import { useEffect, useRef, useState } from "react";
import { API_BASE } from "@/services/api";

const ISSUE_EVENT_TYPES = [
  "issue.submitted",
  "issue.ai_processing",
  "issue.pending_citizen_confirmation",
  "issue.pending_review",
  "issue.published",
  "issue.assigned",
  "issue.acknowledged",
  "issue.in_progress",
  "issue.resolution_submitted",
  "issue.verification_pending",
  "issue.resolved",
  "issue.reopened",
  "issue.rejected",
  "issue.duplicate",
  "issue.confirmed",
  "issue.evidence_linked",
  "issue.location_changed",
  "issue.severity_changed",
];

export type SSEStatus = "connecting" | "connected" | "reconnecting";

export interface LiveIssueEvent {
  event: string;
  issue_id?: string;
  public_reference?: string;
  title?: string;
  category?: string;
  severity?: string;
  status?: string;
  confirmation_count?: number;
  location?: { lat: number; lon: number } | null;
  updated_at?: string;
  [key: string]: unknown;
}

interface Options {
  enabled?: boolean;
  bbox?: string;
  category?: string;
  onEvent?: (event: LiveIssueEvent) => void;
}

export function useIssueStream({ enabled = true, bbox, category, onEvent }: Options = {}) {
  const [status, setStatus] = useState<SSEStatus>("connecting");
  const [lastEvent, setLastEvent] = useState<LiveIssueEvent | null>(null);
  const callbackRef = useRef(onEvent);
  callbackRef.current = onEvent;

  useEffect(() => {
    if (!enabled || typeof window === "undefined" || typeof EventSource === "undefined") return;
    const params = new URLSearchParams();
    if (bbox) params.set("bbox", bbox);
    if (category) params.set("category", category);
    const url = `${API_BASE}/map/events${params.toString() ? `?${params.toString()}` : ""}`;
    const source = new EventSource(url, { withCredentials: true });
    setStatus("connecting");
    source.onopen = () => setStatus("connected");
    source.onerror = () => setStatus("reconnecting");

    const handlers: Array<[string, EventListener]> = ISSUE_EVENT_TYPES.map((type) => {
      const handler = (raw: Event) => {
        const message = raw as MessageEvent<string>;
        try {
          const parsed = JSON.parse(message.data) as LiveIssueEvent;
          const enriched = { ...parsed, event: parsed.event || type };
          setLastEvent(enriched);
          callbackRef.current?.(enriched);
        } catch {
          /* ignore malformed event */
        }
      };
      source.addEventListener(type, handler);
      return [type, handler];
    });

    return () => {
      for (const [type, handler] of handlers) source.removeEventListener(type, handler);
      source.close();
    };
  }, [enabled, bbox, category]);

  return { status, lastEvent };
}
