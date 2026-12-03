type ClassValue =
  | string
  | false
  | null
  | undefined
  | Record<string, boolean>
  | ClassValue[];

export function cn(...inputs: ClassValue[]): string {
  const classes: string[] = [];
  for (const input of inputs) {
    if (!input) continue;
    if (typeof input === "string") {
      classes.push(input);
    } else if (Array.isArray(input)) {
      const nested = cn(...input);
      if (nested) classes.push(nested);
    } else if (typeof input === "object") {
      for (const [key, enabled] of Object.entries(input)) {
        if (enabled) classes.push(key);
      }
    }
  }
  return classes.join(" ");
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function formatDay(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleDateString(undefined, {
    day: "2-digit",
    month: "short",
    year: "numeric",
  });
}

export function titleCase(value: string | null | undefined): string {
  if (!value) return "";
  return value
    .toLowerCase()
    .replace(/_/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

export function statusTone(status: string): string {
  switch (status) {
    case "PUBLISHED":
      return "bg-civic-100 text-civic-800 border-civic-200";
    case "RESOLVED":
      return "bg-emerald-100 text-emerald-800 border-emerald-200";
    case "REOPENED":
    case "REJECTED":
      return "bg-rose-100 text-rose-800 border-rose-200";
    case "ASSIGNED":
    case "ACKNOWLEDGED":
    case "IN_PROGRESS":
      return "bg-amber-100 text-amber-800 border-amber-200";
    case "RESOLUTION_SUBMITTED":
    case "VERIFICATION_PENDING":
      return "bg-sky-100 text-sky-800 border-sky-200";
    case "PENDING_REVIEW":
    case "PENDING_CITIZEN_CONFIRMATION":
      return "bg-violet-100 text-violet-800 border-violet-200";
    case "AI_FAILED":
    case "FAILED":
      return "bg-rose-100 text-rose-800 border-rose-200";
    default:
      return "bg-slate-100 text-slate-700 border-slate-200";
  }
}

export function severityTone(severity: string): string {
  switch (severity) {
    case "CRITICAL":
      return "bg-rose-600 text-white border-rose-600";
    case "HIGH":
      return "bg-orange-100 text-orange-900 border-orange-200";
    case "MEDIUM":
      return "bg-amber-100 text-amber-900 border-amber-200";
    case "LOW":
      return "bg-sky-100 text-sky-900 border-sky-200";
    default:
      return "bg-slate-100 text-slate-700 border-slate-200";
  }
}

export function relativeTime(value: string | null | undefined): string {
  if (!value) return "unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "unknown";
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 60) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  const days = Math.round(hours / 24);
  if (days < 30) return `${days} d ago`;
  const months = Math.round(days / 30);
  if (months < 12) return `${months} mo ago`;
  return `${Math.round(months / 12)} y ago`;
}

export function initials(name: string | null | undefined): string {
  if (!name) return "AG";
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

export function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function debounce<T extends (...args: never[]) => void>(fn: T, waitMs: number): (...args: Parameters<T>) => void {
  let timer: ReturnType<typeof setTimeout> | null = null;
  return (...args: Parameters<T>) => {
    if (timer) clearTimeout(timer);
    timer = setTimeout(() => fn(...args), waitMs);
  };
}

export function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.match(new RegExp(`(?:^|; )${name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : null;
}

export function humanizeBoolean(value: boolean | null | undefined): string {
  if (value === true) return "Yes";
  if (value === false) return "No";
  return "Unknown";
}
