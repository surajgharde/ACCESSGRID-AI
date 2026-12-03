# GCP deployment assets

The operator guide is [../../infrastructure/gcp/README.md](../../infrastructure/gcp/README.md).

Files here are used by Terraform and the VM:

- `compose.yaml` — production-style stack; only Caddy publishes host ports.
- `Caddyfile.tls` / `Caddyfile.http` — TLS and HTTP-demo reverse proxies.
- `fetch-env.sh` — fetch the runtime `.env` from Secret Manager.
- `deploy.sh` — authenticate to Artifact Registry, pull a build tag and wait
  for readiness.
- `cloudbuild.yaml` — build db/backend/frontend images and deploy over IAP.
- `validate.sh` — local/CI checks that do not contact GCP.

Validate without credentials:

```bash
./deploy/gcp/validate.sh
```
