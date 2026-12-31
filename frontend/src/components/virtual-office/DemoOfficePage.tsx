import { lazy, Suspense, useMemo, useState } from "react";
import type { CharacterState, Service } from "../../lib/api";
import { useTheme } from "../../lib/theme";
import { Card, Loading } from "../ui";
import { combineOfficeServices, type OfficeState } from "./model";
import OfficePreferencesPanel from "./OfficePreferencesPanel";
import { useOfficePreferences } from "./officePreferences";
import { usePrefersReducedMotion } from "./usePrefersReducedMotion";

const OfficeCanvas = lazy(() => import("./OfficeCanvas"));
const scenarios = [
  { id: "small", name: "01 · 기본 사무실 · 5개 서비스", count: 5, states: ["IDLE"] },
  { id: "ten", name: "02 · 서비스 10개 배치", count: 10, states: ["IDLE", "WORKING"] },
  { id: "thirty", name: "03 · 전체 배치 · 30개 서비스", count: 30, states: ["IDLE", "WORKING", "UNKNOWN"] },
  { id: "healthy", name: "04 · 모든 서비스 정상", count: 8, states: ["IDLE"] },
  { id: "working", name: "05 · 작업 진행 중", count: 8, states: ["WORKING"] },
  { id: "success", name: "06 · 최근 작업 완료", count: 8, states: ["SUCCESS"] },
  { id: "warning", name: "07 · 주의 상태", count: 8, states: ["WARNING"] },
  { id: "incident", name: "08 · 장애 표시", count: 8, states: ["ERROR", "IDLE"] },
  { id: "offline", name: "09 · 서비스 오프라인", count: 8, states: ["OFFLINE", "IDLE"] },
  { id: "unknown", name: "10 · 아직 확인되지 않음", count: 8, states: ["UNKNOWN"] },
  { id: "stale", name: "11 · 오래된 관측 데이터", count: 8, states: ["STALE"] },
  { id: "mixed", name: "12 · 상태 혼합", count: 12, states: ["IDLE", "WORKING", "SUCCESS", "WARNING", "ERROR", "OFFLINE", "UNKNOWN"] },
  { id: "command", name: "13 · 관리 및 명령 공간 배치", count: 10, states: ["IDLE", "WORKING"] },
  { id: "ai", name: "14 · AI 분석 업무 배치", count: 10, states: ["WORKING", "SUCCESS", "UNKNOWN"] },
  { id: "recovery", name: "15 · 복구 확인 흐름 예시", count: 8, states: ["ERROR", "WARNING", "SUCCESS"] },
] as const;
type DemoHealth = "HEALTHY" | "UNHEALTHY" | "OFFLINE" | "STALE" | "UNKNOWN";

function makeDemoServices(count: number, stateNames: readonly string[]) {
  const services: Service[] = Array.from({ length: count }, (_, index) => {
    const id = ["homepilot", "blogpilot", "publichub", "immich", "demo-api", "demo-worker", "demo-db", "demo-cache"][index % 8]! + (index < 8 ? "" : `-${String(index + 1).padStart(2, "0")}`);
    const proposed = stateNames[index % stateNames.length] ?? "UNKNOWN";
    const health = proposed === "ERROR" ? "UNHEALTHY" : proposed === "OFFLINE" ? "OFFLINE" : proposed === "STALE" ? "STALE" : proposed === "UNKNOWN" ? "UNKNOWN" : "HEALTHY";
    return { id, name: id.replaceAll("-", " ").replace(/\b\w/g, (letter) => letter.toUpperCase()), service_type: "APPLICATION", description: "DEMO 예시 데이터 · 실제 관측값이 아님", target_url: null, host_id: "demo-host", adapter_type: "MOCK", enabled: true, execution_state: proposed === "OFFLINE" ? "STOPPED" : "RUNNING", health_state: health as DemoHealth, task_state: proposed === "WORKING" ? "RUNNING" : proposed === "SUCCESS" ? "SUCCESS" : proposed === "ERROR" ? "FAILED" : proposed === "UNKNOWN" || proposed === "STALE" ? "UNKNOWN" : "IDLE", task_name: proposed === "WORKING" ? "예시 백그라운드 작업" : null, source: "MOCK", quality: proposed === "STALE" ? "STALE" : "DEMO", last_observed_at: new Date().toISOString(), response_ms: null, error_type: proposed === "ERROR" ? "DEMO_FIXTURE_FAILURE" : null, last_success_at: null, last_failure_at: null, check_interval_seconds: 30, timeout_seconds: 3, failure_threshold: 3, recovery_threshold: 2 };
  });
  const chars: CharacterState[] = services.map((service, index) => ({ service_id: service.id, state: (stateNames[index % stateNames.length] === "STALE" ? "UNKNOWN" : stateNames[index % stateNames.length] ?? "UNKNOWN") as OfficeState, reason: "시연용 합성 데이터이며 HomePilot에서 수집한 결과가 아닙니다", observed_at: new Date().toISOString(), task_completed_at: null }));
  return combineOfficeServices(services, chars);
}

export default function DemoOfficePage() {
  const theme = useTheme((state) => state.theme); const columns = useOfficePreferences((state) => state.columns); const zoom = useOfficePreferences((state) => state.zoom); const setZoom = useOfficePreferences((state) => state.setZoom); const pan = useOfficePreferences((state) => state.pan); const setPan = useOfficePreferences((state) => state.setPan); const preferences = useOfficePreferences((state) => state.characters); const decorations = useOfficePreferences((state) => state.decorations); const look = useOfficePreferences((state) => state.look);
  const [scenarioId, setScenarioId] = useState<(typeof scenarios)[number]["id"]>("mixed"); const [selectedId, setSelectedId] = useState<string | null>(null); const [canvasReady, setCanvasReady] = useState(true); const prefersReducedMotion = usePrefersReducedMotion(); const [reducedMotionOverride, setReducedMotionOverride] = useState<boolean | null>(null); const reducedMotion = reducedMotionOverride ?? prefersReducedMotion;
  const scenario = scenarios.find((item) => item.id === scenarioId) ?? scenarios[11]!;
  const services = useMemo(() => makeDemoServices(scenario.count, scenario.states), [scenario]);
  const selected = services.find((item) => item.service.id === selectedId) ?? services[0];
  const officeTheme = look === "FOLLOW_APP" ? theme : look === "DAY" ? "light" : "dark";
  return <main className="page demo-office-page"><div className="demo-banner"><span>DEMO · 합성 데이터</span><strong>실제 API나 운영 서비스에 연결되지 않습니다</strong><p>상태와 캐릭터는 브라우저 메모리에서 생성한 시연 fixture입니다. 로그인, 저장, 알림, Docker, AI 및 복구 작업은 실행하지 않습니다.</p></div><div className="page-title"><div><div className="eyebrow">HomePilot / Virtual Office Demo</div><h1>가상 사무실 미리보기</h1><p>15개 시나리오로 장면과 캐릭터 상태 표현을 살펴봅니다.</p></div><label className="demo-scenario">시나리오<select value={scenarioId} onChange={(event) => { setScenarioId(event.target.value as typeof scenarioId); setSelectedId(null); setCanvasReady(true); }}>{scenarios.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label></div><Card className="office-scene-card"><div className="office-scene-heading"><strong>{scenario.name}</strong><div className="office-controls"><button className="button subtle-button" aria-label="축소" onClick={() => setZoom(zoom - 0.15)}>−</button><span>{Math.round(zoom * 100)}%</span><button className="button subtle-button" aria-label="확대" onClick={() => setZoom(zoom + 0.15)}>+</button></div></div><label className="office-motion"><input type="checkbox" checked={reducedMotion} onChange={(event) => setReducedMotionOverride(event.target.checked === prefersReducedMotion ? null : event.target.checked)} /> 애니메이션 줄이기</label>{canvasReady ? <Suspense fallback={<Loading label="시연 장면 준비 중" />}><OfficeCanvas services={services} theme={officeTheme} zoom={zoom} pan={pan} reducedMotion={reducedMotion} selectedId={selected?.service.id} onSelect={setSelectedId} characterPreferences={preferences} decorations={decorations} columns={columns} onZoomChange={setZoom} onPanChange={setPan} onReady={setCanvasReady} /></Suspense> : <section className="office-canvas-fallback demo-canvas-fallback" data-testid="office-canvas-fallback" aria-label="2D 사무실 대체 서비스 목록"><p role="status">이 브라우저에서는 2D 사무실 그래픽을 사용할 수 없습니다. 합성 시연 데이터 목록을 표시합니다.</p><ul>{services.map((item) => <li key={item.service.id}><button type="button" aria-pressed={selected?.service.id === item.service.id} onClick={() => setSelectedId(item.service.id)}><strong>{item.service.name}</strong><span>{item.state} · {item.service.health_state}</span></button></li>)}</ul></section>}<p className="demo-state-note">IDLE 캐릭터의 회의실·라운지 이동은 장식 애니메이션입니다. 서비스 상태와 작업 결과는 바뀌지 않습니다.</p><p className="demo-state-note">DEMO fixture · 선택 서비스: {selected?.service.name ?? "없음"} · 데이터 출처: MOCK</p></Card><OfficePreferencesPanel services={services} /><footer className="demo-footer">DEMO / MOCK · API 요청 없음 · 모든 상태는 예시용이며 실제 운영 상태로 사용하지 마세요.</footer></main>;
}
