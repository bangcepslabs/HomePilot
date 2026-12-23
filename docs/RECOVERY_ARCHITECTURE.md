# 복구 시스템 아키텍처

## 범위

Phase 6은 서비스 상태에 근거한 복구 요청, 정책 판정, 관리자 승인, 감사 기록과 격리된 Mock 실행 흐름을 제공합니다. 운영 환경의 서비스 제어는 지원하지 않습니다. API 컨테이너에는 Docker Socket이 없으며 기존 읽기 전용 Collector 권한은 바뀌지 않습니다.

## 데이터 흐름

1. 관측기와 Health Check가 `ServiceObservation`을 기록합니다.
2. 관리자가 Dry Run을 요청하면 최신 관측, freshness, incident, 정책, cooldown, 시도 제한, 유지보수 구간 및 중복 요청을 검사합니다.
3. `MANUAL_APPROVAL` 요청은 서비스·동작·대상 snapshot·정책 버전으로 고정되고 관리자 재인증을 요구합니다.
4. 별도 승인 레코드는 단일 사용이며 짧은 만료시간과 fingerprint를 갖습니다.
5. 이번 Phase의 실행기는 테스트 환경에서만 no-op Mock을 실행합니다. 서비스 상태는 변경하지 않고 `SIMULATED` 결과와 감사 로그만 남깁니다.
6. 프로세스 재시작 시 `RUNNING`/`VERIFYING` 작업은 `UNKNOWN_OUTCOME`으로 바뀌며 자동 재실행되지 않습니다.

## 상태와 캐릭터

서비스 Health와 실제 작업 상태는 기존 의미를 유지합니다. 복구 요청은 `/api/v1/characters/states`의 별도 `recovery_action` 및 `recovery_status`로 표시되며 `WORKING` 애니메이션 상태로 취급하지 않습니다. UNKNOWN/STALE 관측은 복구 근거로 허용하지 않습니다.

## 의도된 제한

- 설정 기본값은 DRY_RUN, executor DISABLED, automatic false입니다.
- START/STOP/RESTART는 테스트 전용 Mock 외 실행 불가입니다.
- 실제 executor, queue worker, 자동 복구, Docker daemon 제어는 포함하지 않습니다.
- 운영 Docker 권한 경계는 Phase 8에서 별도 승인 및 검증이 필요합니다.
