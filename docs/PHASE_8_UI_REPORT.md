# Phase 8 UI 제품 완성도 보고서

## 범위와 기준

기준 커밋은 `1344057c1596975777a9552bdee08c08a362561d`이며 작업 브랜치는 `feature/phase-8-deployment`입니다. 이 작업은 기존 관제·복구·분석 API를 다시 만들지 않고, 현재 UI의 대시보드 설정, 전체 화면 보기, 가상 사무실 장면의 가독성, 사용자 설정과 정적 PWA 진입점을 보완했습니다. Demo 전용 Compose/DB와 캐릭터·공간 편집 기능은 아직 구현하지 않았습니다.

## 구현 내용

- 설정 화면에서 대시보드 차트, 호스트 리소스, 이벤트, 시스템 카드의 표시, 순서, 조밀도, 기본값 복원을 브라우저에 저장합니다. 감춘 카드는 polling도 멈춥니다.
- 전체 화면 버튼은 Fullscreen API를 쓰고, 미지원 환경에서는 메뉴와 footer를 접는 집중 모드로 전환합니다.
- 가상 사무실 배경을 바닥 타일, 창문, 안내판, 서버 상태 보드, 작업 공간, 화분으로 정리했습니다. 캐릭터는 서비스 역할별 색/소품을 가지며, 상태 표시는 실제 character state API 결과에서 옵니다.
- 1~4개 서비스 배치를 중앙 정렬하고 30개까지의 세로 장면 크기를 캔버스 비율에 반영합니다. 관측 서비스가 늘어도 마지막 row가 부모 영역에 잘리지 않게 합니다.
- PWA manifest, 직접 만든 SVG 아이콘, secure-context에서만 등록하는 Service Worker와 설치 상태 안내를 추가했습니다. Service Worker는 정적 `/assets/`, `/icons/` GET 자원만 캐시하며 HTML, API, 세션, CSRF, 운영 데이터를 캐시하지 않습니다.
- 테마, 시간대, 차트 기간, 자동 갱신, 위젯 배치와 조밀도 설정은 기존 브라우저 localStorage 설정에 저장합니다. 서버 저장이나 사용자 간 동기화는 없습니다.

## 검증 결과

| 항목 | 결과 |
| --- | --- |
| 기준 커밋 및 변경 확인 | 로컬 기준 `1344057c1596975777a9552bdee08c08a362561d`; 구현 중 |
| 프런트엔드 typecheck/lint/test/build | 최종 UI 코드 기준 typecheck, ESLint, Vitest 9개, production build 통과. gzip: 초기 JS 113.97 kB, lazy MetricChart 115.40 kB, lazy OfficeCanvas 90.48 kB |
| 브라우저 화면 | 별도 격리 API에 연결해 로그인/대시보드/가상 사무실/설정 등을 확인한 기존 캡처가 `artifacts/verification/phase8/ui/`에 있음. 이 경로는 `.gitignore` 대상 |
| 반응형 | 1440px/390px에서 문서 바깥 가로 overflow 0건을 관찰. UI fixture의 desktop/mobile 위젯 설정과 전체 화면 fallback 테스트 2개 통과 |
| 실제 API와 Mock | 격리 SQLite 및 Mock collection API 응답임. 운영 서비스와 연결하지 않았고, Mock 표기를 유지 |
| PWA 캐시 경계 | 격리 Chromium에서 worker 준비, cache `homepilot-static-v1`에 SVG 아이콘 2개, API URL 0개 확인 |
| Pixi 성능 및 자원 해제 | 이전 단일 서비스 화면에서 약 30 FPS 관찰. 5/10/30 서비스, 실제 GPU/브라우저 CPU/RAM/heap, 페이지 이동 후 WebGL 해제 계측은 미완료 |
| Backend pytest | 170 passed |
| Python compileall | 통과 |
| Ruff | 전체 검사 실패: 기존 `alembic/versions/b271f0e9c82a_service_adapter_contract.py`에서 E501 2건. 해당 migration은 이번 UI 범위 밖이라 수정하지 않음 |
| Playwright 전체 | 전체 24-case 실행은 7 passed, 15 failed, 2 skipped. 다수 fixture가 Shell의 알림 API 응답을 제공하지 않아 401 후 로그인 화면으로 이동했고, 나머지 일부 테스트는 현재 UI의 오래된 selector/문구를 기대함. 공통 알림 fixture를 보완하고 신규 UI 전용 desktop/mobile 테스트 2개를 별도 통과시켰으나 전체 suite는 재실행하지 않음 |
| npm audit | 0 vulnerabilities |
| pip-audit | runtime 및 dev lock 각각 `No known vulnerabilities found` |
| Compose | 개발 기본, `docker-collector`, `test` profile 및 운영 Compose `config --quiet` 통과. 운영 설정 검사는 예시 파일과 동일 형식의 비실제 digest를 주입한 구성 파싱만 수행 |
| Gitleaks/Trivy/SBOM | 로컬 실행 파일 없음. 이번 변경 기준 검사는 미실행이며 성공으로 간주하지 않음 |
| Demo 분리 | 미구현. 별도 Compose project, DB, volume, port와 안전한 seed가 필요 |

## 남은 범위

- Demo 모드, 캐릭터 이름/외형/위치 저장, 사무실 배치 프리셋은 구현되지 않았습니다.
- PixiJS는 화면 이탈·탭 비활성·reduced-motion 동작을 기존 구현대로 유지하지만, WebGL context loss 복구, 저사양 설정, pinch zoom, 휠 줌, 캐릭터 충돌 없는 이동, 30개 장면 검증은 확인되지 않았습니다.
- 주요 상세 화면 전체를 여러 viewport와 라이트/다크로 재검토하고, 화면 전후 캡처의 인증정보 마스킹 여부를 확인해야 합니다.
- 설치 가능 안내는 브라우저의 설치 이벤트가 있을 때만 버튼이 생깁니다. 모바일 홈 화면 추가 안내와 실기기 설치는 검증하지 않았습니다.
- 이 변경은 Phase 8-D Linux runner 사전 검증 또는 Ubuntu 운영 배포를 의미하지 않습니다.

## 브라우저 테스트 메모

기존 `frontend/e2e/dashboard.spec.ts` 전체 실행은 통과하지 않았습니다. 최초 실행에서 공통 `signedIn` fixture에 알림 요약 API stub이 없어 Shell이 401을 받아 로그인으로 이동하는 원인을 확인해 fixture를 보완했습니다. 보완 뒤에도 전체 suite를 재실행하지 않았고, 기존 selector/화면 문구 테스트의 현재 호환성은 미해결입니다. 새 위젯 설정/모바일 메뉴/전체 화면 테스트는 격리 fixture로 desktop과 mobile 각각 통과했습니다. 기존 E2E 파일이 쓰는 Phase 3/4 캡처 경로는 이번 UI 증거 저장 위치와 별개입니다.

## 화면 증거

현재 캡처는 테스트 사용자 chip을 숨긴 뒤 만든 파일이며, 경로는 로컬 검증 전용으로 `.gitignore` 처리되어 있습니다.

| 화면 | 데스크톱 | 모바일 |
| --- | --- | --- |
| 대시보드 | `artifacts/verification/phase8/ui/after/dashboard-desktop.png` | `artifacts/verification/phase8/ui/after/dashboard-mobile.png` |
| 가상 사무실 | `artifacts/verification/phase8/ui/after/office-desktop.png` | `artifacts/verification/phase8/ui/after/office-mobile.png` |
| 환경 설정 | `artifacts/verification/phase8/ui/after/preferences-desktop.png` | `artifacts/verification/phase8/ui/after/preferences-mobile.png` |
| 서비스 목록 | `artifacts/verification/phase8/ui/after/services-desktop.png` | 해당 캡처 없음 |
| 호스트 | `artifacts/verification/phase8/ui/after/host-desktop.png` | 해당 캡처 없음 |
| Docker 발견 | `artifacts/verification/phase8/ui/after/docker-desktop.png` | 해당 캡처 없음 |

알림, 분석, 복구 및 서비스 상세 캡처도 `after/` 폴더에 있으나 이번 변경의 실 API 동작 증거로 보지 않습니다. Demo 시나리오와 가상 사무실 30개 상태 캡처는 없습니다.

## 완료 평가

UI 보완의 일부는 구현됐지만 첨부 요청의 모든 완료 조건을 충족하지 않았습니다. Demo 환경, 사용자별 캐릭터/공간 편집, 서비스 규모별 렌더링 측정, 전체 Playwright suite와 Gitleaks/Trivy 검증 전까지 최종 제품 완성도 작업은 부분 완료입니다. 현재 Git 변경은 로컬 작업 중이며 push는 수행하지 않습니다.
