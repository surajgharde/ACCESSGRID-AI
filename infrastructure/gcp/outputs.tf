output "app_url" {
  description = "Public application URL."
  value       = local.origin
}

output "static_ip" {
  description = "Reserved external IP for DNS A records."
  value       = google_compute_address.app.address
}

output "media_url" {
  description = "Browser-reachable MinIO endpoint used for presigned media URLs."
  value       = local.media_url
}

output "dns_records" {
  description = "A records to create at your DNS provider."
  value = local.tls_enabled ? {
    (var.domain)       = google_compute_address.app.address
    (local.media_host) = google_compute_address.app.address
  } : {}
}

output "deployment_mode" {
  value = var.deployment_mode
}

output "environment" {
  value = local.environment
}

output "ai_mode" {
  value     = local.ai_mode
  sensitive = true
}

output "instance_name" {
  value = google_compute_instance.app.name
}

output "zone" {
  value = var.zone
}

output "artifact_repository" {
  value = local.artifact_repository
}

output "env_secret" {
  value = google_secret_manager_secret.env.secret_id
}

output "ssh_command" {
  description = "IAP-tunnelled SSH command (requires OS Login permission)."
  value       = local.ssh_command
}

output "demo_login_email" {
  value = local.seed_demo ? "citizen@demo.example.com" : ""
}

output "demo_password" {
  description = "Generated demo password. Empty in production mode."
  value       = local.seed_demo ? local.demo_password_value : ""
  sensitive   = true
}

output "manual_build_command" {
  description = "Build and deploy once without waiting for a GitHub push."
  value = join(" ", [
    "gcloud builds submit --project ${var.project_id}",
    "--config deploy/gcp/cloudbuild.yaml",
    "--service-account=${google_service_account.build.id}",
    "--substitutions=_INSTANCE=${google_compute_instance.app.name},_ZONE=${var.zone},_REGION=${var.region},_AR_REPO=${google_artifact_registry_repository.repo.repository_id}",
  ])
}

output "production_bootstrap_hint" {
  description = "Shown for production mode; run after the first successful deployment."
  value = var.deployment_mode == "production" ? join("\n", [
    "Migrations run automatically. Configure the first city and administrator over IAP:",
    "  ${local.ssh_command}",
    "  cd /opt/accessgrid && sudo docker compose --env-file .env --env-file release.env exec -T backend python -m app.bootstrap create-admin --email admin@example.org --full-name 'Platform Administrator'",
    "  sudo docker compose --env-file .env --env-file release.env exec -T backend python -m app.bootstrap init-city --code CITY --name 'City Name' --state 'State' --center-lat 0.0 --center-lon 0.0 --boundary-wkt 'SRID=4326;POLYGON((...))'",
    "Verify the boundary and department routing against official municipal data before real use.",
  ]) : ""
}

output "build_service_account" {
  description = "Explicit build identity for manual builds and repository triggers."
  value       = google_service_account.build.email
}
