# HomePilot 제품 기능 감사

## 조사 범위

- 기준 브랜치: `feature/phase-8-deployment`
- 기준 SHA: `1344057c1596975777a9552bdee08c08a362561d`
- 조사 대상: 라우트, React 컴포넌트, API client, 상태 모델, 환경 설정, 기존 검증 문서
- 브라우저 확인: 격리된 FastAPI + 임시 SQLite + 실제 React 개발 서버
- 관측 모드: `MOCK` (Windows 개발 PC 또는 Ubuntu 호스트의 실측으로 해석하지 않음)
- 기준 화면: `artifacts/verification/phase8/ui/before/`

상태 뜻: **COMPLETE**는 요구된 기능과 화면 근거가 모두 있음, **PARTIAL**은 기능 일부가 구현됐으나 제품 사용 흐름이나 시각적 마감이 부족함, **MISSING**은 기능이 없음, **BLOCKED**는 현재 보안 경계나 환경 제한 때문에 실제 구현·운영 검증을 허용하지 않음.

## 기능별 확인 결과

| # | 기능 영역 | 기존 상태 | 근거 및 남은 점 |
|---:|---|---|---|
| 1 | 통합 대시보드 | PARTIAL | 실제 API 요약, 호스트 메트릭, 이벤트, 수집기 상태가 연결됨. 위젯 표시·순서·크기 설정은 없음. |
| 2 | 호스트 실시간 메트릭 | PARTIAL | CPU, 메모리, Swap, 디스크, 네트워크, 코어, 온도 및 저장 이력 API가 있음. 관측 범위와 null 처리도 있음. 차트 선택/반응형과 사용성 마감이 남음. |
| 3 | 서비스 레지스트리 및 상세 | PARTIAL | 등록·수정·활성 상태·Health·이력이 연결됨. 빈 상태에서 다음 작업을 안내하는 흐름과 상세 정보 계층을 다듬을 여지가 있음. |
| 4 | Docker 관제 | BLOCKED | 화면은 `NOT_CONFIGURED`, `UNKNOWN`, `STALE`, `UNAVAILABLE`을 구분함. 운영 Collector 및 daemon 권한 경계가 미승인이라 실데이터 연동은 차단 상태. |
| 5 | 장애·이벤트 타임라인 | PARTIAL | 이벤트와 Incident API, 시간·서비스 필터, 페이지 이동이 있음. 전체 운영 시간선과 필터 조합의 시각적 밀도 개선 필요. |
| 6 | 작업 및 실행 이력 | PARTIAL | AI job, recovery action 및 incident 이력을 기존 화면에서 조회함. 모든 작업 종류를 한데 모으는 통합 이력은 제한적. |
| 7 | 서비스 간 의존 관계 | MISSING | 등록 API/화면에 의존 관계 모델이나 토폴로지 뷰가 없음. |
| 8 | 통계 분석 및 AI 상태 | PARTIAL | 규칙 기반 분석, 작업 queue, Provider 구분과 근거가 있음. 외부 Codex 연동은 운영 검증 전 비활성화. |
| 9 | 장애 원인 후보 및 권장 점검 | PARTIAL | 기존 분석 결과와 근거·불확실성·권장 점검을 볼 수 있음. 근거와 운영 조치를 더 분명히 연결할 필요가 있음. |
| 10 | 수동 복구 요청 | PARTIAL | 승인, 재인증, Worker, 검증 흐름이 백엔드에 있음. 실제 운영 Executor는 비활성 상태이며 UI에서 제한 이유를 더 잘 드러낼 필요가 있음. |
| 11 | 자동 복구 정책 | PARTIAL | 대상·작업·횟수·cooldown·breaker가 있음. 안전한 기본값 유지, 실행 불가 이유, 확인 가능한 서비스 범위 안내가 중요. |
| 12 | 알림 센터와 외부 채널 | PARTIAL | 내부 알림·읽음·Incident 연결 및 Telegram/ntfy 설정 상태가 있음. 외부 전송은 기본 비활성화, 실제 계정 검증 미완료. |
| 13 | 운영 보고서 | PARTIAL | 통계 보고서 생성/이력 기능이 있음. 기간·생성 시각·데이터 품질 표시를 보완할 수 있음. |
| 14 | 가상 사무실 장면 | PARTIAL | PixiJS 8 장면, 서비스 선택, 확대/축소, 드래그가 동작함. 가구와 구역의 시각적 깊이, 좁은 화면 사용성이 부족함. |
| 15 | 고유 캐릭터 역할·외형 | PARTIAL | 서비스 ID 기반 역할명과 상태별 색 sprite가 있음. 역할별 silhouette·복장·소품은 아직 공통 형태. |
| 16 | 작업 상태 애니메이션 | PARTIAL | API character state를 사용하고 `WORKING`만 실제 작업 근거에 연결됨. IDLE/WORKING 동작 구분과 시각 피드백을 개선할 수 있음. |
| 17 | 이동과 자동 배치 | PARTIAL | 고정 grid 배치와 pointer drag가 있음. 지속 설정, 서비스 추가 후 위치 유지, 충돌 검증은 없음. |
| 18 | 캐릭터 상세 패널 | PARTIAL | Health, 작업·복구 상태, 관측 시각, 최근 event/incident 및 링크가 있음. 정보 우선순위와 좁은 화면 동선 개선 필요. |
| 19 | 상태 말풍선·최근 활동 | MISSING | API 근거가 있는 서비스 목록과 상세 정보는 있으나 scene 위 말풍선 UI는 없음. |
| 20 | Docker 후보 수동 등록 흐름 | PARTIAL | 발견 후보 API는 있으나 Collector 비활성 상태. 발견 후보를 사용자가 선택해 등록하는 별도 승인 흐름은 제한적. |
| 21 | 사무실 pan/zoom | PARTIAL | 마우스 드래그와 확대·축소·초기화 버튼 있음. pinch 및 좁은 화면의 fit-to-view 부재. |
| 22 | 테마 및 표시 시간대 | PARTIAL | 라이트/다크, 브라우저 로컬 저장, timezone 옵션 있음. 시스템/시간 기반 자동 테마는 없음. |
| 23 | 캐릭터 렌더링 자원 관리 | PARTIAL | lazy chunk, ticker, visibility, IntersectionObserver, reduced motion, WebGL 실패 fallback 및 destroy 처리 존재. 사용자가 확인 가능한 FPS·저사양 설정 근거는 부족. |
| 24 | 모바일 반응형 | PARTIAL | 390px에서 page 가로 넘침은 없고 모바일 메뉴가 있음. 사무실 캔버스는 내부 가로 이동이 필요하며 일부 상세 화면을 별도로 확인해야 함. |
| 25 | 전체 화면 관제 | PARTIAL | Fullscreen API와 미지원 브라우저 집중 모드를 추가함. 시계·전체 서비스 요약·주요 장애 전용 화면은 아직 없음. |
| 26 | PWA 설치 및 안전 캐시 | PARTIAL | manifest, 자체 SVG 아이콘, secure-context Service Worker와 정적 asset allowlist가 있음. 실기기 설치와 오프라인 검증은 없음. |
| 27 | 사용자 설정·대시보드 위젯·Demo 격리 | PARTIAL | 테마, 시간대, polling, 차트 기간과 4개 위젯 표시·순서·밀도를 로컬 저장함. 캐릭터/공간 설정 및 독립 Demo app/DB/Compose는 없음. |

## 실제 브라우저 기준 확인

- 관리자 로그인은 격리 테스트 관리자와 실제 FastAPI session cookie로 성공함.
- 메인, 호스트, 서비스, Docker, 알림, 복구, 분석, 가상 사무실, 설정 화면의 route 및 React 렌더링을 확인함.
- 1440×900 및 390×844에서 전체 문서 가로 overflow는 관측하지 않음.
- 브라우저 `pageerror`는 0건.
- 초기 기준 캡처는 API의 첫 응답 전 로딩 상태가 포함될 수 있어, 완료 화면 개선 후 캡처와 혼동하지 않음.

## Phase 8 UI 작업 반영

- 대시보드 설정은 설정 화면에서 4개 위젯을 숨김/표시·순서 변경하고 기본값 복원을 제공합니다. 감춘 카드의 상세 polling은 멈춥니다.
- 가상 사무실은 타일형 바닥, 창, 상태판, desk/monitor/화분과 서비스 역할 색을 추가했습니다. 캔버스 비율은 서비스 수와 함께 조정됩니다.
- PWA 캐시 경계와 현재 UI 부분 완료 항목은 `docs/PWA.md`, `docs/DEMO_MODE.md`, `docs/PHASE_8_UI_REPORT.md`에 기록했습니다.

## 남은 개선 우선순위

1. 실제 데이터를 보지 못한 초기 로딩에서 무한 skeleton처럼 보이지 않게 제한 시간 후 품질 포함 상태로 전환.
2. 전체 화면에서 현재 시각·전체 상태·주요 장애를 정리한 별도 관제 모드를 검토.
3. 가상 사무실 서비스 5/10/30 규모와 모바일 360px, GPU/heap/리소스 해제 검증.
4. 캐릭터 이름·외형·작업 위치 설정과 안전한 저장 구조.
5. 운영에서 완전히 분리된 Demo Compose, DB, volume 및 명시적 MOCK 시나리오.
6. 주요 상세 화면 전체의 viewport별 브라우저 검증과 개인정보가 없는 전후 캡처.

운영 Docker daemon, Ubuntu host, 외부 AI/알림, 실제 복구 Executor는 이번 UI 작업에서 호출하지 않는다. 화면의 disabled/unconfigured/unknown 표시는 실제 제약을 그대로 따른다.
