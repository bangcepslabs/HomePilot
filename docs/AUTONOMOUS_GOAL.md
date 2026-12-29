# HomePilot 완성형 제품 자율 개발 목표

## 목표

회사 개발 PC와 격리 Linux CI에서 가능한 HomePilot 제품 개발, 배포 준비, 운영 자동화와 검증을 완성한다. Ubuntu 운영 서버, 운영 데이터, 실제 관리자 인증정보와 운영 서비스는 별도 승인과 실제 환경 확인 없이는 사용하지 않는다.

## 저장소 기준

- 저장소: `bangcepslabs/HomePilot` (Public)
- 작업 브랜치: `feature/phase-8-deployment`
- 시작 HEAD: `031515d7c5979c3d06b93a8cdef84b5280fe75a4`
- 운영 포트: `8094`
- 설치 경로 후보: `/opt/HomePilot`

현재 Git 상태를 보존하고 관련 Phase 보고서와 AGENTS.md를 기준으로 한다. 사용자 승인 범위 안에서 단계별로 구현, 검증, 보고서를 갱신하고 중간 커밋을 만든다. 요청된 브랜치 push는 허용됐으나 main 병합은 허용되지 않았다.

## 완성도 목표

제품 감사표의 27개 항목을 실제 코드·API·UI·테스트와 비교한다. 미구현 항목은 의존성, 위험, 검증 가능한 개발 환경을 기록하고, 현재 승인 범위에서 안전하게 구현 가능한 부분만 완료한다.

- 서버 및 컨테이너 관제, 상태와 작업의 분리, 이벤트·집계·보관
- 관리자 인증, 세션 보호, 감사 로그와 안전한 설정
- 서비스 통합, 알림, 분석 및 AI provider 격리
- 복구 승인, 실행 가드, 결과 검증과 circuit breaker
- 반응형 대시보드, 가상 사무실과 접근성
- Linux 배포, 백업·복원·롤백·진단 및 장기 운영 준비
- 테스트·보안 검사·증거·잔여 운영 검증의 명확한 구분

## 안전 경계

실제 Ubuntu 운영 환경에 접속하거나 배포하지 않는다. BlogPilot, PublicHub, Immich와 다른 기존 서비스를 수정·재시작하지 않는다. 실제 Docker daemon control, 운영 Executor, 실제 외부 AI 및 알림 호출, 유료 API를 사용하지 않는다. Docker 전역 정리, 공유 BuildKit 캐시 삭제, 운영 인증정보 재사용을 하지 않는다. Mock과 fixture 결과를 실제 운영 데이터로 표현하지 않는다.

운영 Docker 접근은 daemon 수준 권한 경계를 입증하기 전까지 비활성화한다. Codex 등 AI CLI는 OS 수준 격리가 입증되지 않으면 실제 호출하지 않는다. 복구 executor는 TEST loopback fixture에서만 시험한다.

## 검증과 산출물

검증은 같은 commit을 기준으로 기록한다. 실행하지 않은 검사는 미검증으로 표시한다. 생성된 증거는 민감정보를 제거한 뒤 보존한다. 단계별 진행표, 제품 감사표, 완료 매트릭스, Phase 보고서를 함께 갱신한다. Linux runner가 필요한 항목은 별도 workflow로 실행하고 URL, commit SHA, 전체 job 상태를 기록한다.

다음 문서는 목표 진행 중 계속 갱신한다.

- `docs/AUTONOMOUS_PROGRESS.md`
- `docs/HOMEPILOT_PRODUCT_AUDIT.md`
- `docs/FINAL_COMPLETION_MATRIX.md`
- `docs/PHASE_8_REPORT.md`

목표 달성은 운영 배포를 뜻하지 않는다. 실제 서버 상태, TLS·네트워크·Docker 권한, 외부 서비스 credentials, 백업 저장소, 알림 계정, GPU와 장기 운영은 운영 환경에서 별도 검증한다.
