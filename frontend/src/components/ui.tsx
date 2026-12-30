import type { HTMLAttributes, ReactNode } from "react";
import { AlertTriangle, Check, CircleHelp, LoaderCircle, Minus, X } from "lucide-react";
import type { Health } from "../lib/api";

const statusMap: Record<string, { label: string; className: string; icon: typeof Check }> = {
  OK: { label: "정상", className: "success", icon: Check },
  CRITICAL: { label: "위험", className: "danger", icon: X },
  WARNING: { label: "주의", className: "warning", icon: AlertTriangle },
  HEALTHY: { label: "정상", className: "success", icon: Check },
  HEALTHY_STATUS: { label: "정상", className: "success", icon: Check },
  RUNNING: { label: "실행 중", className: "success", icon: Check },
  DEGRADED: { label: "저하", className: "warning", icon: AlertTriangle },
  UNHEALTHY: { label: "장애", className: "danger", icon: X },
  FAILED: { label: "실패", className: "danger", icon: X },
  OFFLINE: { label: "오프라인", className: "muted", icon: Minus },
  STOPPED: { label: "중지됨", className: "muted", icon: Minus },
  STALE: { label: "오래된 관측", className: "warning", icon: AlertTriangle },
  UNKNOWN: { label: "확인 중", className: "unknown", icon: CircleHelp },
  WARMING_UP: { label: "준비 중", className: "unknown", icon: LoaderCircle },
  NOT_CONFIGURED: { label: "미구성", className: "muted", icon: Minus },
  UNAVAILABLE: { label: "연결 불가", className: "warning", icon: AlertTriangle },
  OBSERVED: { label: "관측됨", className: "success", icon: Check },
  DISABLED: { label: "비활성", className: "muted", icon: Minus },
  IDLE: { label: "대기", className: "muted", icon: Minus },
  SUCCESS: { label: "완료", className: "success", icon: Check },
};

export function Badge({ value, label }: { value: string | Health; label?: string }) {
  const item = statusMap[value] ?? { label: value || "상태 없음", className: "unknown", icon: CircleHelp };
  const Icon = item.icon;
  return <span className={`badge ${item.className}`}><Icon size={13} strokeWidth={2.4} aria-hidden="true" />{label ?? item.label}</span>;
}
export function Card({ children, className = "", ...props }: HTMLAttributes<HTMLElement>) { return <section className={`card ${className}`} {...props}>{children}</section>; }
export function CardHeading({ eyebrow, title, action }: { eyebrow?: string; title: string; action?: ReactNode }) { return <div className="card-heading"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h2>{title}</h2></div>{action}</div>; }
export function Progress({ value, tone = "blue" }: { value: number | null; tone?: string }) {
  return <div className="progress-track" role="meter" aria-label="사용률" aria-valuenow={value ?? undefined} aria-valuemin={0} aria-valuemax={100}><div className={`progress-fill ${tone}`} style={{ width: value == null ? "0%" : `${Math.max(0, Math.min(value, 100))}%` }} /></div>;
}
export function Empty({ title, detail }: { title: string; detail: string }) { return <div className="empty"><span className="empty-icon"><CircleHelp size={20} /></span><strong>{title}</strong><p>{detail}</p></div>; }
export function ErrorState({ detail = "요청을 완료하지 못했습니다." }: { detail?: string }) { return <div className="inline-error"><AlertTriangle size={16} />{detail}</div>; }
export function Loading({ label = "관측 정보를 불러오는 중" }: { label?: string }) { return <div className="loading"><LoaderCircle size={20} className="spin" />{label}</div>; }
