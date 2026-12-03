import { type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { AppShell } from "@/layouts/AppShell";
import { useAuth } from "@/contexts/AuthContext";
import HomePage from "@/pages/HomePage";
import MapPage from "@/pages/MapPage";
import IssuesPage from "@/pages/IssuesPage";
import IssueDetailPage from "@/pages/IssueDetailPage";
import ReportPage from "@/pages/ReportPage";
import LoginPage from "@/pages/LoginPage";
import RegisterPage from "@/pages/RegisterPage";
import DashboardPage from "@/pages/DashboardPage";
import AuthorityPage from "@/pages/AuthorityPage";
import AuthorityIssuePage from "@/pages/AuthorityIssuePage";
import OptimizationPage from "@/pages/OptimizationPage";
import AdminPage from "@/pages/AdminPage";
import AnalyticsPage from "@/pages/AnalyticsPage";
import RoutePlannerPage from "@/pages/RoutePlannerPage";
import KnowledgePage from "@/pages/KnowledgePage";
import NotificationsPage from "@/pages/NotificationsPage";
import NotFoundPage from "@/pages/NotFoundPage";

function RequireAuth({ children, roles }: { children: ReactNode; roles?: string[] }) {
  const { user, loading, hasRole } = useAuth();
  const location = useLocation();
  if (loading) return <div className="py-16 text-center text-sm text-muted-foreground">Checking your session…</div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  if (roles && roles.length && !hasRole(...roles)) {
    return (
      <div className="mx-auto max-w-xl py-16 text-center">
        <h1 className="font-display text-2xl font-semibold">Not available for your role</h1>
        <p className="mt-2 text-sm text-muted-foreground">
          This area is restricted to municipal or platform staff accounts.
        </p>
      </div>
    );
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<HomePage />} />
        <Route path="map" element={<MapPage />} />
        <Route path="issues" element={<IssuesPage />} />
        <Route path="issues/:issueId" element={<IssueDetailPage />} />
        <Route path="login" element={<LoginPage />} />
        <Route path="register" element={<RegisterPage />} />
        <Route path="knowledge" element={<KnowledgePage />} />
        <Route path="routes" element={<RoutePlannerPage />} />
        <Route
          path="report"
          element={
            <RequireAuth>
              <ReportPage />
            </RequireAuth>
          }
        />
        <Route
          path="dashboard"
          element={
            <RequireAuth>
              <DashboardPage />
            </RequireAuth>
          }
        />
        <Route
          path="notifications"
          element={
            <RequireAuth>
              <NotificationsPage />
            </RequireAuth>
          }
        />
        <Route
          path="authority"
          element={
            <RequireAuth roles={["MUNICIPAL_OFFICER", "MUNICIPAL_ADMIN", "PLATFORM_ADMIN"]}>
              <AuthorityPage />
            </RequireAuth>
          }
        />
        <Route
          path="authority/issues/:issueId"
          element={
            <RequireAuth roles={["MUNICIPAL_OFFICER", "MUNICIPAL_ADMIN", "PLATFORM_ADMIN"]}>
              <AuthorityIssuePage />
            </RequireAuth>
          }
        />
        <Route
          path="authority/optimization"
          element={
            <RequireAuth roles={["MUNICIPAL_ADMIN", "PLATFORM_ADMIN"]}>
              <OptimizationPage />
            </RequireAuth>
          }
        />
        <Route
          path="admin"
          element={
            <RequireAuth roles={["PLATFORM_ADMIN"]}>
              <AdminPage />
            </RequireAuth>
          }
        />
        <Route
          path="analytics"
          element={
            <RequireAuth roles={["MUNICIPAL_ADMIN", "PLATFORM_ADMIN"]}>
              <AnalyticsPage />
            </RequireAuth>
          }
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
