# 수동 smoke 및 full soak 가이드

Workflow: `.github/workflows/soak-test.yml`

`workflow_dispatch`는 저장소 기본 브랜치에 workflow 파일이 있어야 등록된다. 이 저장소에서는 Phase 8 feature 브랜치에만 있는 동안 API 수동 dispatch가 404로 거부될 수 있다. 기본 브랜치에 병합하지 않고 검증하기 위해, workflow 변경·soak script 변경·이 문서 변경이 있는 `feature/phase-8-deployment` push에 한해 `[run-full-soak]`로 시작하는 커밋 메시지를 사용하면 전체 soak job 하나만 실행한다. 해당 경로는 pusher가 `bangcepslabs`일 때만 작동한다. 일반 push는 soak job을 실행하지 않는다.

## smoke

짧은 격리 daemon 테스트다. Test target container를 생성하고 인증, sanitize projection, HomePilot API response, 장애/복구, 재생성 식별자를 확인한다. 일반 push에서는 실행하지 않는다.

## full

수동 workflow의 `full` 선택은 최소 90분 실행한다.

- 5개 test container: 15분
- 10개 test container: 15분
- 30개 test container: 60분

추가로 collector/API 장애 복구, service target 중지와 복원, SQLite 재시작 보존을 수행한다. JSON/Markdown artifact에는 API latency 평균/p95/p99, collector errors, candidate 중복, process CPU/RAM, Docker stats CPU/RAM, raw/aggregate/service/event row 수, DB/WAL 크기, SQLite page/freelist 및 checkpoint 전후 상태를 담는다. 실측값과 5초·60초 설정 기준의 예상값을 별도 필드로 둔다.

Workflow timeout은 120분이다. 현재 저장소는 Public이고 job은 GitHub 표준 `ubuntu-24.04` runner를 사용한다. GitHub 문서상 public repository의 standard hosted runner compute는 무료이며 included compute allowance를 차감하지 않는다. Artifact는 14일만 보존하고 작은 JSON/Markdown 결과만 업로드한다. 저장소의 현재 합산 Artifact/Packages 사용량은 이 환경에서 조회하지 않았다. [GitHub Actions billing](https://docs.github.com/en/billing/concepts/product-billing/github-actions), [workflow event restrictions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows).

현재 제품 Goal에서 격리 Linux Full Soak이 승인됐다. 이 범위 밖에서 workflow를 재사용할 때는 별도 승인을 확인한다. Artifact에는 암호/토큰, 내부 credentials, 원본 inspect 응답을 기록하지 않는다. 테스트는 매 실행 임의 이름으로 test container를 만들고 종료 시 해당 이름만 제거한다.

현재 앱은 live Docker metrics를 API projection으로 노출하지만 영속적인 container metric history/event pipeline은 별도 검증이 필요하다. Soak 데이터에서 API를 통한 live projection 관측, HomePilot host metrics DB 저장, Docker daemon container states를 구분해서 해석한다. Docker lifecycle event 중복의 지속 저장/복구는 미구현이면 결과에 미완료로 남긴다.

Full soak artifact의 `process` metric은 GitHub-hosted Ubuntu runner에서 측정한 Python HomePilot 프로세스 값이다. `container_resources`와 `container_stats`는 별도 test target containers의 Docker stats다. 서로 다른 관측 범위를 합쳐 호스트 전체 메트릭으로 표시하지 않는다. Docker lifecycle event 중복은 현 collector가 이벤트를 지속 저장하지 않아 이 workflow에서 검증 불가로 남는다.
