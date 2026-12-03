/** API types mirroring the FastAPI response contracts. */

export type Role = "CITIZEN" | "MUNICIPAL_OFFICER" | "MUNICIPAL_ADMIN" | "PLATFORM_ADMIN";
export type MobilityProfile = "GENERAL" | "WHEELCHAIR" | "ELDERLY" | "STROLLER";
export type IssueStatus =
  | "SUBMITTED"
  | "AI_PROCESSING"
  | "PENDING_CITIZEN_CONFIRMATION"
  | "PENDING_REVIEW"
  | "PUBLISHED"
  | "ASSIGNED"
  | "ACKNOWLEDGED"
  | "IN_PROGRESS"
  | "RESOLUTION_SUBMITTED"
  | "VERIFICATION_PENDING"
  | "RESOLVED"
  | "REOPENED"
  | "REJECTED"
  | "DUPLICATE";
export type ReportStatus =
  | "DRAFT"
  | "SUBMITTED"
  | "AI_PROCESSING"
  | "AI_FAILED"
  | "PENDING_CITIZEN_CONFIRMATION"
  | "PENDING_REVIEW"
  | "CONSOLIDATED"
  | "REJECTED";
export type Severity = "UNKNOWN" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export interface GeoPoint {
  lat: number;
  lon: number;
}

export interface Pagination {
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
  has_next: boolean;
}

export interface Page<T> {
  items: T[];
  pagination: Pagination;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  roles: Role[];
  is_active: boolean;
  is_demo: boolean;
  created_at: string;
}

export interface Me extends User {
  officer_id: string | null;
  department_id: string | null;
  jurisdiction_id: string | null;
  city_id: string | null;
  mobility_profiles: MobilityProfileEntry[];
}

export interface UserAdminOut extends User {
  last_login_at: string | null;
  department_id: string | null;
  jurisdiction_id: string | null;
}

export interface MobilityProfileEntry {
  id: string;
  profile_type: MobilityProfile;
  is_default: boolean;
  preferences: Record<string, unknown>;
}

export interface PublicMedia {
  id: string;
  media_type: "IMAGE" | "VIDEO" | "AUDIO";
  mime_type: string;
  url: string | null;
  approved_at: string | null;
}

export interface Issue {
  id: string;
  public_reference: string;
  title: string;
  description: string;
  category: string;
  subcategory: string | null;
  severity: Severity;
  status: IssueStatus;
  location: GeoPoint;
  address_text: string | null;
  city_name: string | null;
  ward_name: string | null;
  department_name: string | null;
  confirmation_count: number;
  report_count: number;
  first_reported_at: string;
  last_verified_at: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  is_demo: boolean;
  public_media: PublicMedia[];
  evidence_freshness: string;
  last_verification_outcome: string | null;
}

export interface IssueTimelineEntry {
  id: string;
  previous_status: IssueStatus | null;
  new_status: IssueStatus;
  actor_category: string;
  reason: string | null;
  created_at: string;
  evidence_media_id: string | null;
}

export interface IssueDetail extends Issue {
  timeline: IssueTimelineEntry[];
  affected_mobility_profiles: MobilityProfile[];
  possible_hazards: string[];
  linked_report_count: number;
  map_notice: string;
}

export interface Media {
  id: string;
  report_id: string | null;
  media_type: "IMAGE" | "VIDEO" | "AUDIO";
  mime_type: string;
  size_bytes: number;
  public_status: string;
  redaction_status: string;
  media_metadata: Record<string, unknown>;
  created_at: string;
}

export interface AnalysisRun {
  id: string;
  status: "PENDING" | "RUNNING" | "SUCCEEDED" | "FAILED";
  mode: string;
  model: string | null;
  error_code: string | null;
  error_message: string | null;
  duration_ms: number | null;
  tokens_input: number | null;
  tokens_output: number | null;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
}

export interface Observation {
  category: string;
  subcategory: string;
  title: string;
  description: string;
  visible_evidence: string[];
  severity: Severity;
  severity_rationale: string;
  affected_mobility_profiles: MobilityProfile[];
  duration: "TEMPORARY" | "PERSISTENT" | "UNKNOWN";
  possible_public_hazards: string[];
  recommended_investigation: string;
  suggested_department_category: string | null;
  confidence: "LOW" | "MEDIUM" | "HIGH";
  uncertainty_notes: string[];
  missing_information: string[];
  evidence_references: string[];
  requires_human_review: boolean;
}

export interface AIDraft {
  observations: Observation[];
  primary_observation_index: number;
  language_detected: string;
  translated_description: string | null;
  location_notes: string;
  moderation_flags: {
    may_contain_people: boolean;
    may_contain_identifying_text: boolean;
    may_be_unrelated_to_infrastructure: boolean;
    may_contain_graphic_content: boolean;
    notes: string[];
  };
  overall_requires_human_review: boolean;
  uncertainty_summary: string;
  model_notes: string;
}

export interface Report {
  id: string;
  status: ReportStatus;
  title: string | null;
  description: string | null;
  language: string;
  location: GeoPoint | null;
  address_text: string | null;
  gps_consent: boolean;
  city_id: string | null;
  ward_id: string | null;
  jurisdiction_id: string | null;
  submitted_at: string | null;
  citizen_confirmed_at: string | null;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
  media: Media[];
  latest_analysis: AnalysisRun | null;
  duplicate_candidates: DuplicateCandidate[];
  routing: Record<string, unknown> | null;
}

export interface DuplicateCandidate {
  issue_id: string;
  public_reference: string;
  title: string;
  category: string;
  subcategory: string | null;
  status: string;
  severity: string;
  distance_m: number | null;
  similarity_score: number;
  reasons: string[];
  location: GeoPoint | null;
  last_verified_at: string | null;
}

export interface DraftEnvelope {
  report_id: string;
  report_status: ReportStatus;
  analysis_run_id: string | null;
  analysis_status: AnalysisRun["status"] | null;
  mode: string | null;
  draft: AIDraft | null;
  citizen_corrections: Array<Record<string, unknown>> | null;
  duplicate_candidates: DuplicateCandidate[];
  routing: Record<string, unknown> | null;
  requires_human_review: boolean;
  disclaimers: string[];
}

export interface AuthorityIssue extends Issue {
  is_public: boolean;
  city_id: string;
  ward_id: string | null;
  jurisdiction_id: string | null;
  jurisdiction_name: string | null;
  department_id: string | null;
  reopened_count: number;
  priority_score: number | null;
  priority_breakdown: Record<string, unknown>;
  assigned_officer_id: string | null;
  assigned_officer_name: string | null;
  assignment_id: string | null;
  assignment_status: string | null;
  assignment_sla_due_at: string | null;
  allowed_next_statuses: IssueStatus[];
  latest_verification: Record<string, unknown> | null;
}

export interface AuthorityIssueDetail extends AuthorityIssue {
  timeline: IssueTimelineEntry[];
  comments: Array<Record<string, unknown>>;
  linked_reports: Array<Record<string, unknown>>;
  edge_links: Array<Record<string, unknown>>;
  internal_reporters: Array<Record<string, unknown>>;
  private_media: Media[];
}

export interface Officer {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  department_id: string;
  jurisdiction_id: string | null;
  employee_code: string | null;
  designation: string | null;
  is_active: boolean;
  is_demo: boolean;
}

export interface Assignment {
  id: string;
  issue_id: string;
  issue_public_reference: string | null;
  issue_title: string | null;
  officer_id: string;
  officer_name: string | null;
  status: string;
  reason: string | null;
  assigned_at: string;
  responded_at: string | null;
  sla_due_at: string | null;
  is_demo: boolean;
}

export interface Notification {
  id: string;
  type: string;
  title: string;
  body: string;
  payload: Record<string, unknown>;
  read_at: string | null;
  created_at: string;
}

export interface City {
  id: string;
  name: string;
  state: string;
  country: string;
  code: string;
  timezone: string;
  is_demo: boolean;
  center_lat: number | null;
  center_lon: number | null;
}

export interface Ward {
  id: string;
  city_id: string;
  name: string;
  code: string;
  is_demo: boolean;
}

export interface Department {
  id: string;
  city_id: string;
  name: string;
  code: string;
  description: string | null;
  contact_note: string | null;
  is_active: boolean;
  is_demo: boolean;
}

export interface RouteSegment {
  edge_id: string;
  name: string | null;
  distance_m: number;
  condition: string;
  surface: string | null;
  width_m: number | null;
  is_stairs: boolean | null;
  has_ramp: boolean | null;
  verification_status: string;
  evidence_age_days: number | null;
  issues: Array<Record<string, unknown>>;
  cost_factors: string[];
}

export interface RouteResult {
  available: boolean;
  kind: string;
  profile: MobilityProfile;
  distance_m: number | null;
  duration_minutes: number | null;
  geometry: Array<[number, number]>;
  segments: RouteSegment[];
  known_obstacles: Array<Record<string, unknown>>;
  avoided_barriers: string[];
  unknown_condition_segments: Array<Record<string, unknown>>;
  explanation: string[];
  accessibility_aware: boolean;
}

export interface RoutePlanResponse {
  profile: MobilityProfile;
  recommended: RouteResult | null;
  baseline: RouteResult | null;
  alternative: RouteResult | null;
  no_route_reason: string | null;
  origin_snap_distance_m: number | null;
  destination_snap_distance_m: number | null;
  disclaimers: string[];
}

export interface GeoFeature<Properties = Record<string, unknown>> {
  type: "Feature";
  geometry: { type: string; coordinates: unknown };
  properties: Properties;
}

export interface FeatureCollection<Properties = Record<string, unknown>> {
  type: "FeatureCollection";
  features: Array<GeoFeature<Properties>>;
  count: number;
  truncated?: boolean;
  clustered?: boolean;
  attribution?: string;
}

export interface MapIssueProperties {
  cluster: boolean;
  id?: string;
  public_reference?: string;
  title?: string;
  category?: string;
  subcategory?: string | null;
  severity?: Severity;
  status?: IssueStatus;
  confirmation_count?: number;
  last_verified_at?: string | null;
  evidence_freshness?: string;
  first_reported_at?: string;
  address_text?: string | null;
  public_media?: Array<{ id: string; media_type: string; mime_type: string; url: string | null }>;
  count?: number;
  categories?: string[];
  max_severity?: Severity;
  issue_ids?: string[];
  [key: string]: unknown;
}

export interface PriorityResult {
  issue_id: string;
  priority_score: number;
  computed_score: number | null;
  breakdown: Record<string, { raw: unknown; normalized: number; weight: number; contribution: number }>;
  main_factors: string[];
  missing_evidence: string[];
  recommended_action: string;
  manual_override: Record<string, unknown> | null;
  formula_version: string;
  assumptions: string[];
  weights: Record<string, number>;
}

export interface RepairCandidate {
  id: string;
  issue_id: string;
  issue_reference: string | null;
  issue_title: string | null;
  issue_severity: string | null;
  action: string;
  estimated_cost: number | null;
  currency: string;
  cost_source: string | null;
  status: string;
  notes: string | null;
  created_at: string;
  is_demo: boolean;
}

export interface Simulation {
  id: string;
  name: string;
  status: string;
  profiles: string[];
  candidate_ids: string[];
  metrics: Record<string, unknown>;
  solver_status: string | null;
  duration_ms: number | null;
  error_message: string | null;
  created_at: string;
  is_demo: boolean;
}

export interface RepairPlan {
  id: string;
  name: string;
  budget: number;
  status: string;
  objective: string;
  total_estimated_cost: number;
  remaining_budget: number;
  solver_status: string;
  optimality: string;
  metrics: Record<string, unknown>;
  assumptions: Record<string, unknown>;
  created_at: string;
  items: Array<{
    candidate_id: string;
    issue_id: string | null;
    issue_reference: string | null;
    cost: number;
    included: boolean;
    rationale: string | null;
    marginal_benefit: Record<string, unknown>;
  }>;
  baselines: Record<string, unknown>;
}

export interface VerificationEvent {
  id: string;
  issue_id: string;
  verification_type: string;
  outcome: string;
  ai_output: Record<string, unknown>;
  notes: string | null;
  evidence_media_id: string | null;
  decided_by: string | null;
  decided_at: string | null;
  created_at: string;
}

export interface ExternalSubmission {
  id: string;
  issue_id: string;
  channel: string;
  status: string;
  external_reference: string | null;
  error_message: string | null;
  payload: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeCitation {
  document_id: string;
  title: string;
  publisher: string;
  source_url: string;
  published_at: string | null;
  provenance: string;
  chunk_index: number;
  relevance: number;
  excerpt: string;
}

export interface KnowledgeDocumentOut {
  id: string;
  title: string;
  source_url: string;
  publisher: string;
  published_at: string | null;
  doc_type: string;
  provenance: string;
  is_demo: boolean;
  created_at: string;
  chunk_count: number;
}

export interface AuditLogOut {
  id: string;
  actor_user_id: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  before: Record<string, unknown>;
  after: Record<string, unknown>;
  created_at: string;
}

export interface KnowledgeSearch {
  query: string;
  evidence_status: string;
  note: string;
  answer: string;
  citations: KnowledgeCitation[];
  disclaimer: string;
}

export interface AnalyticsSummary {
  meta: Record<string, unknown>;
  totals: Record<string, number>;
  active_by_category: Record<string, number>;
  by_status: Record<string, number>;
  active_by_severity: Record<string, number>;
  rates: Record<string, number | null>;
  definitions: Record<string, string>;
}

export interface MobilityImpact {
  issue_id: string;
  available: boolean;
  reason: string | null;
  profiles: Record<string, Record<string, unknown>>;
  observed_facts: Record<string, unknown>;
  modelled_estimates: Record<string, unknown>;
  assumptions: string[];
  disclaimer: string;
}
