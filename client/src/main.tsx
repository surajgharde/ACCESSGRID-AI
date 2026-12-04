import { lazy, Suspense } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Route, Routes } from 'react-router'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import '@fontsource-variable/inter'
import '@fontsource-variable/sora'
import './styles.css'
import { LiveRegionHost, RouteAnnouncer, documentTitle } from './a11y'
import { ApiError } from './api'
import { AuthProvider, Guard } from './auth'
import { Home } from './home'
import { Shell } from './shell'
import { ActionLink, ConfirmHost, PageTitle, Spinner } from './ui'
import { admins, staff } from './types'

const LiveMap = lazy(() => import('./live-map'))
const Issues = lazy(() => import('./public').then(module => ({ default: module.Issues })))
const IssueDetail = lazy(() => import('./public').then(module => ({ default: module.IssueDetail })))
const Knowledge = lazy(() => import('./public').then(module => ({ default: module.Knowledge })))
const Account = lazy(() => import('./citizen').then(module => ({ default: module.AccountForm })))
const Dashboard = lazy(() => import('./citizen').then(module => ({ default: module.Dashboard })))
const Notifications = lazy(() => import('./citizen').then(module => ({ default: module.Notifications })))
const Report = lazy(() => import('./report'))
const RoutePlanner = lazy(() => import('./routes-page'))
const Authority = lazy(() => import('./authority').then(module => ({ default: module.Authority })))
const AuthorityIssue = lazy(() => import('./authority').then(module => ({ default: module.AuthorityRecord })))
const Planning = lazy(() => import('./planning'))
const Admin = lazy(() => import('./admin').then(module => ({ default: module.Admin })))
const Analytics = lazy(() => import('./admin').then(module => ({ default: module.Analytics })))

document.title = documentTitle(window.location.pathname)

const client = new QueryClient({ defaultOptions: { queries: { staleTime: 15_000, retry: (count, error) => count < 1 && (!(error instanceof ApiError) || error.status >= 500) } } })

function NotFound() {
  return <main id="main" className="page"><PageTitle tag="404 / NOT FOUND" title="Page not found">The address may have changed, or the record may no longer be available here.</PageTitle><div><ActionLink to="/" variant="primary">Back to home</ActionLink></div></main>
}

createRoot(document.getElementById('root')!).render(
  <QueryClientProvider client={client}><AuthProvider><BrowserRouter><Suspense fallback={<main id="main" className="page"><Spinner>Opening page…</Spinner></main>}><Routes>
    <Route element={<Shell />}>
      <Route index element={<Home />} />
      <Route path="map" element={<LiveMap />} />
      <Route path="issues" element={<Issues />} />
      <Route path="issues/:id" element={<IssueDetail />} />
      <Route path="routes" element={<RoutePlanner />} />
      <Route path="knowledge" element={<Knowledge />} />
      <Route path="login" element={<Account />} />
      <Route path="register" element={<Account register />} />
      <Route element={<Guard />}>
        <Route path="report" element={<Report />} />
        <Route path="dashboard" element={<Dashboard />} />
        <Route path="notifications" element={<Notifications />} />
      </Route>
      <Route element={<Guard roles={staff} />}>
        <Route path="authority" element={<Authority />} />
        <Route path="authority/issues/:id" element={<AuthorityIssue />} />
      </Route>
      <Route element={<Guard roles={admins} />}>
        <Route path="authority/optimization" element={<Planning />} />
        <Route path="analytics" element={<Analytics />} />
      </Route>
      <Route element={<Guard roles={admins} />}>
        <Route path="admin" element={<Admin />} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Route>
  </Routes><RouteAnnouncer/><ConfirmHost/><LiveRegionHost/></Suspense></BrowserRouter></AuthProvider></QueryClientProvider>,
)
