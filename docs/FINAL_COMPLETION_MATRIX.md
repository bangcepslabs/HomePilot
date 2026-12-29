# HomePilot 제품 완료 매트릭스

상태는 현재까지 확인한 증거 기준이다. 코드 존재만으로 운영 완료라고 판단하지 않는다.

| # | 영역 | 현재 평가 | 다음 확인 |
| ---: | --- | --- | --- |
| 1 | 가상 사무실과 기본 캐릭터 상태 | 부분 완료 | 장기 브라우저 자원 측정 및 실제 GPU 확인 |
| 2 | 사무실 구역·배치·장면 | 부분 완료 | 사용자 화면에서 최종 구성 검토 |
| 3 | 캐릭터 서비스 상태 연동 | 구현, 실제 운영 미검증 | 운영 adapter 상태 품질 확인 |
| 4 | 작업 상태와 서비스 상태 분리 | 구현 | 신규 실제 adapter 계약에서 회귀 검증 |
| 5 | UNKNOWN/STALE와 빈 상태 | 구현 일부 검증 | enabled 서비스 실제 API 기반 화면 증거 |
| 6 | 호스트 메트릭 및 이력 | 구현, Ubuntu 미검증 | Ubuntu host agent 측정 비교 |
| 7 | Docker 관제 | 기본 비활성 | daemon 권한 제한과 운영 승인 필요 |
| 8 | 서비스 발견 | 격리 검증 범위 | 운영 목록 정확도·민감정보 검증 |
| 9 | 서비스 adapter | 구조 및 일부 격리 검증 | BlogPilot/PublicHub/Immich 실제 계약·credentials 검증 |
| 10 | 이벤트·incident | 구현 | 실제 운영 관측 품질 검증 |
| 11 | 규칙 기반 알림 | 구현, 격리 검증 | 외부 채널 계정 검증은 운영 보류 |
| 12 | Telegram/ntfy 채널 | 비활성 및 Mock 범위 | 실제 계정 연동 별도 승인 |
| 13 | 자동 복구 Worker | TEST 범위 구현 | 운영 Executor와 권한 경계 미완료 |
| 14 | 재인증·승인·감사 | 구현·격리 검증 | 운영 절차와 계정 정책 확인 |
| 15 | Circuit breaker | 구현·격리 검증 | 실제 운영 incident 패턴 미검증 |
| 16 | AI provider 추상화 | 구현 | 외부 provider 및 비용 설정 미검증 |
| 17 | Codex CLI provider | 실제 호출 금지 | OS sandbox·계정 정책·과금 조건 검증 후 판단 |
| 18 | 통계 이상징후 | Phase 7 구현 보고 대상 | 장기 실제 운영 데이터로 품질 검증 |
| 19 | 반응형 대시보드 | 구현, UI 검증 일부 | 화면별 실 API 상태 증거 보완 |
| 20 | 가상 사무실 Pixi 렌더링 | 구현 | 물리 GPU와 브라우저 자원 측정 |
| 21 | PWA·모바일 | 구현 일부 | 기기별 설치·오프라인 정책 검증 |
| 22 | 인증·세션·CSRF | 구현·테스트 | HTTPS reverse proxy 운영 검증 |
| 23 | 데이터베이스·migration | SQLite 경로 검증 | 장기 운영·backup target 실증 |
| 24 | 백업·복원·롤백 | 스크립트/테스트 준비 | Ubuntu 격리 환경과 실제 보존 정책 검증 |
| 25 | Linux 배포 자동화 | 구성 및 격리 테스트 준비 | 통합 Linux workflow 최신 실행 필요 |
| 26 | 장기 soak 및 운영 진단 | 기존 phase별 evidence 일부 | 동일 최신 구성의 Linux soak 및 운영 관측 |
| 27 | 보안·SBOM·공급망 | 단계별 evidence 존재 | 최신 HEAD 기준 전체 CI/Gitleaks/Trivy/SBOM 확인 |

## 현재 작업 게이트

- 실제 FastAPI/SQLite recovery 통합 데모 workflow는 구성 중이며, 성공으로 판정하려면 Linux runner의 전체 job 결과가 필요하다.
- 과거 Gitleaks 전체 이력 탐지는 공개 이미지 GPG 메타데이터 및 과거 fixture/문서 문자열을 포함한다. 현재 checkout 결과와 이력 결과를 분리한다.
- 운영 Docker control, 운영 Executor, Ubuntu 배포, 외부 연동은 개발 완료 매트릭스와 별도로 운영 승인 및 실환경 검증을 요구한다.
