data "google_project" "this" {
  project_id = var.project_id
}

locals {
  services = toset([
    "compute.googleapis.com",
    "artifactregistry.googleapis.com",
    "secretmanager.googleapis.com",
    "cloudbuild.googleapis.com",
    "iap.googleapis.com",
    "oslogin.googleapis.com",
    "storage.googleapis.com",
    "logging.googleapis.com",
    "monitoring.googleapis.com",
    "iam.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "serviceusage.googleapis.com",
  ])

  tls_enabled = var.domain != ""
  app_ip      = google_compute_address.app.address
  origin      = local.tls_enabled ? "https://${var.domain}" : "http://${local.app_ip}"
  media_url   = local.tls_enabled ? "https://media.${var.domain}" : "http://${local.app_ip}:9000"
  caddy_mode  = local.tls_enabled ? "tls" : "http"
  environment = var.deployment_mode == "production" ? "production" : "development"
  ai_mode = (
    var.deployment_mode == "production"
    ? (var.gemini_api_key != "" ? "real" : "disabled")
    : "test"
  )
  seed_demo           = var.deployment_mode == "demo"
  demo_password_value = var.demo_password != "" ? var.demo_password : random_password.demo.result
  cloudbuild_sa       = google_service_account.build.email
  data_device_name    = "${var.name}-data"
  data_device_path    = "/dev/disk/by-id/google-${local.data_device_name}"
  config_bucket       = "${var.name}-config-${random_id.bucket.hex}"
  media_host          = local.tls_enabled ? "media.${var.domain}" : ""
  ssh_command         = "gcloud compute ssh ${var.name} --project=${var.project_id} --zone=${var.zone} --tunnel-through-iap"
  artifact_repository = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.repo.repository_id}"

  runtime_env = <<-EOT
    ENVIRONMENT=${local.environment}
    DEBUG=false
    SECRET_KEY=${random_password.secret.result}
    ALLOWED_ORIGINS=${local.origin}
    PUBLIC_BASE_URL=${local.origin}
    FRONTEND_BASE_URL=${local.origin}
    COOKIE_SECURE=${local.tls_enabled ? "true" : "false"}
    TRUST_PROXY_HEADERS=true
    LOG_LEVEL=INFO

    POSTGRES_USER=accessgrid
    POSTGRES_PASSWORD=${random_password.db.result}
    POSTGRES_DB=accessgrid
    DATABASE_URL=postgresql+asyncpg://accessgrid:${random_password.db.result}@db:5432/accessgrid

    REDIS_URL=redis://redis:6379/0
    CELERY_BROKER_URL=redis://redis:6379/1
    CELERY_RESULT_BACKEND=redis://redis:6379/2
    REDIS_ENABLED=true
    TASK_DISPATCH=celery

    STORAGE_BACKEND=minio
    S3_ENDPOINT_URL=http://minio:9000
    S3_PUBLIC_ENDPOINT_URL=${local.media_url}
    S3_ACCESS_KEY_ID=accessgrid
    S3_SECRET_ACCESS_KEY=${random_password.minio.result}
    S3_BUCKET=accessgrid-private
    S3_PUBLIC_BUCKET=accessgrid-public
    S3_REGION=us-east-1
    S3_USE_SSL=false
    MAX_UPLOAD_MB=25

    AI_MODE=${local.ai_mode}
    GEMINI_API_KEY=${var.gemini_api_key}
    GEMINI_MULTIMODAL_MODEL=gemini-2.5-flash
    GEMINI_EMBEDDING_MODEL=gemini-embedding-001
    GEMINI_EMBEDDING_DIMENSIONS=768

    DEFAULT_CITY_CODE=${var.city_code}
    MAPBOX_PUBLIC_TOKEN=${var.mapbox_public_token}
    MAP_SATELLITE_ENABLED=${var.map_satellite_enabled}
    OSM_PILOT_BBOX=${var.osm_pilot_bbox}
    OSM_NETWORK_TYPE=walk

    SEED_DEMO_DATA=${local.seed_demo}
    DEMO_PASSWORD=${local.seed_demo ? local.demo_password_value : ""}
    SEED_CITIZEN_EMAIL=citizen@demo.example.com
    SEED_OFFICER_EMAIL=officer@demo.example.com
    SEED_ADMIN_EMAIL=admin@demo.example.com
    SEED_PLATFORM_ADMIN_EMAIL=platform@demo.example.com

    GOVERNMENT_EXTERNAL_ADAPTER_ENABLED=false
    CADDY_MODE=${local.caddy_mode}
    DOMAIN=${var.domain}
    MEDIA_DOMAIN=${local.media_host}
    MEDIA_BIND=${local.tls_enabled ? "127.0.0.1" : "0.0.0.0"}
  EOT
}

resource "google_project_service" "services" {
  for_each = local.services

  project = var.project_id
  service = each.value

  disable_dependent_services = false
  disable_on_destroy         = false
}

# --------------------------------------------------------------------- random
resource "random_password" "secret" {
  length  = 64
  special = false
}

resource "random_password" "db" {
  length      = 40
  special     = false
  min_lower   = 1
  min_numeric = 1
  min_upper   = 1
}

resource "random_password" "minio" {
  length      = 40
  special     = false
  min_lower   = 1
  min_numeric = 1
  min_upper   = 1
}

resource "random_password" "demo" {
  length      = 20
  special     = false
  min_lower   = 1
  min_numeric = 1
  min_upper   = 1
}

resource "random_id" "bucket" {
  byte_length = 4
}

# ------------------------------------------------------------------ networking
resource "google_compute_network" "vpc" {
  name                    = "${var.name}-vpc"
  auto_create_subnetworks = false

  depends_on = [google_project_service.services]
}

resource "google_compute_subnetwork" "subnet" {
  name          = "${var.name}-subnet"
  ip_cidr_range = var.subnet_cidr
  region        = var.region
  network       = google_compute_network.vpc.id
}

resource "google_compute_address" "app" {
  name   = "${var.name}-ip"
  region = var.region
}

resource "google_compute_firewall" "web" {
  name    = "${var.name}-web"
  network = google_compute_network.vpc.id

  allow {
    protocol = "tcp"
    ports    = ["80", "443"]
  }

  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["${var.name}-web"]
}

resource "google_compute_firewall" "demo_media" {
  count   = local.tls_enabled ? 0 : 1
  name    = "${var.name}-demo-media"
  network = google_compute_network.vpc.id

  allow {
    protocol = "tcp"
    ports    = ["9000"]
  }

  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["${var.name}-web"]
}

resource "google_compute_firewall" "ssh_iap" {
  name    = "${var.name}-ssh-iap"
  network = google_compute_network.vpc.id

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }

  # Google IAP TCP forwarding range only.
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["${var.name}-ssh"]
}

# --------------------------------------------------------------------- storage
resource "google_storage_bucket" "config" {
  name                        = local.config_bucket
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = true

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      num_newer_versions = 5
    }
    action {
      type = "Delete"
    }
  }

  labels = var.labels
}

resource "google_storage_bucket_object" "compose" {
  bucket         = google_storage_bucket.config.name
  name           = "compose.yaml"
  source         = "${path.module}/../../deploy/gcp/compose.yaml"
  source_md5hash = filemd5("${path.module}/../../deploy/gcp/compose.yaml")
  cache_control  = "no-store"
}

resource "google_storage_bucket_object" "caddy_tls" {
  bucket         = google_storage_bucket.config.name
  name           = "Caddyfile.tls"
  source         = "${path.module}/../../deploy/gcp/Caddyfile.tls"
  source_md5hash = filemd5("${path.module}/../../deploy/gcp/Caddyfile.tls")
  cache_control  = "no-store"
}

resource "google_storage_bucket_object" "caddy_http" {
  bucket         = google_storage_bucket.config.name
  name           = "Caddyfile.http"
  source         = "${path.module}/../../deploy/gcp/Caddyfile.http"
  source_md5hash = filemd5("${path.module}/../../deploy/gcp/Caddyfile.http")
  cache_control  = "no-store"
}

resource "google_storage_bucket_object" "fetch_env" {
  bucket         = google_storage_bucket.config.name
  name           = "fetch-env.sh"
  source         = "${path.module}/../../deploy/gcp/fetch-env.sh"
  source_md5hash = filemd5("${path.module}/../../deploy/gcp/fetch-env.sh")
  cache_control  = "no-store"
}

resource "google_storage_bucket_object" "deploy" {
  bucket         = google_storage_bucket.config.name
  name           = "deploy.sh"
  source         = "${path.module}/../../deploy/gcp/deploy.sh"
  source_md5hash = filemd5("${path.module}/../../deploy/gcp/deploy.sh")
  cache_control  = "no-store"
}

# ---------------------------------------------------------------------- secret
resource "google_secret_manager_secret" "env" {
  secret_id = "${var.name}-env"
  labels    = var.labels

  replication {
    auto {}
  }

  depends_on = [google_project_service.services]
}

resource "google_secret_manager_secret_version" "env" {
  secret      = google_secret_manager_secret.env.id
  secret_data = local.runtime_env

  lifecycle {
    precondition {
      condition     = var.deployment_mode != "production" || var.domain != ""
      error_message = "deployment_mode=production requires a domain so session cookies can be Secure over HTTPS."
    }
  }
}

# ---------------------------------------------------------------- artifact repo
resource "google_artifact_registry_repository" "repo" {
  location      = var.region
  repository_id = var.name
  description   = "ACCESSGRID AI backend, database and web images"
  format        = "DOCKER"
  labels        = var.labels

  cleanup_policies {
    id     = "keep-recent"
    action = "KEEP"

    most_recent_versions {
      keep_count = 20
    }
  }

  depends_on = [google_project_service.services]
}

# --------------------------------------------------------------- service account
resource "google_service_account" "vm" {
  account_id   = "${var.name}-vm"
  display_name = "ACCESSGRID VM runtime"
  depends_on   = [google_project_service.services]
}

resource "google_project_iam_member" "vm_logging" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${google_service_account.vm.email}"
}

resource "google_project_iam_member" "vm_monitoring" {
  project = var.project_id
  role    = "roles/monitoring.metricWriter"
  member  = "serviceAccount:${google_service_account.vm.email}"
}

resource "google_secret_manager_secret_iam_member" "vm_env" {
  secret_id = google_secret_manager_secret.env.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.vm.email}"
}

resource "google_storage_bucket_iam_member" "vm_config" {
  bucket = google_storage_bucket.config.name
  role   = "roles/storage.objectViewer"
  member = "serviceAccount:${google_service_account.vm.email}"
}

resource "google_artifact_registry_repository_iam_member" "vm_reader" {
  location   = google_artifact_registry_repository.repo.location
  repository = google_artifact_registry_repository.repo.name
  role       = "roles/artifactregistry.reader"
  member     = "serviceAccount:${google_service_account.vm.email}"
}

# Use the same explicit identity for manual builds and GitHub triggers.
resource "google_service_account" "build" {
  account_id   = "${var.name}-cb"
  display_name = "ACCESSGRID Cloud Build"
  depends_on   = [google_project_service.services]
}

resource "google_service_account_iam_member" "build_vm_user" {
  service_account_id = google_service_account.vm.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${local.cloudbuild_sa}"
}

# Cloud Build pushes images and deploys over IAP + OS Login.
resource "google_project_iam_member" "cloudbuild_builder" {
  project = var.project_id
  role    = "roles/cloudbuild.builds.builder"
  member  = "serviceAccount:${local.cloudbuild_sa}"

  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "cloudbuild_ar" {
  project = var.project_id
  role    = "roles/artifactregistry.writer"
  member  = "serviceAccount:${local.cloudbuild_sa}"

  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "cloudbuild_logging" {
  project = var.project_id
  role    = "roles/logging.logWriter"
  member  = "serviceAccount:${local.cloudbuild_sa}"

  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "cloudbuild_iap" {
  project = var.project_id
  role    = "roles/iap.tunnelResourceAccessor"
  member  = "serviceAccount:${local.cloudbuild_sa}"

  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "cloudbuild_compute" {
  project = var.project_id
  role    = "roles/compute.instanceAdmin.v1"
  member  = "serviceAccount:${local.cloudbuild_sa}"

  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "cloudbuild_compute_viewer" {
  project = var.project_id
  role    = "roles/compute.viewer"
  member  = "serviceAccount:${local.cloudbuild_sa}"

  depends_on = [google_project_service.services]
}

resource "google_project_iam_member" "cloudbuild_oslogin" {
  project = var.project_id
  role    = "roles/compute.osAdminLogin"
  member  = "serviceAccount:${local.cloudbuild_sa}"

  depends_on = [google_project_service.services]
}

# ---------------------------------------------------------------- data + instance
resource "google_compute_resource_policy" "daily" {
  name   = "${var.name}-daily-snapshot"
  region = var.region

  depends_on = [google_project_service.services]

  snapshot_schedule_policy {
    schedule {
      daily_schedule {
        days_in_cycle = 1
        start_time    = "03:00"
      }
    }
    retention_policy {
      max_retention_days    = var.snapshot_retention_days
      on_source_disk_delete = "KEEP_AUTO_SNAPSHOTS"
    }
  }
}

resource "google_compute_disk" "data" {
  name   = local.data_device_name
  type   = "pd-balanced"
  zone   = var.zone
  size   = var.data_disk_size_gb
  labels = var.labels

  depends_on = [google_project_service.services]
}

resource "google_compute_disk_resource_policy_attachment" "data" {
  name = google_compute_resource_policy.daily.name
  disk = google_compute_disk.data.name
  zone = var.zone
}

resource "google_compute_instance" "app" {
  name                      = var.name
  machine_type              = var.machine_type
  zone                      = var.zone
  tags                      = ["${var.name}-web", "${var.name}-ssh"]
  labels                    = var.labels
  allow_stopping_for_update = true
  deletion_protection       = var.deletion_protection

  metadata = {
    enable-oslogin     = "TRUE"
    serial-port-enable = "FALSE"
  }

  metadata_startup_script = templatefile("${path.module}/startup.sh.tftpl", {
    project_id        = var.project_id
    env_secret        = google_secret_manager_secret.env.secret_id
    config_bucket     = google_storage_bucket.config.name
    data_device       = local.data_device_path
    mount_point       = "/mnt/accessgrid-data"
    image_prefix      = local.artifact_repository
    initial_image_tag = "bootstrap"
  })

  boot_disk {
    initialize_params {
      image = "debian-cloud/debian-12"
      size  = var.boot_disk_size_gb
      type  = "pd-balanced"
    }
  }

  attached_disk {
    source      = google_compute_disk.data.id
    device_name = local.data_device_name
    mode        = "READ_WRITE"
  }

  network_interface {
    network    = google_compute_network.vpc.id
    subnetwork = google_compute_subnetwork.subnet.id

    access_config {
      nat_ip = google_compute_address.app.address
    }
  }

  service_account {
    email  = google_service_account.vm.email
    scopes = ["cloud-platform"]
  }

  shielded_instance_config {
    enable_secure_boot          = true
    enable_vtpm                 = true
    enable_integrity_monitoring = true
  }

  depends_on = [
    google_project_service.services,
    google_storage_bucket_object.compose,
    google_storage_bucket_object.caddy_tls,
    google_storage_bucket_object.caddy_http,
    google_storage_bucket_object.fetch_env,
    google_storage_bucket_object.deploy,
    google_secret_manager_secret_version.env,
    google_secret_manager_secret_iam_member.vm_env,
    google_storage_bucket_iam_member.vm_config,
    google_artifact_registry_repository_iam_member.vm_reader,
  ]
}

# ----------------------------------------------------------------- cloud build
resource "google_cloudbuild_trigger" "deploy" {
  count = var.create_trigger && var.github_owner != "" && var.github_repo != "" ? 1 : 0

  name        = "${var.name}-deploy"
  description = "Build and deploy ACCESSGRID from the connected GitHub repository"

  github {
    owner = var.github_owner
    name  = var.github_repo

    push {
      branch = "^${var.github_branch}$"
    }
  }

  filename        = "deploy/gcp/cloudbuild.yaml"
  service_account = google_service_account.build.id

  substitutions = {
    _REGION   = var.region
    _ZONE     = var.zone
    _INSTANCE = var.name
    _AR_REPO  = google_artifact_registry_repository.repo.repository_id
    _DEPLOY   = "true"
  }

  depends_on = [
    google_project_service.services,
    google_project_iam_member.cloudbuild_builder,
    google_project_iam_member.cloudbuild_logging,
    google_service_account_iam_member.build_vm_user,
    google_project_iam_member.cloudbuild_ar,
    google_project_iam_member.cloudbuild_iap,
    google_project_iam_member.cloudbuild_compute,
    google_project_iam_member.cloudbuild_compute_viewer,
    google_project_iam_member.cloudbuild_oslogin,
  ]
}

resource "google_monitoring_uptime_check_config" "https" {
  count = local.tls_enabled && var.enable_uptime_check ? 1 : 0

  display_name = "${var.name}-https"
  timeout      = "10s"
  period       = "300s"

  http_check {
    path           = "/health"
    port           = 443
    use_ssl        = true
    request_method = "GET"
  }

  monitored_resource {
    type = "uptime_url"
    labels = {
      project_id = var.project_id
      host       = var.domain
    }
  }
}
