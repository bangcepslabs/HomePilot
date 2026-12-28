import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BrainCircuit, CalendarClock, ShieldAlert } from "lucide-react";
import { api } from "../lib/api";
import { when } from "../lib/format";
import { Badge, Card, CardHeading, ErrorState, Loading } from "./ui";

const types = ["ANOMALY_ANALYSIS", "INCIDENT_ANALYSIS", "DAILY_REPORT", "WEEKLY_REPORT"] as const;

export default function AIAnalysisPanel() {
  const client = useQueryClient();
  const provider = useQuery({ queryKey: ["ai-provider"], queryFn: api.aiProvider });
  const jobs = useQuery({ queryKey: ["ai-jobs"], queryFn: api.aiJobs, refetchInterval: 3000 });
  const reports = useQuery({ queryKey: ["ai-reports"], queryFn: api.aiReports });
  const usage = useQuery({ queryKey: ["ai-usage"], queryFn: api.aiUsage });
  const [kind, setKind] = useState<(typeof types)[number]>("ANOMALY_ANALYSIS");
  const now = new Date();
  const start = new Date(now.getTime() - (kind === "WEEKLY_REPORT" ? 7 : kind === "DAILY_REPORT" ? 1 : 24) * 60 * 60 * 1000);
  const create = useMutation({ mutationFn: () => api.createAIJob({ analysis_type: kind, target_key: "system", period_start: start.toISOString(), period_end: now.toISOString() }), onSuccess: () => { void client.invalidateQueries({ queryKey: ["ai-jobs"] }); } });
  const save = useMutation({ mutationFn: api.updateAIProvider, onSuccess: (value) => { client.setQueryData(["ai-provider"], value); } });
  if (provider.isPending) return <Card><Loading label="분석 Provider 상태를 확인하고 있습니다" /></Card>;
  if (provider.isError || !provider.data) return <Card><ErrorState detail={provider.error?.message ?? "Provider 상태를 읽지 못했습니다"} /></Card>;
  const settings = provider.data;
  return <div className="ai-panel">
    <Card id="ai-provider">
      <CardHeading eyebrow="AI 분석 · 읽기 전용" title="분석 Provider" />
      <div className="ai-provider-row"><span className="ai-provider-icon"><BrainCircuit size={18} /></span><div><strong>{settings.provider}</strong><small>Codex CLI: {settings.codex_enabled ? "명시적 활성 설정" : "비활성"} · 자동 분석: {settings.automatic_enabled ? "활성" : "비활성"}</small></div><Badge value={settings.provider} /></div>
      <p className="ai-safety-note"><ShieldAlert size={16} /> 분석 추천은 관제 데이터만 읽습니다. 복구 요청, Executor 호출, Docker 제어를 수행하지 않습니다.</p>
      <div className="ai-form"><label>분석 유형<select value={kind} onChange={(event) => setKind(event.target.value as (typeof types)[number])}>{types.map((item) => <option key={item} value={item}>{item}</option>)}</select></label><button className="button primary" disabled={create.isPending} onClick={() => create.mutate()}>{create.isPending ? "요청 중…" : "분석 요청"}</button></div>
      {create.isError && <p className="ai-error" role="alert">{create.error.message}</p>}
      {usage.data && <p className="ai-usage">HomePilot 자체 Provider 호출 {usage.data.provider_calls_today} / {usage.data.daily_limit}회 · {usage.data.timezone} 기준 · token 및 비용 정보는 제공하지 않습니다.</p>}
    </Card>
    <Card id="analysis-settings">
      <CardHeading eyebrow="선택적 예약" title="보고서 설정" />
      <p className="ai-muted">초기 예약은 비활성화되어 있습니다. 활성화하면 저장된 시각 이후 미처리된 현재 기간 보고서를 최대 한 번 대기열에 넣습니다.</p>
      <div className="ai-settings-grid">
        <label>Provider<select value={settings.provider} onChange={(event) => save.mutate({ ...settings, provider: event.target.value })}><option value="RULE">Rule Provider</option>{settings.mock_available && <option value="MOCK">Mock Provider (TEST 전용)</option>}{settings.codex_enabled && <option value="CODEX_CLI">Codex CLI</option>}</select></label>
        <label className="ai-check"><input type="checkbox" checked={settings.daily_reports_enabled} onChange={(event) => save.mutate({ ...settings, daily_reports_enabled: event.target.checked })} /> 일간 보고서 예약</label>
        <label>일간 생성 시각<input type="time" value={settings.daily_report_time} onChange={(event) => save.mutate({ ...settings, daily_report_time: event.target.value })} /></label>
        <label className="ai-check"><input type="checkbox" checked={settings.weekly_reports_enabled} onChange={(event) => save.mutate({ ...settings, weekly_reports_enabled: event.target.checked })} /> 주간 보고서 예약</label>
        <label>주간 생성 시각<input type="time" value={settings.weekly_report_time} onChange={(event) => save.mutate({ ...settings, weekly_report_time: event.target.value })} /></label>
        <label>보고서 보존 일수<input type="number" min="1" max="3650" value={settings.report_retention_days} onChange={(event) => save.mutate({ ...settings, report_retention_days: Number(event.target.value) })} /></label>
      </div>
      {save.isError && <p className="ai-error" role="alert">설정 저장에 실패했습니다: {save.error.message}</p>}
    </Card>
    <Card id="ai-job-list">
      <CardHeading eyebrow="비동기 처리" title="최근 분석 작업" />
      {jobs.isError ? <ErrorState detail={jobs.error.message} /> : jobs.isPending ? <Loading /> : jobs.data.items.length ? <div className="ai-job-list">{jobs.data.items.slice(0, 10).map((job) => <article key={job.id}><div><strong>{job.analysis_type}</strong><small>{job.provider} · {when(job.created_at)}</small></div><Badge value={job.status} />{job.error_code && <small>{job.error_code}</small>}{job.result && <div className="ai-result"><p>{job.result.summary}</p><small>근거 {job.result.evidence_refs.length}개 · {job.result.uncertainty.join(" ")}</small>{job.result.findings.map((finding, index) => <p key={`${job.id}-${index}`}><strong>{finding.title}</strong> {finding.detail}</p>)}{job.result.recommended_checks.map((check) => <p key={check}>확인 권장: {check}</p>)}</div>}</article>)}</div> : <p className="ai-muted">분석 작업이 없습니다.</p>}
    </Card>
    <Card id="ai-reports">
      <CardHeading eyebrow="Rule 또는 Provider 결과" title="보고서 보관함" />
      {reports.isError ? <ErrorState detail={reports.error.message} /> : reports.isPending ? <Loading /> : reports.data.items.length ? <div className="ai-job-list">{reports.data.items.slice(0, 10).map((report) => <article key={report.id}><div><strong>{report.analysis_type}</strong><small>{report.provider} · {when(report.generated_at)}</small></div><p>{report.content.summary}</p><details><summary>보고서 상세</summary><p>심각도: {report.content.severity}</p><p>근거 {report.content.evidence_refs.length}건 · 불확실성: {report.content.uncertainty.join(" · ") || "추가 불확실성 없음"}</p>{report.content.findings.map((finding, index) => <p key={`${report.id}-${index}`}><strong>{finding.title}</strong> {finding.detail}</p>)}{report.content.recommended_checks.map((check) => <p key={check}>점검 권장: {check}</p>)}</details></article>)}</div> : <p className="ai-muted"><CalendarClock size={15} /> 저장된 보고서가 없습니다.</p>}
    </Card>
  </div>;
}
