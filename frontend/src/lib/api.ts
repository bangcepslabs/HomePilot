export type Health = "UNKNOWN" | "HEALTHY" | "DEGRADED" | "UNHEALTHY" | "OFFLINE" | "STALE";
export type Service = {
  id: string; name: string; service_type: string; description: string | null; target_url: string | null;
  host_id: string; adapter_type: string; enabled: boolean; execution_state: string; health_state: Health;
  task_state: string; task_name: string | null; source: string; quality: string;
  adapter_version?: string | null; connection_state?: string; database_state?: string;
  service_version?: string | null; uptime_seconds?: number | null; capabilities?: string[];
  unresolved_event_count?: number | null; last_job_success_at?: string | null; last_job_failure_at?: string | null;
  last_observed_at: string | null; response_ms: number | null; error_type: string | null;
  last_success_at: string | null; last_failure_at: string | null;
  check_interval_seconds: number; timeout_seconds: number; failure_threshold: number; recovery_threshold: number;
};
export type ServiceList = { items: Service[]; total: number; limit: number; offset: number };
export type ServiceDependencyGraph = {
  service_id: string;
  requires: Array<{ id: string; name: string; enabled: boolean; health_state: Health; quality: string }>;
  required_by: Array<{ id: string; name: string }>;
  dependencies_ready: boolean;
  blockers: Array<{ id: string; reason: string }>;
};
export type ServiceDependencyMap = {
  nodes: Array<{ id: string; name: string; enabled: boolean; health_state: Health; quality: string; layer: number; dependencies_ready: boolean; blocker_count: number }>;
  edges: Array<{ prerequisite_id: string; dependent_id: string }>;
  total: number; truncated: boolean; cycle_detected: boolean;
};
export type DockerContainer = {
  container_name: string | null; image: string | null; execution_state: string; health_state: Health;
  compose_project: string | null; compose_service: string | null; metrics_state: string;
  cpu_percent: number | null; memory_usage_bytes: number | null; memory_limit_bytes: number | null;
  network_rx_bytes: number | null; network_tx_bytes: number | null; block_read_bytes: number | null;
  block_write_bytes: number | null; restart_count: number | null; quality: string;
};
export type HostInfo = {
  host_id: string; host_name: string | null; operating_system: string | null;
  kernel_version: string | null; cpu_model: string | null; logical_cores: number | null;
  physical_cores: number | null; memory_total_bytes: number | null; boot_time_utc: string | null;
  collection_mode: string; observed_scope: string; quality: string;
  unsupported: Record<string, string>;
};
export type Metrics = {
  host_id: string; measured_at_utc: string | null; freshness: string; collection_mode: string;
  observed_scope: string; collection_state: string; quality: string; quality_reason: string | null;
  cpu_percent: number | null; cpu_per_core_percent: Array<number | null>; cpu_load_average: Array<number | null>;
  memory_total_bytes: number | null; memory_available_bytes: number | null; memory_used_bytes: number | null;
  memory_percent: number | null; swap_total_bytes: number | null; swap_used_bytes: number | null;
  swap_percent: number | null; disk_total_bytes: number | null; disk_used_bytes: number | null;
  disk_free_bytes: number | null; disk_percent: number | null; disk_read_bytes: number | null; disk_write_bytes: number | null; network_bytes_sent: number | null;
  network_bytes_received: number | null; uptime_seconds: number | null;
  temperatures_celsius: Record<string, number | null>; unsupported: Record<string, string>;
};
export type Event = {
  id: string; service_id: string | null; event_type: string; previous_state: string | null;
  new_state: string | null; occurred_at: string; source: string; error_type: string | null;
};
export type DockerList = {
  source: "UNAVAILABLE" | "DOCKER_COLLECTOR"; quality: "NOT_CONFIGURED" | "UNKNOWN" | "STALE" | "OBSERVED";
  observed_at?: string | null; items: DockerContainer[]; registered_services: Service[];
  refresh_duration_ms?: number | null; refresh_in_progress?: boolean; refresh_attempt_duration_ms?: number | null;
  refresh_failures_total?: number; consecutive_refresh_failures?: number; last_refresh_error?: string | null;
  total: number; limit: number; offset: number;
};
export type SystemStatus = {
  version: string; environment: string; started_at_utc: string; uptime_seconds: number;
  collector_state: string; collection_mode: string; last_success_at_utc: string | null;
  consecutive_failures: number; database_size_bytes: number; database_wal_size_bytes: number;
  database_capacity_state: "UNKNOWN" | "OK" | "WARNING" | "CRITICAL"; database_capacity_limit_bytes: number;
  host_agent_status: string; docker_collector_status: string; executor_status: string;
  ai_provider_status: string; external_notifications_status: string;
  background_worker_status: Record<string, string>;
  background_worker_last_heartbeat_at_utc: Record<string, string | null>;
};
export type BackupRunSummary = { status: string; started_at_utc: string | null; finished_at_utc: string | null; backup_size_bytes: number | null };
export type BackupAutomationStatus = { configured: boolean; status: string; started_at_utc: string | null; finished_at_utc: string | null; backup_size_bytes: number | null; age_seconds: number | null; history: BackupRunSummary[]; restore_verification: BackupRunSummary | null };
export type OperationsReportRunSummary = { status: string; started_at_utc: string; finished_at_utc: string; report_size_bytes: number | null };
export type OperationsReportStatus = { configured: boolean; status: string; started_at_utc: string | null; finished_at_utc: string | null; age_seconds: number | null; report_size_bytes: number | null; history: OperationsReportRunSummary[] };
export type AutomationQueues = { observed_at_utc: string; items: Array<{ queue: "recovery" | "notifications" | "ai_analysis"; pending_count: number; oldest_pending_age_seconds: number | null }> };
export type WorkerHealthHistoryEntry = { worker_name: string; status: string; sampled_at_utc: string; heartbeat_at_utc: string | null };
export type WorkerHealthHistory = { from_utc: string; to_utc: string; sample_interval_seconds: number; bucket_interval_seconds?: number; source_sample_count?: number; truncated: boolean; items: WorkerHealthHistoryEntry[] };
export type EventList = { items: Event[]; total: number; limit: number; offset: number };
export type CharacterState = { service_id: string; state: "UNKNOWN" | "IDLE" | "WORKING" | "SUCCESS" | "WARNING" | "ERROR" | "OFFLINE"; reason: string; observed_at: string | null; task_completed_at: string | null; recovery_action?: string | null; recovery_status?: string | null; recovery_reason?: string | null; recovery_cooldown_until?: string | null; recovery_consecutive_failures?: number; recovery_incident_attempts?: number; recovery_hourly_attempts?: number; recovery_daily_attempts?: number; recovery_admin_required?: boolean };
export type Range = "1h" | "24h" | "7d" | "30d";
export type AnalysisStatus = { enabled: boolean; algorithm_version: string; interval_seconds: number; min_samples: number; short_baseline_hours: number; baseline_hours: number; last_run: { id: string; status: string; started_at: string; completed_at: string | null; sample_count: number; anomaly_count: number; error_code: string | null } | null };
export type AIResult = { schema_version: "1"; analysis_type: string; summary: string; severity: string; findings: Array<{ title: string; detail: string; evidence_refs: string[] }>; possible_causes: string[]; evidence_refs: string[]; uncertainty: string[]; recommended_checks: string[]; recommended_actions: string[]; limitations: string[]; generated_at: string };
export type AIJob = { id: string; analysis_type: string; target_key: string; provider: string; status: string; created_at: string; started_at: string | null; completed_at: string | null; error_code: string | null; result: AIResult | null };
export type AIProviderSettings = { selected_provider: string; provider: string; rule_available: boolean; mock_available: boolean; codex_enabled: boolean; codex_status: string; automatic_enabled: boolean; daily_limit: number; concurrency: number; timezone: string; daily_reports_enabled: boolean; daily_report_time: string; weekly_reports_enabled: boolean; weekly_report_weekday: number; weekly_report_time: string; report_retention_days: number };
export type Anomaly = { id: string; target_type: string; target_id: string; target_name: string; metric: string; source: string; scope: string; state: "OPEN" | "ONGOING" | "RESOLVED"; severity: string; algorithm: string; algorithm_version: string; baseline_hours: number; first_seen_at: string; last_seen_at: string; resolved_at: string | null; value: number; baseline: number; scale: number | null; deviation_score: number | null; sample_count: number; quality: string; incident_id: string | null };
export type Trend = { target_type: string; target_id: string; target_name: string; metric: string; source: string; scope: string; computed_at: string; sample_count: number; current_value: number | null; slope_per_hour: number | null; threshold_value: number | null; hours_to_threshold: number | null; status: string; quality: string };
export type ChartPoint = { measured_at_utc: string; cpu_percent: number | null; memory_percent: number | null; disk_percent: number | null; samples: number; missing_samples: number };
export type DashboardSummary = {
  services: { total: number; enabled: number; health: Record<Health, number> };
  events_last_24h: Record<string, number>; docker: { source: string; quality: string };
};

export type AlertRule = {
  id: string; name: string; rule_type: string; target_type: "HOST" | "SERVICE"; target_id: string | null;
  enabled: boolean; warning_threshold: number | null; critical_threshold: number | null;
  duration_seconds: number; critical_duration_seconds: number; consecutive_failures: number;
  recovery_successes: number; cooldown_seconds: number; channel_ids: string[];
  created_at: string; updated_at: string;
};
export type Incident = {
  id: string; rule_id: string | null; rule_name: string; target_type: string; target_id: string | null;
  status: "OPEN" | "ACKNOWLEDGED" | "RESOLVED"; severity: "INFO" | "WARNING" | "CRITICAL";
  first_seen_at: string; last_observed_at: string; resolved_at: string | null; observed_value: number | null;
  cause: string; acknowledgement_note: string | null; closure_reason: string | null;
};
export type NotificationItem = {
  id: string; incident_id: string | null; notification_type: string; severity: string;
  title: string; message: string; created_at: string; read_at: string | null;
};
export type NotificationChannel = {
  id: string; name: string; channel_type: "IN_APP" | "TELEGRAM" | "NTFY"; enabled: boolean;
  config: { server_url?: string | null; topic_configured?: boolean }; created_at: string; updated_at: string;
};
export type NotificationDelivery = {
  id: string; notification_id: string; channel_id: string; status: "PENDING" | "SENDING" | "SENT" | "FAILED";
  attempts: number; next_attempt_at: string; last_error: string | null; sent_at: string | null; created_at: string;
};
export type AlertRuleInput = Omit<AlertRule, "id" | "created_at" | "updated_at">;
export type RecoveryPolicy = {
  id: string; service_id: string; enabled: boolean; allowed_actions: string[];
  allowed_incident_types: string[]; minimum_consecutive_failures: number; minimum_incident_seconds: number;
  maximum_attempts: number; cooldown_seconds: number; execution_timeout_seconds: number;
  verification_timeout_seconds: number; hourly_limit: number; daily_limit: number;
  approval_required: boolean; automatic_dependencies_verified: boolean;
  automatic_runtime_enabled?: boolean; version: number; created_at: string; updated_at: string;
  circuit_open: boolean; circuit_opened_at: string | null; circuit_open_reason: string | null;
  circuit_incident_id: string | null; circuit_action_id: string | null; circuit_failure_count: number;
  circuit_last_result: string | null; circuit_last_reset_at: string | null; circuit_reset_reason: string | null;
  evaluation: { last_evaluated_at: string; last_result: string; last_reason: string; last_observation_id: string | null; consecutive_failures: number; incident_attempt_count: number; hourly_attempt_count: number; daily_attempt_count: number; cooldown_until: string | null; last_action_id: string | null } | null;
};
export type RecoveryDecision = {
  service_id: string; action: string; mode: string; allowed: boolean; requires_approval: boolean;
  execution_available: boolean; service_health: string; target_snapshot: string; policy_version: number | null;
  reasons: string[]; expected_impact: string;
};
export type RecoveryActionRequest = {
  id: string; service_id: string; target_snapshot: string; action_type: string; execution_mode: string;
  status: string; policy_id: string | null; policy_version: number | null; incident_id: string | null;
  request_admin_id: string | null; request_source: string; evaluation_observation_id: string | null; approver_admin_id: string | null; requested_at: string;
  approval_expires_at: string | null; approved_at: string | null; started_at: string | null;
  completed_at: string | null; execution_result: string | null; result_code: string | null; result_summary: string | null;
  verification_state: string | null; verification_started_at: string | null; verification_deadline_at: string | null;
  verification_completed_at: string | null; verification_last_observation_id: string | null;
  verification_last_observed_at: string | null; verification_consecutive_successes: number;
  verification_reason: string | null;
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); this.name = "ApiError"; }
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...init, credentials: "include", headers: { "Content-Type": "application/json", ...init?.headers } });
  if (!response.ok) {
    if (response.status === 401 && !path.endsWith("/auth/login") && typeof window !== "undefined") {
      window.dispatchEvent(new Event("homepilot:session-expired"));
    }
    let message = `요청 실패 (${response.status})`;
    try { const body = await response.json() as { error?: { message?: string } }; message = body.error?.message ?? message; } catch { /* keep safe fallback */ }
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const api = {
  me: () => request<{ username: string }>("/api/v1/auth/me"),
  login: (username: string, password: string) => request<{ username: string }>("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ username, password }) }),
  logout: () => request<void>("/api/v1/auth/logout", { method: "POST" }),
  reauth: (password: string) => request<{ reauthenticated: boolean }>("/api/v1/auth/reauth", { method: "POST", body: JSON.stringify({ password }) }),
  system: () => request<SystemStatus>("/api/v1/system/status"),
  backupAutomation: () => request<BackupAutomationStatus>("/api/v1/automation/backup"),
  operationsReportStatus: () => request<OperationsReportStatus>("/api/v1/automation/report"),
  automationQueues: () => request<AutomationQueues>("/api/v1/automation/queues"),
  workerHealthHistory: (hours: 24 | 168 = 24) => request<WorkerHealthHistory>(`/api/v1/automation/workers/history?hours=${hours}`),
  workerHealthTrend: () => request<WorkerHealthHistory>("/api/v1/automation/workers/trend?days=30"),
  host: () => request<HostInfo>("/api/v1/host/info"),
  metrics: () => request<Metrics>("/api/v1/host/metrics/current"),
  history: (limit = 60) => request<{ points: Array<{ measured_at_utc: string; cpu_percent: number | null; memory_percent: number | null; disk_percent: number | null; samples?: number }> }>(`/api/v1/host/metrics/history?limit=${limit}`),
  hostHistory: async (range: Range, memoryTotal: number | null, diskTotal: number | null): Promise<ChartPoint[]> => {
    const end = new Date(); const span = range === "1h" ? 60 * 60_000 : range === "24h" ? 24 * 60 * 60_000 : range === "7d" ? 7 * 24 * 60 * 60_000 : 30 * 24 * 60 * 60_000;
    const start = new Date(end.getTime() - span).toISOString(); const endIso = end.toISOString();
    if (range === "1h") {
      const raw = await request<{ points: Array<{ measured_at_utc: string; cpu_percent: number | null; memory_percent: number | null; disk_percent: number | null; samples: number }> }>(`/api/v1/host/metrics/history?start=${encodeURIComponent(start)}&end=${encodeURIComponent(endIso)}&limit=1000&bucket_seconds=60`);
  return raw.points.map((point) => ({ ...point, missing_samples: 0 }));
    }
    const resolution = range === "30d" ? "1h" : "5m";
    const aggregates = await request<{ items: Array<{ measured_at_utc: string; observed_samples: number; missing_samples: number; cpu_avg: number | null; memory_avg_bytes: number | null; disk_avg_bytes: number | null }> }>(`/api/v1/host/metrics/aggregates?start=${encodeURIComponent(start)}&end=${encodeURIComponent(endIso)}&resolution=${resolution}&limit=1000`);
    return aggregates.items.map((point) => ({ measured_at_utc: point.measured_at_utc, cpu_percent: point.cpu_avg, memory_percent: memoryTotal == null || point.memory_avg_bytes == null ? null : point.memory_avg_bytes / memoryTotal * 100, disk_percent: diskTotal == null || point.disk_avg_bytes == null ? null : point.disk_avg_bytes / diskTotal * 100, samples: point.observed_samples, missing_samples: point.missing_samples }));
  },
  services: (limit = 100, offset = 0) => request<ServiceList>(`/api/v1/services?limit=${limit}&offset=${offset}`),
  serviceDependencyMap: (limit = 200) => request<ServiceDependencyMap>(`/api/v1/services/dependency-graph?limit=${limit}`),
  service: (id: string) => request<Service>(`/api/v1/services/${encodeURIComponent(id)}`),
  serviceDependencies: (id: string) => request<ServiceDependencyGraph>(`/api/v1/services/${encodeURIComponent(id)}/dependencies`),
  replaceServiceDependencies: (id: string, requires: string[]) => request<ServiceDependencyGraph>(`/api/v1/services/${encodeURIComponent(id)}/dependencies`, { method: "PUT", body: JSON.stringify({ requires }) }),
  serviceSummary: () => request<DashboardSummary["services"]>("/api/v1/services/summary"),
  serviceHistory: (id: string, limit = 100) => request<Array<{ checked_at: string; result: Health; http_status: number | null; response_ms: number | null; error_type: string | null }>>(`/api/v1/services/${encodeURIComponent(id)}/history?limit=${limit}`),
  events: (limit = 8, offset = 0, options?: { start?: string; end?: string; serviceId?: string }) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (options?.start) params.set("start", options.start); if (options?.end) params.set("end", options.end); if (options?.serviceId) params.set("service_id", options.serviceId);
    return request<EventList>(`/api/v1/events?${params.toString()}`);
  },
  eventSummary: () => request<{ counts: Record<string, number> }>("/api/v1/events/summary"),
  docker: (limit = 100) => request<DockerList>(`/api/v1/docker/containers?limit=${limit}&offset=0`),
  dashboard: () => request<DashboardSummary>("/api/v1/dashboard/summary"),
  characterStates: () => request<CharacterState[]>("/api/v1/characters/states"),
  createService: (value: { id: string; name: string; service_type: "HTTP" | "APPLICATION"; adapter_type: "HTTP" | "BLOGPILOT" | "PUBLICHUB" | "IMMICH"; target_url: string; description?: string; check_interval_seconds: number; timeout_seconds: number; failure_threshold: number; recovery_threshold: number }) => request<Service>("/api/v1/services", { method: "POST", body: JSON.stringify(value) }),
  patchService: (id: string, value: { name?: string; description?: string; enabled?: boolean; target_url?: string; check_interval_seconds?: number; timeout_seconds?: number; failure_threshold?: number; recovery_threshold?: number }) => request<Service>(`/api/v1/services/${encodeURIComponent(id)}`, { method: "PATCH", body: JSON.stringify(value) }),
  alertRules: () => request<AlertRule[]>("/api/v1/alert-rules"),
  createAlertRule: (value: AlertRuleInput) => request<AlertRule>("/api/v1/alert-rules", { method: "POST", body: JSON.stringify(value) }),
  updateAlertRule: (id: string, value: AlertRuleInput) => request<AlertRule>(`/api/v1/alert-rules/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(value) }),
  deleteAlertRule: (id: string) => request<void>(`/api/v1/alert-rules/${encodeURIComponent(id)}`, { method: "DELETE" }),
  incidents: (options: { status?: string; severity?: string; targetId?: string; limit?: number; offset?: number } = {}) => {
    const params = new URLSearchParams(); if (options.status) params.set("status", options.status); if (options.severity) params.set("severity", options.severity); if (options.targetId) params.set("target_id", options.targetId); params.set("limit", String(options.limit ?? 50)); params.set("offset", String(options.offset ?? 0));
    return request<{ items: Incident[]; total: number; limit: number; offset: number }>(`/api/v1/incidents?${params}`);
  },
  acknowledgeIncident: (id: string, note?: string) => request<Incident>(`/api/v1/incidents/${encodeURIComponent(id)}/acknowledge`, { method: "POST", body: JSON.stringify({ note: note || null }) }),
  notifications: (unreadOnly = false, limit = 50, offset = 0) => request<{ items: NotificationItem[]; total: number; unread_count: number; limit: number; offset: number }>(`/api/v1/notifications?unread_only=${unreadOnly}&limit=${limit}&offset=${offset}`),
  markNotificationRead: (id: string) => request<NotificationItem>(`/api/v1/notifications/${encodeURIComponent(id)}/read`, { method: "POST" }),
  markAllNotificationsRead: () => request<{ updated: number }>("/api/v1/notifications/read-all", { method: "POST" }),
  notificationChannels: () => request<NotificationChannel[]>("/api/v1/notification-channels"),
  createNotificationChannel: (value: { name: string; channel_type: "TELEGRAM" | "NTFY"; enabled: boolean; server_url?: string; topic?: string }) => request<NotificationChannel>("/api/v1/notification-channels", { method: "POST", body: JSON.stringify(value) }),
  updateNotificationChannel: (id: string, value: { name: string; channel_type: "TELEGRAM" | "NTFY"; enabled: boolean; server_url?: string; topic?: string }) => request<NotificationChannel>(`/api/v1/notification-channels/${encodeURIComponent(id)}`, { method: "PUT", body: JSON.stringify(value) }),
  deleteNotificationChannel: (id: string) => request<void>(`/api/v1/notification-channels/${encodeURIComponent(id)}`, { method: "DELETE" }),
  recoveryPolicies: () => request<{ items: RecoveryPolicy[] }>("/api/v1/recovery/policies?limit=100"),
  saveRecoveryPolicy: (serviceId: string, value: Partial<RecoveryPolicy>) => request<RecoveryPolicy>(`/api/v1/recovery/policies/${encodeURIComponent(serviceId)}`, { method: "PUT", body: JSON.stringify(value) }),
  resetRecoveryCircuit: (serviceId: string, reason: string) => request<RecoveryPolicy>(`/api/v1/recovery/policies/${encodeURIComponent(serviceId)}/circuit-breaker/reset`, { method: "POST", body: JSON.stringify({ reason }) }),
  recoveryDryRun: (serviceId: string, action: string) => request<RecoveryDecision>("/api/v1/recovery/dry-run", { method: "POST", body: JSON.stringify({ service_id: serviceId, action, mode: "DRY_RUN" }) }),
  recoveryActions: () => request<{ items: RecoveryActionRequest[] }>("/api/v1/recovery/actions?limit=50"),
  recoveryMaintenance: () => request<{ items: Array<{ id: string; service_id: string; starts_at: string; ends_at: string; reason: string; enabled: boolean; active_now: boolean; suppress_alerts: boolean }> }>("/api/v1/recovery/maintenance?limit=50"),
  testNotificationChannel: (id: string) => request<{ status: string; notification_id: string }>(`/api/v1/notification-channels/${encodeURIComponent(id)}/test`, { method: "POST" }),
  notificationDeliveries: () => request<NotificationDelivery[]>("/api/v1/notification-deliveries?limit=100"),
  analysisStatus: () => request<AnalysisStatus>("/api/v1/analysis/status"),
  anomalies: (state?: string) => request<{ items: Anomaly[]; total: number; limit: number; offset: number }>(`/api/v1/analysis/anomalies?limit=100${state ? `&state=${encodeURIComponent(state)}` : ""}`),
  trends: () => request<{ items: Trend[]; total: number }>("/api/v1/analysis/trends?limit=100"),
  analysisIncidents: (windowDays = 30) => request<{ incident_count: number; open_count: number; resolved_count: number; mean_resolution_seconds: number | null; repeated_target_count: number; action_count: number; verified_recovery_count: number; execution_success_count: number }>(`/api/v1/analysis/incidents?window_days=${windowDays}`),
  aiProvider: () => request<AIProviderSettings>("/api/v1/ai/provider"),
  updateAIProvider: (value: Pick<AIProviderSettings, "provider" | "automatic_enabled" | "daily_reports_enabled" | "daily_report_time" | "weekly_reports_enabled" | "weekly_report_weekday" | "weekly_report_time" | "report_retention_days">) => request<AIProviderSettings>("/api/v1/ai/provider", { method: "PUT", body: JSON.stringify(value) }),
  aiJobs: () => request<{ items: AIJob[]; total: number; limit: number; offset: number }>("/api/v1/ai/jobs?limit=20"),
  createAIJob: (value: { analysis_type: string; target_key: string; period_start: string; period_end: string; provider?: string }) => request<{ job: AIJob; deduplicated: boolean }>("/api/v1/ai/jobs", { method: "POST", body: JSON.stringify(value) }),
  aiReports: () => request<{ items: Array<{ id: string; analysis_type: string; provider: string; generated_at: string; content: AIResult }>; total: number }>("/api/v1/ai/reports?limit=20"),
  aiUsage: () => request<{ scope: string; provider_calls_today: number; daily_limit: number; timezone: string; tokens: null; cost: null }>("/api/v1/ai/usage"),
};
