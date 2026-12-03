# ACCESSGRID AI — Client

This is the canonical ACCESSGRID AI client. It has two entry points over one backend and one API contract:

1. **Web:** React 19 + TypeScript + Vite + Tailwind 4 + MapLibre GL + TanStack Query + React Router.
2. **Expo:** a native Expo Go shell in `expo/` that loads the full web app in a WebView. This preserves cookies, CSRF,
   media upload, the map, SSE live updates and every authority/admin workflow without maintaining a second UI.

The previous `frontend/` directory is an alternate early implementation and is not built by Docker Compose.

## Quick start

Backend first (from the repository root):

```bash
docker compose up -d
# backend: http://localhost:8000
# client served by Nginx: http://localhost:8080
```

Or run the web client in development against a local backend:

```bash
cd client
pnpm install
pnpm dev
# web: http://localhost:3000
# /api is proxied to http://localhost:8000 (API_PROXY_TARGET)
```

Useful scripts:

```bash
pnpm dev          # Vite dev server on :3000
pnpm build        # strict TypeScript check + production build
pnpm test         # Vitest unit tests
pnpm test:e2e     # Playwright web smoke tests (browser required)
pnpm expo         # start the Expo shell in client/expo
pnpm expo:web     # Expo web mode (redirects to canonical web client)
pnpm expo:doctor  # validate the Expo project
```

Environment (`client/.env.example`):

| Variable | Meaning |
|---|---|
| `VITE_API_BASE` | API prefix; default `/api/v1` (same-origin proxy) |
| `API_PROXY_TARGET` | Vite dev proxy target; default `http://localhost:8000` |
| `VITE_ALLOWED_HOSTS` | Comma-separated extra Vite host allow-list entries |

Auth uses the backend’s HttpOnly session cookie. The API client obtains a signed CSRF token from `GET /auth/csrf` and
sends it in `X-CSRF-Token` on every unsafe request; tokens are never stored in localStorage.

## Expo shell

```bash
cd client/expo
npm install
npm start
```

Or from `client/`: `pnpm expo`.

Defaults:

- Android emulator: `http://10.0.2.2:8080`
- iOS simulator: `http://localhost:8080`
- Physical phone: open the in-app **⚙** connection editor and enter `http://<computer-LAN-IP>:8080` (Compose) or
  `http://<computer-LAN-IP>:3000` (Vite dev).
- Production: set `EXPO_PUBLIC_WEB_URL=https://...` before starting.

The shell supports Android back navigation, reload, connection editing and error recovery. Camera, photo, microphone and
location usage descriptions are configured in `expo/app.json`. Local cleartext HTTP is enabled for development; use HTTPS
for production deployments.

The Expo shell is intentionally a WebView of the canonical web app, not a second native screen tree. This guarantees
that cookies, CSRF, the MapLibre map, SSE and all municipal workflows behave exactly as they do on the web. The trade-off
is that native-only platform polish (native navigation transitions, native map gestures, OS push notifications) is not
duplicated. A future native rewrite can reuse `src/api.ts` and `src/types.ts`. Native push notifications and native PDF/share sheets are
not implemented; the PDF complaint download is wired for the web UI and may be handled by the system WebView outside the app.

## Wiring notes

- The public map consumes GeoJSON from `/map/issues`, `/map/destinations` and `/map/infrastructure`; SSE event names are
  `issue.*` and `Last-Event-ID` is handled by the browser automatically.
- The report wizard handles asynchronous AI analysis (`SUBMITTED`/`AI_PROCESSING`), the exact draft envelope from
  `GET /reports/{id}/draft`, corrections, duplicate selection, confirmation and retry after `AI_FAILED`.
- Authority edge-link decisions use the backend-returned link ID; comments use the backend `body` field; report links use
  `link_type` + `notes`; officer provisioning uses `temporary_password`.
- Notifications read the backend’s `{ unread }` count contract.
- Never fabricate success, costs, coordinates or accessibility. All disclaimers from the backend are rendered.

## Validation

```bash
pnpm build
pnpm test
pnpm test:e2e
cd expo && npx tsc --noEmit && npx expo-doctor && npx expo export --platform web
```
