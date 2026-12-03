# ACCESSGRID AI — Expo shell

This is the Expo Go / native shell for the ACCESSGRID AI web application. It intentionally wraps the **canonical web
client** in a native WebView instead of duplicating every screens in React Native. That keeps one implementation of the
map, report wizard, authority workflows, CSRF/session cookies, media uploads and SSE live updates.

## What works

- Full citizen, public-map, routing, knowledge, authority, repair-planning, analytics and admin UI from the web app.
- Server-side session cookies and CSRF (same-origin load through the web app).
- Camera/photo/audio/file uploads through WebView system pickers.
- GPS “use my location” and route planning (with user permission).
- MapLibre map, markers, SSE reconnection and notifications.
- Android hardware back button, reload, connection settings and error recovery.
- Expo web redirects to the canonical web client so there is only one web implementation.

## Prerequisites

1. Backend + web client running:
   ```bash
   docker compose up -d          # backend at :8000, client at :8080
   ```
   or run the Vite client directly:
   ```bash
   cd client && pnpm install && pnpm dev   # http://localhost:3000
   ```
2. Install Expo Go on your phone, or use an Android/iOS simulator.

## Run

```bash
cd client/expo
npm install
npm start
```

Or from the repository root:
```bash
cd client
pnpm expo
```

Then scan the QR code with Expo Go.

## Web URL selection

The app defaults to:

- Android emulator: `http://10.0.2.2:8080`
- iOS simulator / web redirect: `http://localhost:8080`

Use the in-app **⚙** button (or the error screen) to set the web address:

| Environment | URL |
|---|---|
| Compose client on the same computer | `http://localhost:8080` |
| Vite dev on Android emulator | `http://10.0.2.2:3000` |
| Physical phone + Compose | `http://<computer-LAN-IP>:8080` |
| Physical phone + Vite | `http://<computer-LAN-IP>:3000` |
| Production | the deployed HTTPS URL |

You can also set it before starting Expo:

```bash
EXPO_PUBLIC_WEB_URL=https://your-accessgrid.example.com npm start
```

The URL is stored in AsyncStorage on the device after saving.

## HTTPS / cleartext note

Local development may use `http://` for the WebView. The Expo config enables local/cleartext development networking and
sets camera, photo, microphone and location usage descriptions. For a real deployment, serve the web app over HTTPS.

## Validation run in this environment

```bash
cd client/expo
npx tsc --noEmit
npx expo export --platform web --output-dir dist-web
npx expo export --platform ios --platform android --output-dir dist-native
npx expo-doctor
```

Native device/simulator launch was not executed here because no Android/iOS emulator was available. Native PDF/share
sheets and push notifications are not implemented; the web app's complaint PDF download remains a web/WebView flow. The native JS bundles
for iOS and Android were generated successfully; this is recorded in `BUILD_PROGRESS.md` rather than claimed as a device
test.
