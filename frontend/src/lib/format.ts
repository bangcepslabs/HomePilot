export function bytes(value: number | null | undefined): string {
  if (value == null || !Number.isFinite(value)) return "확인 불가";
  if (value < 1024) return `${value} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let amount = value / 1024; let index = 0;
  while (amount >= 1024 && index < units.length - 1) { amount /= 1024; index += 1; }
  return `${amount.toFixed(1)} ${units[index]}`;
}
export function percent(value: number | null | undefined): string { return value == null ? "확인 불가" : `${value.toFixed(1)}%`; }
const eventTypeLabels: Record<string, string> = {
  SERVICE_OFFLINE: "서비스 연결 끊김",
  HEALTH_CHANGED: "서비스 상태 변경",
  SERVICE_RECOVERED: "서비스 복구 확인",
  SERVICE_ONLINE: "서비스 정상 확인",
  HEALTH_CHECK_FAILED: "상태 확인 실패",
  DATA_STALE: "관측 데이터 오래됨",
  INCIDENT_OPENED: "장애 사건 시작",
  INCIDENT_RESOLVED: "장애 사건 복구",
  SERVICE_DISCOVERED: "서비스 발견 후보",
};
export function eventTypeLabel(value: string | null | undefined): string {
  if (!value) return "이벤트 유형 확인 불가";
  const label = eventTypeLabels[value];
  return typeof label === "string" ? label : value;
}
export function when(value: string | null | undefined): string {
  if (!value) return "관측 기록 없음";
  const date = new Date(value);
  const stored = typeof localStorage === "undefined" ? null : localStorage.getItem("homepilot-timezone");
  const timezone = ["Asia/Seoul", "UTC", "Asia/Tokyo", "America/Los_Angeles", "Europe/London"].includes(stored ?? "") ? stored! : "Asia/Seoul";
  return Number.isNaN(date.valueOf()) ? "시간 정보 없음" : new Intl.DateTimeFormat("ko-KR", { dateStyle: "short", timeStyle: "medium", timeZone: timezone }).format(date);
}
export function compactDuration(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return "확인 불가";
  const d = Math.floor(seconds / 86400); const h = Math.floor(seconds % 86400 / 3600); const m = Math.floor(seconds % 3600 / 60);
  return d ? `${d}일 ${h}시간` : h ? `${h}시간 ${m}분` : `${m}분`;
}
