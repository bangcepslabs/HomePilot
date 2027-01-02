# HomePilot 제품 범위 점검

## 2026-12-30 검증 및 UI 변경 추가

- 30개 고유 외형 atlas를 연결했다. 기존 6개 인물은 대기/작업/주의 포즈를, 추가 24종은 대기·작업·보행 sprite와 작업/보행 보조 frame을 사용한다. 작업 역할별 미세 동작을 적용하고 서비스 ID로 자동 배정할 때 현재 목록이 30개 이하이면 외형 충돌 없이 배치한다. 사용자는 외형을 선택해 브라우저 설정에 저장·복원할 수 있다. 추가 24종의 ERROR/WARNING 전용 포즈와 업무 의미를 반영한 공간 이동은 남아 있다.
- 5/10/30개 단기 측정과 로컬 스크린샷을 `AUTONOMOUS_PROGRESS.md`에 조건과 함께 기록했다. SwiftShader headless 결과이므로 실제 GPU 성능을 대표하지 않는다.
- Demo Compose의 새 network 정의는 외부 egress를 차단하게 했지만 현재 실행 중인 기존 container/network에는 적용하지 않았다. 다음 기동 전 격리된 새 project로 확인할 필요가 있다.
- Phase 8 Linux CI 성공은 격리 runner 증거다. Ubuntu 운영, daemon 수준 Docker 권한, 운영 Executor 및 AI OS sandbox는 계속 미완료다.
- 서비스 의존 관계는 현재 영속 graph/API/UI와 TEST 복구 차단 경로까지 구현했다. 운영 복구 안전성 승인으로 확대 해석하지 않는다.
- 가상 사무실 canvas는 stale 관측 항목을 `STALE` freshness로 직접 표시하고 접근성 이름에 stale 개수를 포함한다. character task state는 `UNKNOWN`을 유지해 과거 작업 상태를 현재 작업으로 표현하지 않는다. fixture API 기반 데스크톱·모바일 E2E만 확인했으며 운영 서비스 관측 검증은 하지 않았다.
- 1개 또는 마지막 행에 있는 서비스의 이름/상태 텍스트가 canvas 높이에 clip되지 않도록 `officeSceneHeight`가 행 수와 하단 여백을 계산한다. 1/5/10/30개에서 510/510/634/1138 scene pixel height를 검사하고 desktop/mobile fixture에서 Pixi `data-ready` 이후 화면을 캡처했다.
- 새 pixel-art day/night background를 추가해 character atlas와 배경 스타일을 맞췄다. 30-service desktop/mobile fixture에서 두 조명 상태의 rendered screens를 검사하고 PNG 증거를 보존했다. 회의실·라운지 장식 이동과 가구 AABB 경로 검사는 있지만, 모든 상태 전이·임의 배치의 전면 충돌 검사와 업무 역할에 따른 방 이동, 실물 GPU 검증은 남아 있다.

이 표는 현재 코드와 검증 증거를 기준으로 사용자가 보게 되는 기능의 완성도를 구분한다. “구현”은 코드가 존재한다는 뜻이며 운영 환경 검증 완료를 의미하지 않는다.

상태 의미는 다음과 같다.

- **완료**: 구현과 이번 범위에 필요한 확인을 마침
- **부분 구현**: 기본 흐름은 있으나 명시한 보완점이 남음
- **구현됨·운영 검증 대기**: 코드 또는 기존 테스트는 있으나 운영 환경에서 확인하지 않음
- **보류**: 안전성, 권한 경계 또는 환경 조건 때문에 기본 비활성/미검증

| # | 제품 영역 | 상태 | 근거 및 남은 경계 |
| ---: | --- | --- | --- |
| 1 | 서비스별 캐릭터 구분 | 부분 구현 | 30종 고유 실루엣을 제공하고 최대 30개 서비스의 기본 외형을 서로 다르게 자동 배정한다. 외형을 수동 선택하고 저장할 수 있다. 추가 24종도 idle·WORKING·walking sprite 및 작업/보행 보조 frame을 갖는다. 추가 24종의 WARNING/ERROR는 전용 sprite 대신 짧은 상태 모션으로 구분한다. 업무 의미에 따른 방 이동은 없다. |
| 2 | 공간 구역과 픽셀 아트 장면 | 완료 | 작업석, 회의·휴식 구역, 서버 랙을 포함한 렌더링 장면을 제공한다. |
| 3 | 캐릭터 이동 및 대기 | 부분 구현 | 기존 6종에는 대기/작업/주의 포즈가 있고 추가 24종도 고유 보행 frame을 사용한다. WORKING은 다섯 역할별 미세 동작과 느린 보조 pose 전환을 제공한다. WARNING은 약한 지속 자세 움직임, ERROR는 상태 진입 시 감쇠하는 짧은 흔들림을 사용한다. IDLE 캐릭터는 회의실과 그림으로 된 라운지로 장식 이동하며 desktop/mobile 브라우저에서 방문을 확인했다. ambient 이동과 상태 전이 복귀는 매 frame 다른 캐릭터의 현재 위치 및 경로 중간점을 검사해 막히면 대기한다. 두 캐릭터의 인접 회의석 도달과 정적 배치 collision E2E를 확인했다. pixel mask, 동시 경로 최적화, 업무 의미에 따른 방 이동은 남아 있다. |
| 4 | 캐릭터 선택과 서비스 상세 | 완료 | 선택을 기존 서비스 상세 정보에 연결한다. |
| 5 | 상태 말풍선과 최근 작업 맥락 | 부분 구현 | 캐릭터 위 말풍선은 ERROR/WARNING/SUCCESS와 복구 상태를 요약한다. 선택 서비스 패널은 최근 상태 이벤트와 사건을 보여주며 알려진 상태 이벤트를 한국어로 표시한다. 말풍선에 작업 이력을 요약하거나 임의 이벤트 설명을 생성하지 않는다. |
| 6 | 서비스 추가와 자동 배치 | 완료 | 관리자 서비스 등록 UI에서 실제 FastAPI/SQLite 서비스 생성 후 가상 사무실 자동 배치, 기존 order 유지 및 새로고침 복원을 격리 Linux 브라우저에서 검증했다. Linux run [53173970745](https://github.com/bangcepslabs/HomePilot/actions/runs/53173970745)의 office scenario가 1 passed, 1 skipped로 완료됐다. 등록 화면은 서비스 목록이며 가상 사무실 canvas 자체의 등록 폼은 없다. |
| 7 | 확대·축소와 이동 | 부분 구현 | 버튼 확대·축소, 포인터 이동 및 모바일 두 손가락 pinch zoom을 지원하고 확대율과 camera pan offset을 브라우저 설정에 저장한다. |
| 8 | 라이트·다크 외형 | 완료 | 앱 테마 또는 사무실 전용 day/night 모드를 제공한다. |
| 9 | 실시간 호스트 CPU·RAM·디스크 차트 | 구현됨·운영 검증 대기 | 기존 대시보드 API와 화면에 의존한다. 실제 Ubuntu host scope는 별도 검증이 필요하다. |
| 10 | 서비스 작업 상태 | 구현됨·운영 검증 대기 | 상태 모델을 사용한다. 관측 가능한 작업 상태가 없을 때 임의로 WORKING을 만들지 않는다. |
| 11 | Docker 상태 연동 | 보류 | Collector 기본 비활성화 정책을 유지한다. daemon 권한 경계가 운영 승인되지 않았다. |
| 12 | 장애 및 복구 흐름 | 구현됨·운영 검증 대기 | 이벤트·incident·복구 기능은 기존 단계에서 구현되었다. 운영 서비스 연결은 하지 않았다. |
| 13 | 작업 및 실행 이력 | 구현됨·운영 검증 대기 | 백엔드 이력 흐름을 사용한다. 이 문서 작업에서는 운영 실행을 하지 않았다. |
| 14 | 서비스별 Health Check 설정 | 구현됨·운영 검증 대기 | 서비스 설정과 검사 API가 있다. 운영 대상 URL 및 SSRF 경계는 배포 전 검증해야 한다. |
| 15 | AI 요약 및 분석 | 구현됨·운영 검증 대기 | provider 구조가 있다. 외부 AI 호출은 이번 검증에서 하지 않았다. |
| 16 | 이상징후와 권고 | 구현됨·운영 검증 대기 | 규칙 기반 분석 기능은 있다. 권고 결과를 자동 운영 조치로 실행하지 않는다. |
| 17 | 수동 복구 승인 | 구현됨·운영 검증 대기 | 승인/감사 모델이 있다. 실제 운영 executor는 기본 비활성이다. |
| 18 | 자동 복구 | 보류 | 정책과 안전 제한 코드는 존재하나 운영 실행은 별도 권한 검증 전까지 비활성으로 유지한다. |
| 19 | 알림과 이벤트 필터 | 구현됨·운영 검증 대기 | 내부 이벤트 화면과 채널 구조가 있다. 외부 발송은 이번 범위에서 하지 않았다. |
| 20 | 일·주간 운영 보고 | 구현됨·운영 검증 대기 | 예약 운영 보고서 생성, 최소 실행 상태 API 및 Preferences 상태 카드가 있다. 보고서 본문은 UI/API에 공개하지 않는다. 실제 Ubuntu timer·운영 데이터 기간과 품질 확인은 남아 있다. |
| 21 | 반응형 화면 | 완료 | 1920×1080, 1440×900, 768×1024, 390×844, 360×800에서 데모 화면 가로 넘침이 없음을 확인했다. |
| 22 | 전체 화면 보기 | 구현·Chromium desktop/mobile fallback 검증 | 기존 브라우저 Fullscreen API 경로와 API 미지원 focus-mode fallback을 desktop 및 모바일 Chromium에서 확인했다. iOS/Android 실제 기기와 제조사 브라우저별 전체 화면 동작은 미검증이다. |
| 23 | PWA와 오프라인 | 부분 구현 | manifest, 설치 안내, 정적 asset 캐시와 same-origin offline navigation 안내 화면이 있다. Production preview desktop/mobile E2E에서 오프라인 재진입과 API 미캐시를 확인했다. 실제 모바일 설치, 실기기 네트워크 전환 및 오프라인 동적 대시보드 asset 복구는 미검증이다. |
| 24 | 캐릭터 이름·역할 설정 | 완료 | 브라우저 localStorage에 보관한다. 계정 간 동기화는 제공하지 않는다. |
| 25 | 방 구성 편집 | 부분 구현 | 사무실 편집 모드에서 캐릭터 좌석을 드래그하거나 키보드로 이동하고 브라우저에 저장·복원한다. 고정 obstacle과 다른 캐릭터의 현재 렌더 위치를 충돌 검사에 사용한다. 방 크기·가구 배치, 모든 sprite/furniture polygon의 전면 충돌 편집은 없다. |
| 26 | 사용자별 위젯·화면 설정 | 부분 구현 | 일부 대시보드와 사무실 설정을 로컬에 보관한다. 서버 기반 사용자 프로필 동기화는 없다. |
| 27 | 분리형 제품 데모 | 부분 구현 | 독립 Compose와 loopback 포트로 실행된다. 기존 15개 시나리오는 브라우저 fixture다. 별도 Linux CI Integration Demo는 실제 FastAPI·격리 SQLite·수집기·loopback fixture를 사용해 3개 서비스의 SUCCESS/WORKING/UNKNOWN 동시 상태 및 화면 projection을 검증했다(SHA `3684f65`, Linux run [53130934720](https://github.com/bangcepslabs/HomePilot/actions/runs/53130934720)). 실제 운영 서비스 작업 상태와 장애/복구 자동화는 검증하지 않았다. |

## 운영 전 별도 확인

- Ubuntu 호스트에서 CPU, 메모리, 디스크 범위가 의도대로 수집되는지 검증한다.
- Docker Collector와 Executor 권한 경계를 daemon 수준에서 검증하고 운영 승인을 받기 전에는 활성화하지 않는다.
- TLS, 관리자 초기 설정, 백업/복원, 업데이트/롤백 절차를 운영 환경에서 확인한다.
- 실제 알림 대상과 AI provider는 별도 계정·비밀 관리·비용 검토 후 승인한다.
- 모바일 PWA 설치, 실제 GPU의 렌더링과 장시간 브라우저 자원 사용을 실기기에서 측정한다.
- Ubuntu 호스트, 운영 Docker 권한, 외부 알림, AI CLI 격리 및 실제 executor는 운영 적용 전 별도 검증한다.

## 전체 시스템 구현 점검

기존 27개 항목은 Phase 8 UI 제품 범위 점검이다. 아래는 백엔드·운영 영역을 보완해서 구분한다.

| 영역 | 코드/문서 근거 | 구현과 남은 제한 |
| --- | --- | --- |
| 호스트 collector | `backend/homepilot/collectors/host.py`, `deploy/host-agent/` | 인터페이스 및 agent 코드가 있다. Ubuntu host scope·권한·systemd 실환경은 미검증. |
| Docker 관측 | `backend/homepilot/services/docker_collector.py`, `docs/DOCKER_AUTHORIZATION.md` | 기본 비활성. Docker daemon 권한이 collector 침해 시 남을 수 있어 운영 준비 완료가 아니다. |
| Service registry/adapter | `backend/homepilot/api/service_routes.py`, `backend/homepilot/services/adapters.py`, `docs/SERVICE_INTEGRATION_CONTRACTS.md` | 확장 경로와 HTTP health 구현이 있다. BlogPilot, PublicHub, Immich 실제 계약·credentials 검증은 보류. |
| 상태·이력·집계 | backend API, `backend/homepilot/services/aggregation.py`, `docs/DATA_RETENTION.md` | SQLite 기반 구현/테스트가 있다. 장기 실데이터량, Ubuntu 정확성, 운영 retention은 재확인 필요. |
| 알림/incident | `backend/homepilot/services/alerting.py`, `docs/ALERTING_ARCHITECTURE.md` | 내부 outbox 및 mock 경로 검증. 실제 외부 채널은 기본 비활성. |
| 인증·감사 | `backend/homepilot/core/auth.py`, API routes 및 DB models | 관리자 인증/세션/감사 흐름이 있다. HTTPS proxy·운영 계정 정책은 Ubuntu에서 검증해야 한다. |
| recovery worker/executor | `backend/homepilot/services/recovery_worker.py`, `backend/homepilot/services/executor_boundary.py`, `backend/homepilot/services/executor_transport.py` | TEST loopback 통합, durable replay/allowlist/fingerprint, 서명 형식, 8개 연결 및 5초 socket read 제한, 프로세스 종료 시 해제되는 단일 실행 잠금 검사. 운영 Executor와 daemon 권한 경계는 활성화하지 않으며 callback hang 회수는 별도 제한이 필요하다. |
| AI analysis/provider | `backend/homepilot/services/analysis.py`, `backend/homepilot/services/ai_analysis.py`, `backend/homepilot/services/ai_runner_sandbox.py` | Linux runner에서 bubblewrap host file/network 차단 검증을 했다. 실제 외부 provider 연결·credentials 전달과 production container 실행은 미검증이라 운영 호출하지 않는다. |
| 배포/보호 | `deploy/compose.yaml`, `deploy/scripts/`, `docs/BACKUP_RESTORE.md` | 설치·backup·restore·rollback·진단 코드와 격리 lifecycle이 있다. 실제 NAS 설치·storage target 검증은 미완료. |
| 보안 공급망 | `.github/workflows/ci.yml`, `.github/workflows/docker-integration.yml` | SHA `c8bf0b97b3f4dba0d6b1041962907adbf32c089a`에서 기본 CI [52747183104](https://github.com/bangcepslabs/HomePilot/actions/runs/52747183104)와 Docker 통합·보안 [52747183182](https://github.com/bangcepslabs/HomePilot/actions/runs/52747183182) 전체 성공. Checkout Gitleaks, runtime/dev pip-audit, runtime/Collector Trivy, CycloneDX SBOM 통과. 전체 Git 이력 Gitleaks 및 Trivy DB revision은 별도 미검증. |

현재 캐릭터 상태 포즈 코드 SHA `6bad999097fa0d3dc082601174747ded80596b80`에서 기본 CI [52715973186](https://github.com/bangcepslabs/HomePilot/actions/runs/52715973186)와 Docker 통합·보안 [52715973194](https://github.com/bangcepslabs/HomePilot/actions/runs/52715973194)이 전체 성공했다. runtime 및 Collector Trivy, Gitleaks checkout, runtime/dev pip-audit, CycloneDX 이미지 SBOM과 격리 Docker 통합 job이 통과했다. Full Soak job은 skip됐다. 새 atlases는 `OfficeCanvas` dynamic import에서만 참조해 일반 dashboard 초기 JS entry에는 포함하지 않는다. 캡처는 `artifacts/verification/product/`의 fixture 화면이며 실제 API 데이터가 아니다.
# 2026-12-30 Goal 재점검 추가사항

- 이전 “Linux workflow 대기” 표현은 최신 Phase 8 증거로 갱신한다. run `52539910685`의 격리 Linux 배포 lifecycle 및 실제 FastAPI/SQLite 브라우저 시나리오는 성공했다. 운영 Ubuntu는 미검증이다.
- 현재 Compose 데모 설정은 egress 차단을 위해 `demo-bridge`를 internal network로 변경했다. 실행 중인 로컬 demo의 네트워크는 `Internal=false`로 확인됐지만 기존 컨테이너를 재생성하지 않았으므로 설정 적용 전 상태다.
- 실제 브라우저 baseline은 30개 MOCK 서비스에서 데스크톱/모바일 및 light/dark로 저장했다. 반복된 기하학적 캐릭터와 고정 좌석이 확인되어 시각 완성도, 고유 애니메이션, 이동·상호작용은 여전히 부분 완료다.
- Docker socket은 opt-in profile의 별도 Gateway만 보유하고 Collector/API에는 직접 연결하지 않는다. 고정 GET allowlist와 민감 응답 projection은 격리 CI에서 검증됐지만 Gateway 침해 시 daemon-wide 권한이 남아 운영 기본 비활성 상태다.
- TEST loopback Recovery Executor transport, 독립 allowlist 및 영속 replay 검사는 격리 통합 경로에 연결돼 있다. 운영 Executor는 미구현/비활성 상태로 남고 daemon 권한 경계도 검증되지 않았다.
- Service dependency relation 저장·조회·편집 및 recovery 정책 평가 연동은 구현됐다. Ubuntu 운영 환경의 실서비스 dependency graph는 미검증이다.
- AI Runner bubblewrap은 Linux runner에서 OS sandbox boundary 테스트를 통과했다. production container 경로와 실제 외부 provider 실행·credential 전달은 미검증이며 비활성 상태다.
- 27개 완료 매트릭스의 전체 상태는 `FINAL_COMPLETION_MATRIX.md`를 기준으로 하며, Phase 9 장기 운영 자동화와 90분 Full Soak은 남아 있다.
- 2027-01-02에는 IDLE 서비스의 recovery projection이 장식 이동 루프를 우선하지 않도록 수정했다. 복구 중 상태 표현을 개선했지만 실제 운영 복구/Executor 연결을 검증한 것은 아니다.
- 격리 실제 API/SQLite 브라우저 시나리오에도 IDLE+복구 성공 projection 상태에서 장식 방문이 실행되지 않는 검사를 추가했다. 이 시나리오의 Linux 실행 결과는 아직 확인되지 않았다.
- 첫 Linux 검증에서 기존 manual health fixture가 task state를 반환하지 않아 UNKNOWN으로 남는 것을 확인했다. 운영 코드의 상태를 꾸며내지 않고 TEST harness에서만 health adapter observation에 제어된 task state를 추가해 재검증한다.
 - 2026-12-30 기준 이전 복원 lifecycle 대기 기록은 Deployment Linux Checks `52745686234` 전체 성공으로 supersede 됐다. 최신 후속 commit `c8bf0b97b3f4dba0d6b1041962907adbf32c089a`의 기본 CI, Docker 통합·보안 및 Linux Deployment Checks도 각각 `52747183104`, `52747183182`, `52747183180`에서 전체 성공했다.

## 2026-12-30 자동화 관측 UI 보완

기존 Worker health history API 표본으로 환경 설정 화면에 최근 24시간 상태 이력을 표시한다. 30분당 마지막 표본을 사용하며 비어 있는 시간 구간은 미수집으로 남겨 정상 상태로 추정하지 않는다. Frontend unit 및 fixture 기반 desktop/mobile E2E로 표시를 확인했다. 이 표시는 운영 DB가 아닌 실제 운영 환경의 장기 내구성, 외부 Worker health 또는 systemd timer 활성화 증거가 아니다.

### 2027-01-02 전체 이력 Gitleaks 재평가

- SHA `b7d1338339e15e1e9c7c09a0730db88a43a34ec3`의 전체 이력 scan run [53221751768](https://github.com/bangcepslabs/HomePilot/actions/runs/53221751768)은 Gitleaks 8.30.1에서 과거 4건을 보고해 실패했다. redacted 결과의 안전한 문맥 검토에서는 2건이 공식 Python 이미지 GPG 검증 metadata, 2건이 과거 문서/테스트 fixture에 대한 generic-api-key 규칙 탐지였다. 실제 인증정보를 확인하지 못했지만, CI 실패를 성공으로 바꾸거나 탐지 예외를 추가하지 않았다.
- redacted 근거 파일: `artifacts/verification/security/full-history-gitleaks-run-53221751768/gitleaks-redacted.json`. 원문 탐지값은 문서 및 artifact에서 반복하지 않는다.
- checkout scan과 전체 Git 이력 scan은 서로 다른 범위다. 전체 이력 job의 실패는 미해결 보안 검증으로 유지한다.
