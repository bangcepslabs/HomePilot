import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, ShieldAlert } from "lucide-react";
import { api, type RecoveryPolicy } from "../lib/api";
import { when } from "../lib/format";
import { Badge, Card, CardHeading, Empty, ErrorState, Loading } from "./ui";

const ACTIONS = ["HEALTH_CHECK", "START", "STOP", "RESTART"];

export default function RecoveryPage() {
  const client = useQueryClient();
  const services = useQuery({ queryKey: ["services", "recovery"], queryFn: () => api.services(100) });
  const policies = useQuery({ queryKey: ["recovery-policies"], queryFn: api.recoveryPolicies });
  const actions = useQuery({ queryKey: ["recovery-actions"], queryFn: api.recoveryActions, refetchInterval: 15_000 });
  const maintenance = useQuery({ queryKey: ["recovery-maintenance"], queryFn: api.recoveryMaintenance });
  const [serviceId, setServiceId] = useState("");
  const [action, setAction] = useState("HEALTH_CHECK");
  const [decision, setDecision] = useState<Awaited<ReturnType<typeof api.recoveryDryRun>> | null>(null);
  const [message, setMessage] = useState("");
  const [policyActions, setPolicyActions] = useState<Record<string, string[]>>({});
  const dryRun = useMutation({ mutationFn: () => api.recoveryDryRun(serviceId, action), onSuccess: setDecision, onError: (error: Error) => setMessage(error.message) });
  const savePolicy = useMutation({
    mutationFn: async ({ policy, enabled, allowedActions }: { policy: RecoveryPolicy; enabled: boolean; allowedActions: string[] }) => {
      const password = window.prompt("정책 변경을 확인하려면 관리자 비밀번호를 다시 입력하세요.");
      if (!password) throw new Error("재인증이 취소되었습니다.");
      await api.reauth(password);
      return api.saveRecoveryPolicy(policy.service_id, {
        enabled,
        allowed_actions: allowedActions,
        allowed_incident_types: policy.allowed_incident_types,
        minimum_consecutive_failures: policy.minimum_consecutive_failures,
        minimum_incident_seconds: policy.minimum_incident_seconds,
        maximum_attempts: policy.maximum_attempts,
        cooldown_seconds: policy.cooldown_seconds,
        execution_timeout_seconds: policy.execution_timeout_seconds,
        verification_timeout_seconds: policy.verification_timeout_seconds,
        hourly_limit: policy.hourly_limit,
        daily_limit: policy.daily_limit,
        approval_required: true,
        automatic_dependencies_verified: policy.automatic_dependencies_verified,
      });
    },
    onSuccess: () => { setMessage("정책을 저장했습니다. 실행은 승인 및 격리 Mock 실행기가 별도로 제한합니다."); void client.invalidateQueries({ queryKey: ["recovery-policies"] }); },
    onError: (error: Error) => setMessage(error.message),
  });

  const serviceItems = services.data?.items ?? [];
  return <>
    <header className="page-title"><div><div className="eyebrow">안전한 복구 절차</div><h1>복구 관리</h1><p>상태 확인과 정책을 검토합니다. 운영 서비스 제어는 비활성화되어 있습니다.</p></div><span className="restricted-chip"><ShieldCheck size={14} /> 운영 실행기 비활성</span></header>
    <Card className="docker-notice"><span className="notice-icon"><ShieldAlert size={19} /></span><div><strong>DRY_RUN 기본 모드</strong><p>HomePilot API에는 Docker Socket이 연결되지 않습니다. 실제 START, STOP, RESTART 요청은 실행되지 않습니다. 격리 테스트의 Mock 실행도 TEST 환경에서만 허용됩니다.</p></div></Card>
    <div className="preferences-grid">
      <Card><CardHeading eyebrow="관측 근거" title="복구 가능성 Dry Run" />
        <div className="field-grid"><label>서비스<select aria-label="Dry Run 서비스" value={serviceId} onChange={(event) => { setServiceId(event.target.value); setDecision(null); }}><option value="">서비스 선택</option>{serviceItems.map((service) => <option value={service.id} key={service.id}>{service.name} · {service.health_state}</option>)}</select></label><label>요청 유형<select aria-label="Dry Run 동작" value={action} onChange={(event) => { setAction(event.target.value); setDecision(null); }}>{ACTIONS.map((value) => <option key={value}>{value}</option>)}</select></label></div>
        <button className="button primary" disabled={!serviceId || dryRun.isPending} onClick={() => { setMessage(""); dryRun.mutate(); }}>Dry Run 평가</button>
        {message && <p role="status" className="field-help">{message}</p>}
        {decision && <div className="sensor-block"><div className="alert-row-title"><strong>판정</strong><Badge value={decision.allowed ? "ALLOWED" : "BLOCKED"} /><Badge value={decision.service_health} /></div><p>{decision.expected_impact}</p>{decision.reasons.length > 0 && <ul>{decision.reasons.map((reason) => <li key={reason}>{reason}</li>)}</ul>}<small>정책 버전: {decision.policy_version ?? "없음"} · 실행 가능: 아니요</small></div>}
      </Card>
      <Card><CardHeading eyebrow="정책 변경 시 관리자 재인증" title="복구 정책" />
        {policies.isPending ? <Loading /> : policies.isError ? <ErrorState detail={policies.error.message} /> : <>
          {policies.data.items.length ? <div className="event-list">{policies.data.items.map((policy) => { const allowedActions = policyActions[policy.id] ?? policy.allowed_actions; const evaluation = policy.evaluation; const resetCircuit = async () => { const reason = window.prompt("Circuit breaker 해제 사유를 8자 이상 입력하세요."); if (!reason) return; const password = window.prompt("관리자 재인증 비밀번호를 입력하세요."); if (!password) return; try { await api.reauth(password); await api.resetRecoveryCircuit(policy.service_id, reason); await client.invalidateQueries({ queryKey: ["recovery-policies"] }); await client.invalidateQueries({ queryKey: ["services"] }); setMessage("Circuit breaker를 해제했습니다. 실행 제한과 cooldown은 유지됩니다."); } catch (error) { setMessage(error instanceof Error ? error.message : "Circuit breaker 해제 실패"); } }; return <div className="event-row" key={policy.id}><div className="event-copy"><strong>{serviceItems.find((service) => service.id === policy.service_id)?.name ?? policy.service_id}</strong><small>자동 실행 런타임 {policy.automatic_runtime_enabled ? "격리 TEST에서 허용" : "비활성"} · 정책 {policy.enabled ? "활성" : "비활성"} · 승인 {policy.approval_required ? "필수" : "불필요"}</small><small>마지막 평가 {evaluation ? `${when(evaluation.last_evaluated_at)} · ${evaluation.last_result} · ${evaluation.last_reason}` : "아직 없음"}</small><small>장애 관측 {evaluation?.consecutive_failures ?? 0}회 · Incident 시도 {evaluation?.incident_attempt_count ?? 0}/{policy.maximum_attempts} · 시간 {evaluation?.hourly_attempt_count ?? 0}/{policy.hourly_limit} · 하루 {evaluation?.daily_attempt_count ?? 0}/{policy.daily_limit}</small><small>Cooldown 종료 {when(evaluation?.cooldown_until)} · 의존성 검토 {policy.automatic_dependencies_verified ? "확인됨" : "미확인, 자동 실행 차단"}</small>{policy.circuit_open && <small>관리자 개입 필요 · {policy.circuit_open_reason} · 개방 {when(policy.circuit_opened_at)}</small>}<div className="service-tools">{ACTIONS.slice(1).map((value) => <label key={value}><input type="checkbox" checked={allowedActions.includes(value)} onChange={(event) => setPolicyActions((current) => ({ ...current, [policy.id]: event.target.checked ? [...allowedActions, value] : allowedActions.filter((item) => item !== value) }))} />{value}</label>)}</div></div><Badge value={policy.circuit_open ? "CIRCUIT_OPEN" : policy.enabled ? "ENABLED" : "DISABLED"} /><button className="button subtle-button" disabled={savePolicy.isPending} onClick={() => savePolicy.mutate({ policy, enabled: policy.enabled, allowedActions })}>작업 저장</button><button className="button subtle-button" disabled={savePolicy.isPending} onClick={() => savePolicy.mutate({ policy, enabled: !policy.enabled, allowedActions })}>{policy.enabled ? "비활성화" : "활성화"}</button>{policy.circuit_open && <button className="button subtle-button" onClick={() => void resetCircuit()}>Breaker 수동 해제</button>}</div>; })}</div> : <Empty title="등록된 복구 정책이 없습니다" detail="정책은 서비스별로 명시적으로 생성해야 하며 자동 복구는 기본 비활성입니다." />}
          {serviceItems.filter((service) => !policies.data.items.some((policy) => policy.service_id === service.id)).length > 0 && <button className="button subtle-button" onClick={async () => { const service = serviceItems.find((item) => item.id === serviceId) ?? serviceItems.find((item) => !policies.data.items.some((policy) => policy.service_id === item.id)); if (!service) return; const password = window.prompt("기본 비활성 정책을 생성하려면 관리자 비밀번호를 다시 입력하세요."); if (!password) return; try { await api.reauth(password); await api.saveRecoveryPolicy(service.id, { enabled: false, allowed_actions: [], allowed_incident_types: ["SERVICE_HEALTH"], approval_required: true }); await client.invalidateQueries({ queryKey: ["recovery-policies"] }); setMessage("비활성 기본 정책을 생성했습니다."); } catch (error) { setMessage(error instanceof Error ? error.message : "정책 생성에 실패했습니다."); } }}>선택 서비스에 비활성 정책 생성</button>}
        </>}
      </Card>
    </div>
    <Card className="table-card"><CardHeading eyebrow="감사 가능한 요청" title="최근 요청" />{actions.isPending ? <Loading /> : actions.isError ? <ErrorState detail={actions.error.message} /> : actions.data.items.length ? <div className="event-list">{actions.data.items.map((item) => <div className="event-row" key={item.id}><div className="event-copy"><strong>{item.action_type} · {item.service_id}</strong><small>작업 {item.status} · 실행 결과 {item.execution_result ?? "미실행"} · 복구 검증 {item.verification_state ?? "대기 전"}</small><small>{item.result_summary ?? "추가 결과 설명 없음"} · 요청 {when(item.requested_at)}</small>{item.verification_started_at && <small>검증 시작 {when(item.verification_started_at)} · 기한 {when(item.verification_deadline_at)} · 정상 관측 {item.verification_consecutive_successes}회 · 최근 관측 {when(item.verification_last_observed_at)}</small>}{item.verification_reason && <small>검증 사유: {item.verification_reason}</small>}</div><Badge value={item.status} /></div>)}</div> : <Empty title="복구 요청이 없습니다" detail="Dry Run 결과와 승인 이력이 이곳에 나타납니다." />}</Card>
    <Card className="table-card"><CardHeading eyebrow="알림 억제 설정" title="유지보수 구간" />{maintenance.isPending ? <Loading /> : maintenance.isError ? <ErrorState detail={maintenance.error.message} /> : maintenance.data.items.length ? <div className="event-list">{maintenance.data.items.map((item) => <div className="event-row" key={item.id}><div className="event-copy"><strong>{item.service_id} · {item.reason}</strong><small>{when(item.starts_at)} — {when(item.ends_at)} · 알림 억제 {item.suppress_alerts ? "켜짐" : "꺼짐"}</small></div><Badge value={item.active_now ? "ACTIVE" : item.enabled ? "SCHEDULED_OR_EXPIRED" : "ENDED"} /></div>)}</div> : <Empty title="예약된 유지보수 구간이 없습니다" detail="유지보수는 관측 상태와 incident 기록을 지우지 않습니다." />}</Card>
  </>;
}
