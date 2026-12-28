import { useQuery } from "@tanstack/react-query";
import { Activity, ArrowUpRight, Clock3, ShieldCheck, TrendingUp } from "lucide-react";
import { Link } from "react-router";
import { api } from "../lib/api";
import { when } from "../lib/format";
import { Badge, Card, CardHeading, Empty, ErrorState, Loading } from "./ui";
import AIAnalysisPanel from "./AIAnalysisPanel";

const sections = [
  ["overview", "종합"],
  ["anomalies", "이상징후"],
  ["trends", "자원 추세"],
  ["ai-jobs", "AI 분석"],
  ["ai-reports", "관제 보고서"],
  ["analysis-settings", "분석 설정"],
];

export default function AnalysisPage() {
  const status = useQuery({ queryKey: ["analysis-status"], queryFn: api.analysisStatus, refetchInterval: 30_000 });
  const anomalies = useQuery({ queryKey: ["analysis-anomalies"], queryFn: () => api.anomalies(), refetchInterval: 30_000 });
  const trends = useQuery({ queryKey: ["analysis-trends"], queryFn: api.trends, refetchInterval: 60_000 });
  const incidents = useQuery({ queryKey: ["analysis-incidents"], queryFn: () => api.analysisIncidents(), refetchInterval: 60_000 });
  const services = useQuery({ queryKey: ["services", "analysis-overview"], queryFn: () => api.services(100), refetchInterval: 30_000 });
  const jobs = useQuery({ queryKey: ["ai-jobs"], queryFn: api.aiJobs, refetchInterval: 5_000 });
  const provider = useQuery({ queryKey: ["ai-provider"], queryFn: api.aiProvider, refetchInterval: 30_000 });
  const usage = useQuery({ queryKey: ["ai-usage"], queryFn: api.aiUsage, refetchInterval: 30_000 });
  const activeAnomalies = anomalies.data?.items.filter((item) => item.state !== "RESOLVED") ?? [];
  const latestJob = jobs.data?.items[0];
  const latestTrend = trends.data?.items.slice(0, 4) ?? [];

  return <>
    <div className="page-title"><div><div className="eyebrow">HomePilot / 통계 및 AI</div><h1>종합 분석 관제</h1><p>통계 기반 이상징후와 자원 추세, 읽기 전용 분석 작업을 실제 관측 결과에 따라 확인합니다.</p></div><Link to="/office#ai-analyst" className="text-link">가상 사무실 <ArrowUpRight size={14} /></Link></div>
    <nav className="analysis-section-nav" aria-label="분석 메뉴">{sections.map(([id, label]) => <a key={id} href={`#${id}`}>{label}</a>)}</nav>

    <section id="overview" className="analysis-overview" aria-label="분석 종합 상태">
      <Card><span>관측 대상</span><strong>{services.isError ? "확인 불가" : services.data?.total ?? "—"}</strong></Card>
      <Card><span>활성 이상징후</span><strong>{anomalies.isError ? "확인 불가" : activeAnomalies.length}</strong></Card>
      <Card><span>통계 분석 엔진</span><strong>{status.isError ? "확인 불가" : status.data?.enabled ? "실행 설정됨" : "비활성"}</strong><small>{when(status.data?.last_run?.completed_at)}</small></Card>
      <Card><span>최근 AI 작업</span><strong>{jobs.isError ? "확인 불가" : latestJob?.status ?? "작업 없음"}</strong><small>{latestJob ? `${latestJob.provider} · ${when(latestJob.created_at)}` : "실제 작업이 없으면 진행률을 표시하지 않습니다."}</small></Card>
      <Card><span>AI Provider / 오늘 사용</span><strong>{provider.isError ? "확인 불가" : provider.data?.provider ?? "—"}</strong><small>{usage.data ? `${usage.data.provider_calls_today} / ${usage.data.daily_limit}회 · ${usage.data.timezone}` : usage.isError ? "사용량 확인 불가" : "사용량 조회 중"}</small></Card>
      <Card><span>최근 장애 / 복구</span><strong>{incidents.isError ? "확인 불가" : incidents.data ? `${incidents.data.open_count}건 열림` : "—"}</strong><small>{incidents.data ? `${incidents.data.resolved_count}건 해결 · 최근 30일` : "실제 incident API 기준"}</small></Card>
    </section>

    <div className="page-title analysis-subtitle"><div><div className="eyebrow">분석 엔진</div><h2>통계 분석</h2></div><span className="restricted-chip"><ShieldCheck size={14} /> 읽기 전용 · 조치 자동 실행 없음</span></div>
    <Card className="analysis-status"><div className="analysis-status-icon"><Activity size={20} /></div><div><div className="eyebrow">분석 엔진</div><strong>{status.data?.enabled ? "사용 설정됨" : status.isError ? "상태 확인 불가" : "비활성"}</strong><small>{status.data ? `알고리즘 ${status.data.algorithm_version} · ${status.data.interval_seconds}초 주기 · 최소 표본 ${status.data.min_samples}` : "실제 분석 API 상태를 기다리는 중"}</small></div><div className="analysis-last"><span>최근 분석</span><strong>{when(status.data?.last_run?.completed_at)}</strong><small>{status.data?.last_run ? `${status.data.last_run.sample_count}개 표본 · 이상징후 ${status.data.last_run.anomaly_count}건 · ${status.data.last_run.status}` : "실행 기록 없음"}</small></div></Card>

    <div className="analysis-grid">
      <Card className="table-card" id="anomalies"><CardHeading eyebrow="통계 기준선" title="이상징후" />{anomalies.isPending ? <Loading /> : anomalies.isError ? <ErrorState detail={anomalies.error.message} /> : activeAnomalies.length ? <div className="analysis-list">{activeAnomalies.map((item) => <article className="analysis-row" key={item.id}><span className="analysis-dot active" /><div><div className="analysis-row-title"><strong>{item.target_name}</strong><Badge value={item.severity} /><Badge value={item.quality} /></div><p>{item.metric} · 관측 {item.value.toFixed(2)} / 기준선 {item.baseline.toFixed(2)} · 편차 {item.deviation_score?.toFixed(2) ?? "확인 불가"}</p><small>{item.sample_count}개 기준 표본 · {item.algorithm} · {item.source}/{item.scope} · {when(item.first_seen_at)}</small></div></article>)}</div> : <Empty title="활성 이상징후가 없습니다" detail="표본이 부족하거나 관측 결과가 없습니다. 데이터가 없는 상태를 정상으로 간주하지 않습니다." />}</Card>
      <Card className="table-card" id="trends"><CardHeading eyebrow="관측 데이터 기반" title="자원 사용량 추세" />{trends.isPending ? <Loading /> : trends.isError ? <ErrorState detail={trends.error.message} /> : latestTrend.length ? <div className="analysis-list">{latestTrend.map((item, index) => <article className="analysis-row" key={`${item.target_type}-${item.target_id}-${item.metric}-${index}`}><span className="analysis-trend-icon"><TrendingUp size={16} /></span><div><div className="analysis-row-title"><strong>{item.target_name} · {item.metric}</strong><Badge value={item.quality} /></div><p>{item.status} · 현재 {item.current_value == null ? "확인 불가" : item.current_value.toFixed(2)}{item.slope_per_hour == null ? "" : ` · 시간당 변화 ${item.slope_per_hour.toFixed(3)}`}</p><small>{item.sample_count}개 관측 · {when(item.computed_at)}</small></div><Clock3 size={14} /></article>)}</div> : <Empty title="추세 데이터가 없습니다" detail="실제 관측 표본이 준비되면 추세를 표시합니다." />}</Card>
    </div>

    <Card className="table-card"><CardHeading eyebrow="최근 30일 실제 incident" title="장애 및 복구 요약" action={<Link to="/recovery" className="text-link">복구 관리 <ArrowUpRight size={14} /></Link>} />{incidents.isPending ? <Loading /> : incidents.isError ? <ErrorState detail={incidents.error.message} /> : <div className="analysis-stats"><div><span>장애</span><strong>{incidents.data.incident_count}</strong></div><div><span>열림</span><strong>{incidents.data.open_count}</strong></div><div><span>해결</span><strong>{incidents.data.resolved_count}</strong></div><div><span>평균 해결 시간</span><strong>{incidents.data.mean_resolution_seconds == null ? "자료 없음" : `${Math.round(incidents.data.mean_resolution_seconds / 60)}분`}</strong></div><div><span>반복 대상</span><strong>{incidents.data.repeated_target_count}</strong></div><div><span>검증된 복구</span><strong>{incidents.data.verified_recovery_count}</strong></div></div>}</Card>

    <div className="page-title analysis-subtitle" id="ai-jobs"><div><div className="eyebrow">Provider 결과와 사용량은 통계 상태와 별도</div><h2>AI 분석 작업 및 보고서</h2></div></div>
    <AIAnalysisPanel />
  </>;
}
