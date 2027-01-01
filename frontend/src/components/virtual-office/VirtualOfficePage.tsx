import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ArrowUpRight, Minus, Plus, RotateCcw, ShieldCheck } from "lucide-react";
import { Link } from "react-router";
import { api } from "../../lib/api";
import { when } from "../../lib/format";
import { useTheme } from "../../lib/theme";
import { Badge, Card, CardHeading, Empty, ErrorState, Loading } from "../ui";
import { combineOfficeServices, completeOfficePositions, serviceRole } from "./model";
import OfficePreferencesPanel from "./OfficePreferencesPanel";
import { useOfficePreferences } from "./officePreferences";
import { usePrefersReducedMotion } from "./usePrefersReducedMotion";

const OfficeCanvas = lazy(() => import("./OfficeCanvas"));
const stateLabels: Record<string, string> = { UNKNOWN: "상태 확인 중", IDLE: "휴식 중", WORKING: "확인된 작업 중", SUCCESS: "최근 작업 완료", WARNING: "주의 필요", ERROR: "작업 실패", OFFLINE: "자리 비움" };
const recoveryLabels: Record<string, string> = { REQUESTED: "복구 요청", AWAITING_APPROVAL: "관리자 승인 대기", APPROVED: "승인됨 · 실행 대기", QUEUED: "복구 작업 대기", RUNNING: "복구 작업 실행", VERIFYING: "신규 관측 검증 중", SUCCEEDED: "복구 검증 성공", FAILED: "복구 검증 실패", REJECTED: "관리자 거부", CANCELLED: "복구 취소", EXPIRED: "승인 만료", UNKNOWN_OUTCOME: "복구 결과 미확정", BLOCKED: "복구 검증 차단", CIRCUIT_OPEN: "자동 복구 차단 · 관리자 확인 필요", SIMULATED: "모의 실행 · 실제 조치 없음" };

export default function VirtualOfficePage() {
  const refreshSeconds = useTheme((state) => state.refreshSeconds);
  const theme = useTheme((state) => state.theme);
  const servicesQuery = useQuery({ queryKey: ["services", 0], queryFn: () => api.services(100, 0), refetchInterval: refreshSeconds * 1000 });
  const statesQuery = useQuery({ queryKey: ["characters"], queryFn: api.characterStates, refetchInterval: refreshSeconds * 1000 });
  const docker = useQuery({ queryKey: ["docker", 100], queryFn: () => api.docker(100), refetchInterval: refreshSeconds * 1000 });
  const aiProvider = useQuery({ queryKey: ["ai-provider"], queryFn: api.aiProvider, refetchInterval: refreshSeconds * 1000 });
  const aiJobs = useQuery({ queryKey: ["ai-jobs"], queryFn: api.aiJobs, refetchInterval: refreshSeconds * 1000 });
  const storedZoom = useOfficePreferences((state) => state.zoom);
  const setStoredZoom = useOfficePreferences((state) => state.setZoom);
  const pan = useOfficePreferences((state) => state.pan);
  const setPan = useOfficePreferences((state) => state.setPan);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [zoom, setZoom] = useState(storedZoom);
  const characterPreferences = useOfficePreferences((state) => state.characters);
  const getCharacter = useOfficePreferences((state) => state.getCharacter);
  const order = useOfficePreferences((state) => state.order);
  const officeLook = useOfficePreferences((state) => state.look);
  const decorations = useOfficePreferences((state) => state.decorations);
  const columns = useOfficePreferences((state) => state.columns);
  const positions = useOfficePreferences((state) => state.positions);
  const savePositions = useOfficePreferences((state) => state.savePositions);
  const [layoutEditing, setLayoutEditing] = useState(false);
  const [layoutDraft, setLayoutDraft] = useState(positions);
  const services = useMemo(() => {
    const joined = combineOfficeServices(servicesQuery.data?.items ?? [], statesQuery.data ?? []);
    return [...joined].sort((a, b) => {
      const ai = order.indexOf(a.service.id); const bi = order.indexOf(b.service.id);
      return (ai < 0 ? Number.MAX_SAFE_INTEGER : ai) - (bi < 0 ? Number.MAX_SAFE_INTEGER : bi);
    });
  }, [servicesQuery.data, statesQuery.data, order]);
  const completedPositions = useMemo(
    () => completeOfficePositions(services.map((item) => item.service.id), positions, columns, decorations),
    [services, positions, columns, decorations],
  );
  useEffect(() => {
    if (!servicesQuery.data || servicesQuery.isError) return;
    const missing = Object.fromEntries(
      Object.entries(completedPositions).filter(([id]) => !positions[id]),
    );
    if (Object.keys(missing).length) savePositions({ ...positions, ...missing });
  }, [completedPositions, positions, savePositions, servicesQuery.data, servicesQuery.isError]);
  const officeTheme = officeLook === "DAY" ? "light" : officeLook === "NIGHT" ? "dark" : theme;
  const [canvasReady, setCanvasReady] = useState(true);
  const prefersReducedMotion = usePrefersReducedMotion();
  const [reducedMotionOverride, setReducedMotionOverride] = useState<boolean | null>(null);
  const reducedMotion = reducedMotionOverride ?? prefersReducedMotion;
  const selected = services.find((item) => item.service.id === selectedId) ?? services[0];
  const selectedCharacter = selected ? getCharacter(selected.service.id, selected.service.name) : undefined;
  const roleNames = { operator: "운영 담당", engineer: "시스템 엔지니어", analyst: "분석 담당", archivist: "기록 담당", coordinator: "조정 담당" } as const;
  const events = useQuery({ queryKey: ["events", 5, 0, selected?.service.id], queryFn: () => api.events(5, 0, { serviceId: selected?.service.id }), enabled: Boolean(selected), refetchInterval: refreshSeconds * 2_000 });
  const incidents = useQuery({ queryKey: ["office-incidents", selected?.service.id], queryFn: () => api.incidents({ targetId: selected?.service.id, limit: 5 }), enabled: Boolean(selected), refetchInterval: refreshSeconds * 2_000 });
  const unavailable = servicesQuery.isError || statesQuery.isError;
  const latestAIJob = aiJobs.data?.items[0];
  const [expiredAIJobId, setExpiredAIJobId] = useState<string | null>(null);
  useEffect(() => {
    if (latestAIJob?.status !== "SUCCEEDED" || !latestAIJob.completed_at) return;
    const jobId = latestAIJob.id;
    const remaining = Math.max(0, 5 * 60_000 - (Date.now() - Date.parse(latestAIJob.completed_at)));
    const timer = window.setTimeout(() => setExpiredAIJobId(jobId), remaining);
    return () => window.clearTimeout(timer);
  }, [latestAIJob?.completed_at, latestAIJob?.id, latestAIJob?.status]);
  const aiState = aiJobs.isError || aiProvider.isError || !aiProvider.data
    ? "UNKNOWN"
    : latestAIJob?.status === "RUNNING"
      ? "WORKING"
      : ["AUTH_REQUIRED", "RATE_LIMITED"].includes(latestAIJob?.status ?? "")
        ? "WARNING"
        : ["FAILED", "INVALID_RESPONSE", "TIMEOUT", "UNAVAILABLE"].includes(latestAIJob?.status ?? "")
          ? "ERROR"
          : latestAIJob?.status === "SUCCEEDED" && expiredAIJobId !== latestAIJob.id
            ? "SUCCESS"
            : "IDLE";
  const aiStateReason = aiJobs.isError || aiProvider.isError
    ? "AI 분석 API 상태를 확인할 수 없습니다."
    : aiProvider.data?.provider === "CODEX_CLI" && !aiProvider.data.codex_enabled
      ? "Codex CLI Provider는 비활성화되어 있습니다. 이는 서비스 장애가 아닙니다."
      : aiProvider.data?.provider === "MOCK"
        ? "Mock Provider · TEST 결과"
        : latestAIJob?.status === "PENDING"
          ? "분석 작업 대기 중"
          : latestAIJob?.status === "RUNNING"
            ? `${latestAIJob.provider} Provider가 실제 작업을 수행 중입니다.`
            : latestAIJob?.result
              ? `${latestAIJob.provider} · 최근 작업 ${latestAIJob.status}`
              : `${aiProvider.data?.provider ?? "Rule"} Provider · 최근 작업 없음`;

  return <>
    <div className="page-title office-title"><div><div className="eyebrow">HomePilot / 가상 공간</div><h1 data-testid="office-page-title">가상 사무실</h1><p>등록된 서비스 상태를 캐릭터와 작업 공간으로 보여줍니다. 작업 상태는 확인된 API 결과만 표시합니다.</p></div><div className="office-live"><span className="pulse" />{refreshSeconds}초마다 갱신</div></div>
    <div className="office-summary" aria-label="가상 사무실 요약"><span><strong>{services.length}</strong> 등록 서비스</span><span><strong>{services.filter((item) => item.state === "WORKING").length}</strong> 확인된 작업</span><span><strong>{services.filter((item) => item.service.health_state === "STALE").length}</strong> 오래된 관측</span><span className="office-docker"><ShieldCheck size={16} /> Docker Collector · {docker.data?.quality ?? (docker.isError ? "확인 불가" : "확인 중")}</span></div>
    <Card id="ai-analyst" className="office-ai-analyst" data-testid="office-ai-analyst"><div className={`office-state-orb ${aiState.toLowerCase()}`} aria-hidden="true" /><div className="office-ai-copy"><div className="eyebrow">별도 분석 영역 · 서비스 Health와 독립</div><h2>AI 분석 담당</h2><strong data-testid="office-ai-state">{aiState}</strong><p>{aiStateReason}</p><small>최근 작업: {latestAIJob ? `${latestAIJob.analysis_type} · ${latestAIJob.status} · ${when(latestAIJob.created_at)}` : "실제 분석 작업 없음"}</small></div><Link to="/analysis#ai-jobs" className="text-link">작업 및 결과 보기 <ArrowUpRight size={14} /></Link></Card>
    {unavailable && <ErrorState detail="서비스 또는 캐릭터 상태를 불러오지 못했습니다. 아래에 마지막으로 확인 가능한 서비스 목록을 표시합니다." />}
    <div className="office-layout">
      <Card className="office-scene-card"><div className="office-scene-heading"><CardHeading eyebrow="2D 서비스 공간" title="관측된 서비스" /><div className="office-controls"><button className="button subtle-button" aria-label="축소" onClick={() => { const next = Math.max(0.65, +(zoom - 0.15).toFixed(2)); setZoom(next); setStoredZoom(next); }}><Minus size={15} /></button><span aria-live="polite">{Math.round(zoom * 100)}%</span><button className="button subtle-button" aria-label="확대" data-testid="office-zoom-in" onClick={() => { const next = Math.min(1.6, +(zoom + 0.15).toFixed(2)); setZoom(next); setStoredZoom(next); }}><Plus size={15} /></button><button className="button subtle-button" aria-label="화면 맞춤" onClick={() => { setZoom(1); setStoredZoom(1); setPan({ x: 0, y: 0 }); }}><RotateCcw size={15} /></button>{layoutEditing ? <><button className="button primary-button" data-testid="office-layout-save" onClick={() => { savePositions(layoutDraft); setLayoutEditing(false); }}>배치 저장</button><button className="button subtle-button" onClick={() => { setLayoutDraft(positions); setLayoutEditing(false); }}>취소</button></> : <button className="button subtle-button" data-testid="office-layout-edit" onClick={() => { setLayoutDraft(positions); setLayoutEditing(true); }}>배치 편집</button>}</div></div>
        {layoutEditing && <p className="office-layout-hint" role="status">캐릭터를 끌거나 서비스 선택 후 캔버스에서 방향키로 이동하세요. Shift+방향키는 더 크게 이동합니다. 다른 캐릭터와 겹치거나 벽 바깥으로는 이동하지 않습니다. 저장하기 전까지 이 브라우저에 반영되지 않습니다.</p>}
        <label className="office-motion"><input className="office-motion-toggle" type="checkbox" checked={reducedMotion} onChange={(event) => setReducedMotionOverride(event.target.checked === prefersReducedMotion ? null : event.target.checked)} /> 애니메이션 줄이기</label>
        {servicesQuery.isPending ? <Loading label="등록된 서비스를 불러오는 중" /> : services.length ? canvasReady ? <Suspense fallback={<div className="office-canvas-loading" data-testid="office-canvas-loading"><Loading label="사무실 화면 준비 중" /></div>}><OfficeCanvas services={services} theme={officeTheme} zoom={zoom} pan={pan} reducedMotion={reducedMotion} selectedId={selected?.service.id} onSelect={setSelectedId} characterPreferences={characterPreferences} decorations={decorations} columns={columns} positions={layoutEditing ? layoutDraft : positions} layoutEditing={layoutEditing} onPositionChange={(id, position) => setLayoutDraft((current) => ({ ...current, [id]: position }))} onZoomChange={(next) => { setZoom(next); setStoredZoom(next); }} onPanChange={setPan} onReady={setCanvasReady} /></Suspense> : <div className="office-canvas-fallback" data-testid="office-canvas-fallback" role="status">이 브라우저에서 2D 화면을 시작하지 못했습니다. 서비스 목록은 계속 사용할 수 있습니다.</div> : servicesQuery.isError ? <Empty title="서비스 정보를 확인할 수 없습니다" detail="연결 상태를 확인한 뒤 다시 시도해 주세요." /> : <Empty title="등록된 서비스가 없습니다" detail="서비스를 등록하면 이 공간에 관측 상태가 표시됩니다." />}
        <p className="office-canvas-note">화면에는 서비스 레지스트리에 등록된 항목만 나타납니다. 모바일에서는 두 손가락으로 화면을 확대·축소할 수 있습니다. Docker 발견 후보는 동의 전까지 이곳에 등록되지 않습니다. IDLE 캐릭터의 회의실·라운지 이동은 장식 애니메이션이며 관측 상태를 바꾸지 않습니다.</p>
      </Card>
      <Card className="office-detail-card"><CardHeading eyebrow="서비스 정보" title={selectedCharacter?.name ?? selected?.service.name ?? "서비스 선택"} action={selected && <Link to={`/services/${encodeURIComponent(selected.service.id)}`} className="text-link">상세 <ArrowUpRight size={14} /></Link>} />
        {selected ? <><div className="office-character-state"><span className={`office-state-orb ${selected.state.toLowerCase()}`} aria-hidden="true" /><div><strong data-testid="office-character-state" data-character-state={selected.state}>{stateLabels[selected.state]}</strong><small>{serviceRole(selected.service)} · {selected.character?.reason ?? "캐릭터 상태 미확인"}</small></div><span className="office-selected-label">선택됨</span></div>
          <dl className="office-facts"><div><dt>서비스 상태</dt><dd data-health-state={selected.service.health_state}><Badge value={selected.service.health_state} label={selected.service.health_state === "STALE" ? "오래된 관측" : undefined} /></dd></div><div><dt>실행 상태</dt><dd>{selected.service.execution_state}</dd></div><div><dt>작업 상태</dt><dd>{selected.service.health_state === "STALE" ? "STALE · 마지막 값만 확인됨" : selected.service.task_state}</dd></div><div><dt>확인된 작업</dt><dd>{selected.service.health_state === "STALE" ? "현재 작업 확인 불가" : selected.service.task_name ?? "확인된 작업 없음"}</dd></div><div><dt>작업 완료</dt><dd>{when(selected.character?.task_completed_at)}</dd></div><div><dt>복구 결과</dt><dd data-recovery-status={selected.character?.recovery_status ?? "NONE"}>{selected.character?.recovery_status ? `${selected.character.recovery_action ?? "정책"} · ${recoveryLabels[selected.character.recovery_status] ?? selected.character.recovery_status}` : "없음"}</dd></div><div><dt>복구 근거</dt><dd>{selected.character?.recovery_reason ?? "없음"}</dd></div><div><dt>장애 관측</dt><dd>{selected.character?.recovery_consecutive_failures ?? 0}회</dd></div><div><dt>Cooldown 종료</dt><dd>{when(selected.character?.recovery_cooldown_until)}</dd></div><div><dt>Incident 시도</dt><dd>{selected.character?.recovery_incident_attempts ?? 0}</dd></div><div><dt>시간 / 일 실행</dt><dd>{selected.character?.recovery_hourly_attempts ?? 0} / {selected.character?.recovery_daily_attempts ?? 0}</dd></div><div><dt>관리자 개입</dt><dd>{selected.character?.recovery_admin_required ? "필요" : "아니요"}</dd></div><div><dt>마지막 관측</dt><dd>{when(selected.service.last_observed_at)}</dd></div><div><dt>최근 성공</dt><dd>{when(selected.service.last_success_at)}</dd></div><div><dt>최근 실패</dt><dd>{when(selected.service.last_failure_at)}</dd></div><div><dt>관측 출처</dt><dd>{selected.service.source} · {selected.service.quality}</dd></div><div><dt>응답 시간</dt><dd>{selected.service.response_ms == null ? "확인 불가" : `${selected.service.response_ms} ms`}</dd></div></dl>
          <div className="office-recent"><strong>최근 상태 이벤트</strong>{events.isPending ? <Loading label="이벤트 확인 중" /> : events.isError ? <span>이벤트를 불러오지 못했습니다.</span> : events.data.items.length ? events.data.items.map((event) => <div key={event.id}><span>{event.event_type}</span><time>{when(event.occurred_at)}</time></div>) : <span>표시할 이벤트가 없습니다.</span>}</div>
          <div className="office-recent"><strong>관련 장애 사건</strong>{incidents.isPending ? <Loading label="장애 사건 확인 중" /> : incidents.isError ? <span>장애 사건을 불러오지 못했습니다.</span> : incidents.data.items.length ? incidents.data.items.map((incident) => <div key={incident.id}><span>{incident.severity} · {incident.status} · {incident.cause}</span><time>{when(incident.first_seen_at)}</time></div>) : <span>현재 관련 장애 사건이 없습니다.</span>}</div>
        </> : <Empty title="서비스를 선택해 주세요" detail="등록된 서비스 상태와 최근 이벤트를 이곳에서 확인할 수 있습니다." />}
      </Card>
    </div>
    <Card className="office-service-list"><CardHeading eyebrow="접근성 대체 목록" title="서비스 상태 목록" /><ul>{services.map((item) => <li key={item.service.id}><button data-testid={`office-service-${item.service.id}`} className={selected?.service.id === item.service.id ? "selected" : ""} onClick={() => setSelectedId(item.service.id)}><span className="office-list-name"><strong>{getCharacter(item.service.id, item.service.name).name}</strong><small>{item.service.name} · {roleNames[getCharacter(item.service.id, item.service.name).role]}</small>{item.character?.recovery_status ? <small className="office-recovery-state" data-recovery-status={item.character.recovery_status} aria-label={`Recovery status ${item.character.recovery_status}`}>{recoveryLabels[item.character.recovery_status] ?? "Recovery status needs review"}</small> : null}</span><span className="office-list-state">{stateLabels[item.state]}</span><Badge value={item.service.health_state} /></button></li>)}</ul>{!services.length && !servicesQuery.isPending && <p className="office-canvas-note">등록된 서비스가 없습니다.</p>}</Card>
    <OfficePreferencesPanel services={services} />
  </>;
}
