variable "project_id" {
  description = "GCP project ID that owns the deployment."
  type        = string

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{4,28}[a-z0-9]$", var.project_id))
    error_message = "project_id must be a valid GCP project ID."
  }
}

variable "region" {
  description = "GCP region for the VM, disk, Artifact Registry and snapshots."
  type        = string
  default     = "us-central1"
}

variable "zone" {
  description = "GCP zone for the application VM."
  type        = string
  default     = "us-central1-a"
}

variable "name" {
  description = "Lowercase resource prefix (instance, service accounts, repository)."
  type        = string
  default     = "accessgrid"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{1,24}[a-z0-9]$", var.name))
    error_message = "name must be 3-26 lowercase letters, digits or hyphens."
  }
}

variable "deployment_mode" {
  description = "demo = synthetic seeded data + deterministic AI; production = real configuration, no demo seed."
  type        = string
  default     = "demo"

  validation {
    condition     = contains(["demo", "production"], var.deployment_mode)
    error_message = "deployment_mode must be demo or production."
  }
}

variable "domain" {
  description = "Custom hostname for HTTPS (for example accessgrid.example.org). Leave empty for an HTTP demo on the static IP."
  type        = string
  default     = ""

  validation {
    condition     = var.domain == "" || can(regex("^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$", var.domain))
    error_message = "domain must be a lowercase DNS hostname without a scheme or path."
  }
}

variable "gemini_api_key" {
  description = "Optional Gemini API key. Production uses AI_MODE=real only when this is set; otherwise AI_MODE=disabled."
  type        = string
  sensitive   = true
  default     = ""
}

variable "demo_password" {
  description = "Optional demo password. If empty a random one is generated and exposed as the sensitive demo_password output."
  type        = string
  sensitive   = true
  default     = ""

  validation {
    condition = (
      var.demo_password == "" ||
      (
        length(var.demo_password) >= 10 &&
        can(regex("[A-Z]", var.demo_password)) &&
        can(regex("[a-z]", var.demo_password)) &&
        can(regex("[0-9]", var.demo_password))
      )
    )
    error_message = "demo_password must be empty or at least 10 characters with uppercase, lowercase and a number."
  }
}

variable "city_code" {
  description = "Default city code used by geo fallbacks. Seeded demo data uses PUNE."
  type        = string
  default     = "PUNE"
}

variable "osm_pilot_bbox" {
  description = "Pilot bounding box (min_lon,min_lat,max_lon,max_lat) for optional OSM imports."
  type        = string
  default     = "73.78,18.46,73.90,18.56"
}

variable "subnet_cidr" {
  description = "Private subnet CIDR for the application VM."
  type        = string
  default     = "10.42.0.0/24"
}

variable "machine_type" {
  description = "VM machine type. e2-standard-2 (8 GB) is the tested minimum for the full stack."
  type        = string
  default     = "e2-standard-2"
}

variable "boot_disk_size_gb" {
  description = "Boot disk size in GB."
  type        = number
  default     = 30
}

variable "data_disk_size_gb" {
  description = "Persistent data disk size in GB (Docker volumes, Postgres, Redis, MinIO, Caddy certificates)."
  type        = number
  default     = 50
}

variable "snapshot_retention_days" {
  description = "Daily data-disk snapshot retention."
  type        = number
  default     = 14
}

variable "github_owner" {
  description = "GitHub owner for the Cloud Build trigger. Leave empty to create the trigger manually."
  type        = string
  default     = ""
}

variable "github_repo" {
  description = "GitHub repository name for the Cloud Build trigger."
  type        = string
  default     = ""
}

variable "github_branch" {
  description = "Branch that triggers image build and deployment."
  type        = string
  default     = "main"
}

variable "create_trigger" {
  description = "Create a GitHub push trigger after the repository is connected to Cloud Build."
  type        = bool
  default     = true
}

variable "enable_uptime_check" {
  description = "Create a Cloud Monitoring HTTPS uptime check when domain is set."
  type        = bool
  default     = true
}

variable "deletion_protection" {
  description = "Enable GCE deletion protection. Disable for disposable demo environments."
  type        = bool
  default     = false
}

variable "labels" {
  description = "Labels applied to supported resources."
  type        = map(string)
  default = {
    app        = "accessgrid-ai"
    managed-by = "terraform"
  }
}

variable "mapbox_public_token" {
  description = "Optional browser-visible, URL-restricted Mapbox public token. Never use a secret token."
  type        = string
  default     = ""
  validation {
    condition     = var.mapbox_public_token == "" || can(regex("^pk\\.[A-Za-z0-9._-]+$", var.mapbox_public_token))
    error_message = "Use an empty string or a public pk. token."
  }
}

variable "map_satellite_enabled" {
  description = "Enable Esri satellite and hybrid basemaps."
  type        = bool
  default     = true
}
