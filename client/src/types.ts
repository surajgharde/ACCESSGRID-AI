export const profiles = ['GENERAL', 'WHEELCHAIR', 'ELDERLY', 'STROLLER'] as const
export const severities = ['UNKNOWN', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'] as const
export const statuses = ['SUBMITTED', 'AI_PROCESSING', 'PENDING_CITIZEN_CONFIRMATION', 'PENDING_REVIEW', 'PUBLISHED', 'ASSIGNED', 'ACKNOWLEDGED', 'IN_PROGRESS', 'RESOLUTION_SUBMITTED', 'VERIFICATION_PENDING', 'RESOLVED', 'REOPENED', 'REJECTED', 'DUPLICATE'] as const
export type MobilityProfile = typeof profiles[number]
export type Severity = typeof severities[number]
export type IssueStatus = typeof statuses[number]
export type ReportStatus = 'DRAFT' | 'SUBMITTED' | 'AI_PROCESSING' | 'AI_FAILED' | 'PENDING_CITIZEN_CONFIRMATION' | 'PENDING_REVIEW' | 'CONSOLIDATED' | 'REJECTED'
export type Role = 'CITIZEN' | 'MUNICIPAL_OFFICER' | 'MUNICIPAL_ADMIN' | 'PLATFORM_ADMIN'
export const admins: Role[] = ['MUNICIPAL_ADMIN', 'PLATFORM_ADMIN']
export const staff: Role[] = ['MUNICIPAL_OFFICER', ...admins]
export type GeoPoint = { lat: number; lon: number }
export type Page<T> = { items: T[]; pagination: { page: number; page_size: number; total: number; total_pages: number; has_next: boolean } }
export type User = {
  id: string
  email: string
  full_name: string
  phone?: string | null
  roles: Role[]
  is_active: boolean
  is_demo: boolean
  created_at: string
  officer_id?: string | null
  department_id?: string | null
  jurisdiction_id?: string | null
  city_id?: string | null
  mobility_profiles?: { id: string; profile_type: MobilityProfile; is_default: boolean; preferences?: Record<string, unknown> }[]
}
export type Media = {
  id: string
  media_type?: string
  mime_type?: string
  filename?: string | null
  original_filename?: string | null
  caption?: string
  alt_text?: string
  url?: string | null
  public_status?: string
  redaction_status?: string
  is_demo?: boolean
}
export type TimelineEntry = {
  id?: string
  title?: string
  status?: string
  new_status?: string
  previous_status?: string | null
  event_type?: string
  actor_category?: string
  reason?: string | null
  created_at?: string
  timestamp?: string
}
export type Issue = {
  id: string
  public_reference: string
  title: string
  description: string
  category: string
  subcategory?: string | null
  severity: Severity
  status: IssueStatus
  location?: GeoPoint
  address_text?: string | null
  city_name?: string | null
  ward_name?: string | null
  department_name?: string | null
  confirmation_count: number
  report_count?: number
  first_reported_at?: string
  last_verified_at?: string | null
  resolved_at?: string | null
  created_at?: string
  updated_at?: string
  is_demo: boolean
  public_media?: Media[]
  evidence_freshness?: string
  last_verification_outcome?: string | null
  timeline?: TimelineEntry[]
  affected_mobility_profiles?: MobilityProfile[]
  possible_hazards?: string[]
  linked_report_count?: number
  map_notice?: string
}
export type AuthorityEdgeLink = {
  id: string
  link_id?: string
  edge_id: string
  match_status?: string
  status?: string
  confidence?: number
  distance_m?: number | null
  name?: string | null
  condition?: string | null
}
export type AuthorityIssue = Issue & {
  is_public?: boolean
  city_id?: string
  ward_id?: string | null
  jurisdiction_id?: string | null
  jurisdiction_name?: string | null
  department_id?: string | null
  reopened_count?: number
  priority_score?: number | null
  priority_breakdown?: unknown
  assigned_officer_id?: string | null
  assigned_officer_name?: string | null
  assignment_id?: string | null
  assignment_status?: string | null
  sla_due_at?: string | null
  allowed_next_statuses?: IssueStatus[]
  latest_verification?: unknown
  comments?: unknown[]
  linked_reports?: unknown[]
  edge_links?: AuthorityEdgeLink[]
  internal_reporters?: unknown[]
  private_media?: Media[]
}
export type AnalysisRun = {
  id: string
  status: 'PENDING' | 'RUNNING' | 'SUCCEEDED' | 'FAILED'
  mode?: string
  model?: string
  error_code?: string | null
  error_message?: string | null
  duration_ms?: number | null
  tokens_input?: number | null
  tokens_output?: number | null
  started_at?: string | null
  finished_at?: string | null
  created_at?: string
}
export type Duplicate = {
  issue_id: string
  public_reference: string
  title: string
  category?: string
  subcategory?: string | null
  status?: IssueStatus
  severity?: Severity
  distance_m?: number | null
  similarity_score?: number
  reasons?: string[]
  location?: GeoPoint
  last_verified_at?: string | null
}
export type Observation = {
  category: string
  subcategory: string
  title: string
  description: string
  visible_evidence?: string[]
  severity: Severity
  severity_rationale?: string
  affected_mobility_profiles?: MobilityProfile[]
  duration?: string
  possible_public_hazards?: string[]
  recommended_investigation?: string
  suggested_department_category?: string | null
  confidence: 'LOW' | 'MEDIUM' | 'HIGH'
  uncertainty_notes?: string[]
  missing_information?: string[]
  evidence_references?: unknown[]
  requires_human_review?: boolean
}
export type Draft = {
  observations: Observation[]
  primary_observation_index: number
  language_detected?: string
  translated_description?: string | null
  location_notes?: string
  moderation_flags?: unknown
  overall_requires_human_review?: boolean
  uncertainty_summary?: string
  model_notes?: string
}
/** Exact envelope returned by GET /reports/{id}/draft. */
export type DraftEnvelope = {
  report_id: string
  report_status: ReportStatus
  analysis_run_id?: string | null
  analysis_status?: AnalysisRun['status'] | null
  mode?: string | null
  draft?: Draft | null
  citizen_corrections?: unknown
  duplicate_candidates?: Duplicate[]
  routing?: unknown
  requires_human_review?: boolean
  disclaimers?: string[]
}
export type Report = {
  id: string
  status: ReportStatus
  title?: string | null
  description?: string | null
  language?: string
  location?: GeoPoint | null
  address_text?: string | null
  gps_consent?: boolean
  city_id?: string | null
  ward_id?: string | null
  jurisdiction_id?: string | null
  submitted_at?: string | null
  citizen_confirmed_at?: string | null
  created_at?: string
  updated_at?: string
  is_demo: boolean
  media?: Media[]
  latest_analysis?: AnalysisRun | null
  duplicate_candidates?: Duplicate[]
  routing?: unknown
}
export type Segment = {
  edge_id: string
  name?: string | null
  distance_m?: number
  condition?: string
  surface?: string | null
  width_m?: number | null
  is_stairs?: boolean | null
  has_ramp?: boolean | null
  verification_status?: string
  evidence_age_days?: number | null
  issues?: unknown[]
  cost_factors?: unknown[]
}
export type RouteResult = {
  available: boolean
  kind: string
  profile: MobilityProfile
  distance_m?: number | null
  duration_minutes?: number | null
  geometry?: [number, number][]
  segments?: Segment[]
  known_obstacles?: unknown[]
  avoided_barriers?: unknown[]
  unknown_condition_segments?: unknown[]
  explanation?: string[]
  accessibility_aware?: boolean
}
export type RoutePlan = {
  profile: MobilityProfile
  recommended?: RouteResult | null
  baseline?: RouteResult | null
  alternative?: RouteResult | null
  no_route_reason?: string | null
  origin_snap_distance_m?: number | null
  destination_snap_distance_m?: number | null
  disclaimers?: string[]
}
export type Notice = {
  id: string
  title: string
  type: string
  body: string
  created_at?: string
  read_at?: string | null
  is_read?: boolean
  is_demo?: boolean
  payload?: { link?: string; url?: string; [key: string]: unknown }
}
export type UnreadCount = { unread: number }
export type Officer = {
  id: string
  user_id?: string
  officer_id?: string
  full_name?: string
  name?: string
  email?: string
  department_id?: string
  jurisdiction_id?: string | null
  employee_code?: string | null
  designation?: string | null
  is_demo?: boolean
}
export type Candidate = {
  id: string
  issue_id: string
  issue_reference?: string
  issue_title?: string
  issue_severity?: string
  title?: string
  action: string
  estimated_cost?: number | null
  cost_source?: string | null
  is_demo?: boolean
}
export type Citation = {
  document_id?: string
  id?: string
  title: string
  publisher?: string
  source_url?: string
  provenance?: string
  published_at?: string | null
  publication_date?: string | null
  chunk_index?: number
  excerpt?: string
  relevance?: number
  is_demo?: boolean
}
export type KnowledgeResult = {
  evidence_status?: string
  note?: string
  answer?: string
  extractive_answer?: string
  citations?: Citation[]
}
export type Assignment = {
  id: string
  issue_id: string
  issue_public_reference?: string
  issue_title?: string
  officer_id: string
  officer_name?: string
  status: string
  reason?: string | null
  assigned_at?: string
  responded_at?: string | null
  sla_due_at?: string | null
}

export type Department = { id: string; city_id?: string; name: string; code?: string; is_active?: boolean; is_demo?: boolean }
