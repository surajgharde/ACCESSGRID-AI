import { useState } from "react";
import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "@/contexts/AuthContext";
import { apiFetch, errorMessage } from "@/services/api";
import { Button } from "@/components/ui/Button";
import { cn, initials } from "@/lib/utils";

function Logo() {
  return (
    <Link to="/" className="group flex items-center gap-2.5">
      <span className="relative flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-sm">
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8">
          <path d="M4 19h16M6 19V9l6-4 6 4v10M9 19v-5h6v5" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M9 9h.01M15 9h.01" strokeLinecap="round" />
        </svg>
        <span className="absolute -right-1 -top-1 h-2.5 w-2.5 rounded-full bg-secondary ring-2 ring-white" />
      </span>
      <span className="leading-tight">
        <span className="block font-display text-[15px] font-bold tracking-tight text-foreground">
          ACCESSGRID <span className="text-primary">AI</span>
        </span>
        <span className="block text-[10px] font-medium uppercase tracking-[0.18em] text-muted-foreground">
          Civic infrastructure intelligence
        </span>
      </span>
    </Link>
  );
}

const publicLinks = [
  { to: "/map", label: "Live map" },
  { to: "/issues", label: "Issues" },
  { to: "/routes", label: "Accessible routes" },
  { to: "/knowledge", label: "Civic sources" },
];

function NavItem({ to, label, onClick }: { to: string; label: string; onClick?: () => void }) {
  return (
    <NavLink
      to={to}
      onClick={onClick}
      className={({ isActive }) =>
        cn(
          "rounded-lg px-3 py-2 text-sm font-medium transition",
          isActive ? "bg-civic-50 text-primary" : "text-muted-foreground hover:bg-muted/70 hover:text-foreground",
        )
      }
    >
      {label}
    </NavLink>
  );
}

export function AppShell() {
  const { user, loading, logout, hasRole } = useAuth();
  const navigate = useNavigate();
  const [menuOpen, setMenuOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const notifications = useQuery({
    queryKey: ["notifications-unread", user?.id],
    queryFn: () => apiFetch<{ unread: number }>("/notifications/unread-count"),
    enabled: Boolean(user),
    refetchInterval: 30_000,
  });

  const handleLogout = async () => {
    setBusy(true);
    try {
      await logout();
      navigate("/");
    } finally {
      setBusy(false);
      setMenuOpen(false);
    }
  };

  const staff = hasRole("MUNICIPAL_OFFICER", "MUNICIPAL_ADMIN", "PLATFORM_ADMIN");
  const admin = hasRole("MUNICIPAL_ADMIN", "PLATFORM_ADMIN");
  const platform = hasRole("PLATFORM_ADMIN");

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-40 border-b border-border/70 bg-background/90 backdrop-blur">
        <div className="mx-auto flex h-16 w-full max-w-[1500px] items-center gap-4 px-4 sm:px-6">
          <Logo />
          <nav className="ml-4 hidden items-center gap-1 lg:flex" aria-label="Primary">
            {publicLinks.map((link) => (
              <NavItem key={link.to} {...link} />
            ))}
            {user ? <NavItem to="/report" label="Report an issue" /> : null}
            {staff ? <NavItem to="/authority" label="Authority" /> : null}
            {admin ? <NavItem to="/authority/optimization" label="Repair planning" /> : null}
            {platform ? <NavItem to="/admin" label="Admin" /> : null}
          </nav>
          <div className="ml-auto flex items-center gap-2">
            {user ? (
              <>
                <Link
                  to="/notifications"
                  className="relative flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-white text-muted-foreground transition hover:text-foreground"
                  aria-label="Notifications"
                >
                  <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8">
                    <path d="M15 17h5l-1.4-1.4A2 2 0 0118 14.2V10a6 6 0 10-12 0v4.2c0 .5-.2 1-.6 1.4L4 17h5m6 0a3 3 0 11-6 0" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                  {notifications.data?.unread ? (
                    <span className="absolute -right-1 -top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-secondary px-1 text-[10px] font-bold text-secondary-foreground">
                      {notifications.data.unread > 9 ? "9+" : notifications.data.unread}
                    </span>
                  ) : null}
                </Link>
                <Link
                  to="/dashboard"
                  className="hidden items-center gap-2 rounded-lg border border-border bg-white px-2.5 py-1.5 text-left sm:flex"
                >
                  <span className="flex h-6 w-6 items-center justify-center rounded-full bg-civic-100 text-[10px] font-bold text-civic-800">
                    {initials(user.full_name)}
                  </span>
                  <span className="max-w-[130px] truncate text-xs font-semibold text-foreground">{user.full_name}</span>
                  {user.is_demo ? (
                    <span className="rounded bg-secondary/15 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-saffron-600">
                      Demo
                    </span>
                  ) : null}
                </Link>
                <Button variant="outline" size="sm" onClick={handleLogout} loading={busy} className="hidden sm:inline-flex">
                  Sign out
                </Button>
              </>
            ) : (
              <>
                <Link to="/login" className="hidden text-sm font-semibold text-muted-foreground hover:text-foreground sm:block">
                  Sign in
                </Link>
                <Link
                  to="/register"
                  className="inline-flex h-9 items-center rounded-lg bg-primary px-3.5 text-sm font-semibold text-primary-foreground shadow-sm hover:bg-civic-700"
                >
                  Join
                </Link>
              </>
            )}
            <button
              type="button"
              className="flex h-9 w-9 items-center justify-center rounded-lg border border-border bg-white lg:hidden"
              onClick={() => setMenuOpen((open) => !open)}
              aria-label="Toggle navigation"
              aria-expanded={menuOpen}
            >
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8">
                {menuOpen ? (
                  <path d="M6 6l12 12M18 6L6 18" strokeLinecap="round" />
                ) : (
                  <path d="M4 7h16M4 12h16M4 17h16" strokeLinecap="round" />
                )}
              </svg>
            </button>
          </div>
        </div>
        {menuOpen ? (
          <div className="border-t border-border/70 bg-background px-4 pb-4 pt-2 lg:hidden">
            <div className="flex flex-col gap-1">
              {publicLinks.map((link) => (
                <NavItem key={link.to} {...link} onClick={() => setMenuOpen(false)} />
              ))}
              {user ? <NavItem to="/report" label="Report an issue" onClick={() => setMenuOpen(false)} /> : null}
              {user ? <NavItem to="/dashboard" label="Dashboard" onClick={() => setMenuOpen(false)} /> : null}
              {staff ? <NavItem to="/authority" label="Authority" onClick={() => setMenuOpen(false)} /> : null}
              {admin ? (
                <NavItem to="/authority/optimization" label="Repair planning" onClick={() => setMenuOpen(false)} />
              ) : null}
              {platform ? <NavItem to="/admin" label="Admin" onClick={() => setMenuOpen(false)} /> : null}
              {user ? (
                <button
                  className="mt-2 rounded-lg border border-border px-3 py-2 text-left text-sm font-semibold text-rose-700"
                  onClick={handleLogout}
                >
                  Sign out
                </button>
              ) : (
                <Link
                  to="/login"
                  onClick={() => setMenuOpen(false)}
                  className="mt-2 rounded-lg border border-border px-3 py-2 text-sm font-semibold"
                >
                  Sign in
                </Link>
              )}
            </div>
          </div>
        ) : null}
      </header>

      <main className="mx-auto w-full max-w-[1500px] flex-1 px-4 py-6 sm:px-6 lg:py-8">
        {loading ? (
          <div className="flex min-h-[40vh] items-center justify-center text-sm text-muted-foreground">
            Checking your session…
          </div>
        ) : (
          <Outlet />
        )}
      </main>

      <footer className="border-t border-border/70 bg-white/60">
        <div className="mx-auto flex w-full max-w-[1500px] flex-col gap-3 px-4 py-6 text-xs text-muted-foreground sm:px-6 md:flex-row md:items-center md:justify-between">
          <p>
            ACCESSGRID AI is a civic decision-support prototype. It does not guarantee route safety or accessibility and
            is not an official government system.
          </p>
          <p className="shrink-0">
            Pedestrian data © OpenStreetMap contributors (ODbL). Demo records are explicitly marked.
          </p>
        </div>
      </footer>
    </div>
  );
}
