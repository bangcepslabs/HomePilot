# API 참조

API base path는 `/api/v1`입니다. JSON의 `*_utc` 시간은 UTC이며 응답의 `*_local` 시간은 설정된 `HOMEPILOT_DISPLAY_TIMEZONE`(기본 `Asia/Seoul`) 기준입니다. Compose 기본 host origin은 `http://127.0.0.1:8094`입니다. Phase 3 Vite 개발 서버는 `http://127.0.0.1:5173`에만 바인딩하고 same-origin API 경로를 backend 8094로 proxy합니다. Production runtime은 Vite 빌드 정적 파일과 API를 8094 same-origin에서 제공합니다.

## 공개 상태 경로

| Method/path | 목적 | 성공 응답 |
| --- | --- | --- |
| `GET /health` | 프로세스가 요청에 응답하는지 확인 | `200 {"status":"ok"}` |
| `GET /ready` | DB 연결과 collector background task 준비 확인 | `200 {"status":"ready"}` 또는 최소 오류 `503` |

두 경로는 인증 없이 사용할 수 있고 내부 예외, DB 경로, 호스트명은 반환하지 않습니다.

## 관리자 세션

관리자 계정은 로컬 CLI로 처음 만듭니다.

```sh
docker compose run --rm app python -m homepilot.cli bootstrap-admin --username admin
```

CLI가 암호를 두 번 입력받습니다. 암호는 12자 이상이며 명령행이나 환경변수에 넣지 않습니다. 초기 관리자 부재 시 API는 암호를 자동 생성하거나 무인증으로 열지 않습니다.

같은 브라우저 origin에서 로그인합니다. 아래 값은 사용자가 프롬프트에서 직접 입력하며 실제 인증정보 예시가 아닙니다.

```sh
curl -i -c cookies.txt -H 'Origin: http://127.0.0.1:8094' \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<관리자 암호를 입력>"}' \
  http://127.0.0.1:8094/api/v1/auth/login
```

서버는 HttpOnly, SameSite=Strict, 만료시간이 있는 세션 쿠키를 발급하고 token 해시만 SQLite에 저장합니다. 로그인 실패 횟수가 설정 임계값에 도달하면 잠금 기간 동안 `429`와 `Retry-After`를 반환합니다. 암호 재설정은 컨테이너에서 `python -m homepilot.cli reset-password --username admin`을 실행합니다. 이는 기존 세션을 폐기합니다.

`GET /api/v1/auth/me`는 현재 관리자 이름을 반환하고, `POST /api/v1/auth/logout`은 현재 세션을 폐기합니다. 두 경로와 모든 시스템/호스트 API는 인증이 필요합니다. Login/logout은 same-origin `Origin`을 확인합니다.

## 시스템 상태

`GET /api/v1/system/status`는 버전, 실행 환경, 시작시각(UTC/로컬), 경과 초, collector 상태/모드/최근 성공시각/연속 실패 수, DB 파일/WAL 크기(바이트)를 반환합니다.

```json
{
  "version": "0.1.0",
  "environment": "development",
  "started_at_utc": "2026-12-17T05:00:00Z",
  "started_at_local": "2026-12-17T14:00:00+09:00",
  "uptime_seconds": 12.5,
  "collector_state": "RUNNING",
  "collection_mode": "CONTAINER",
  "last_success_at_utc": "2026-12-17T05:00:10Z",
  "consecutive_failures": 0,
  "database_size_bytes": 73728,
  "database_wal_size_bytes": 0
}
```

이 값은 예시 형식이며 실제 운영 관측값이 아닙니다. collector 상태는 `WARMING_UP`, `RUNNING`, `DEGRADED`, `DISABLED`, `NOT_CONFIGURED` 중 하나입니다.

## 호스트 정보와 메트릭

- `GET /api/v1/host/info`: 호스트 식별/OS/kernel/CPU/core/메모리/boot time 및 collection mode/scope/quality/미지원 이유.
- `GET /api/v1/host/metrics/current`: 최근 측정의 CPU 및 코어별 CPU, 메모리, swap, disk, 누적 network, uptime, 온도, 관측 시각, freshness, 품질 및 null 이유.
- `GET /api/v1/host/metrics/history`: 저장된 60초 기본 간격 이력을 반환합니다.
- `GET /api/v1/host/metrics/aggregates`: 5분/1시간/1일 집계 이력을 조회하며 `resolution=auto|5m|1h|1d`, `start`, `end`, `limit`을 지원합니다. `auto`는 기간 길이에 따라 해상도를 선택합니다. 응답은 표본 수와 누락 수를 포함합니다.

History query:

| Parameter | 기본/제약 |
| --- | --- |
| `start`, `end` | ISO 8601, 기본 최근 설정 시간 범위, start < end, 조회 간격은 보관 기간 이내 |
| `limit` | 기본 500, API 상한 1000이며 설정 상한보다 클 수 없음 |
| `bucket_seconds` | 생략 시 저장 row, 지정 시 60~3600초 bucket 평균. 허용 범위 외 값은 422 |

시간 역전, retention 초과 및 잘못된 query는 `422`입니다. 저장 상한을 넘어 자른 경우 `truncated=true`입니다. CPU/메모리 등 gauge는 평균으로 집계하고, 누적 네트워크 카운터는 bucket의 마지막 관측값을 사용합니다.

대시보드 기간 선택은 최근 1시간에 60초 원본 bucket, 24시간/7일에 5분 aggregate, 30일에 1시간 aggregate를 사용합니다. 페이지는 이 API 상한 내에서만 데이터를 요청하고 빠진 표본을 0으로 채우지 않습니다.

```sh
curl -b cookies.txt 'http://127.0.0.1:8094/api/v1/host/metrics/current'
curl -b cookies.txt 'http://127.0.0.1:8094/api/v1/host/metrics/history?limit=120&bucket_seconds=300'
```

## 오류 형식

잘못된 요청은 입력값이나 암호를 포함하지 않는 공통 envelope를 사용합니다. `401`은 인증 필요, `403`은 origin 거부, `422`는 요청 범위 오류, `429`는 로그인 잠금, `503`은 readiness/초기 관측 미준비를 나타냅니다.

```json
{"error":{"code":"invalid_request","message":"Request validation failed"}}
```

## Phase 2 서비스 관제

모든 아래 경로는 관리자 세션을 요구합니다. POST/PATCH는 같은 origin의 `Origin` 헤더도 필요합니다. 생성/수정은 HomePilot 레지스트리만 변경합니다.

| Method/path | 동작 |
|---|---|
| `GET /api/v1/services?limit=50&offset=0` | 서비스 목록, 상태 포함, limit 1~100 |
| `GET /api/v1/services/summary` | 건강 상태별 개수 |
| `GET /api/v1/services/dependency-graph?limit=200` | 서비스 관계 지도 projection. 관리자 인증, 최대 500개 노드, `truncated` 및 `cycle_detected` 상태 포함 |
| `POST /api/v1/services` | 명시 등록, 201 / 중복 ID 409 |
| `GET /api/v1/services/{service_id}` | 상세 |
| `PATCH /api/v1/services/{service_id}` | 이름/설명/health 설정 변경, enabled=false 비활성화 |
| `GET /api/v1/services/{service_id}/health` | 최신 health 및 freshness |
| `GET /api/v1/services/{service_id}/history?start=&end=&limit=100` | 최대 500개, 기본 최근 24시간, 범위 최대 30일 |
| `GET /api/v1/docker/containers?limit=50&offset=0` | Docker 연결 상태 및 등록된 Docker 서비스 목록 |
| `GET /api/v1/docker/containers/{container_id}` | Collector 미구성 시 503 |
| `GET /api/v1/events?start=&end=&service_id=&limit=100&offset=0` | 이벤트 페이지 |
| `GET /api/v1/events/summary` | 최근 24시간 유형별 개수 |
| `GET /api/v1/characters/states` | backend 캐릭터 상태 계산 결과 |
| `GET /api/v1/dashboard/summary` | 서비스/event/Docker 관측 요약 |

Create body:

```json
{
  "id": "sample-health",
  "name": "Sample Health",
  "service_type": "HTTP",
  "adapter_type": "HTTP",
  "host_id": "local",
  "target_url": "http://127.0.0.1:18081/health",
  "check_interval_seconds": 30,
  "timeout_seconds": 3,
  "failure_threshold": 3,
  "recovery_threshold": 2,
  "enabled": true
}
```

HTTP 검사 target은 관리자가 `HOMEPILOT_HEALTH_ALLOWED_TARGETS` JSON 배열에 정확히 허용한 host:port여야 합니다. 기본 배열은 비어 있습니다. query/userinfo/fragment, 허용되지 않은 주소, metadata 주소는 거부됩니다. Redirect는 따라가지 않습니다. API 예시 URL은 테스트 fixture이며 실 서비스 정보를 의미하지 않습니다. 응답에서 Docker Collector가 비구성 상태이면 `{ "source": "UNAVAILABLE", "quality": "NOT_CONFIGURED", "items": [] }`로 표시됩니다. 실측 컨테이너 데이터를 만들지 않습니다.
# Phase 2-1 Docker discovery

`GET /api/v1/docker/containers` remains behind administrator authentication. With collector unset or unreachable it returns `source: UNAVAILABLE`, `quality: NOT_CONFIGURED` and an empty candidate list. Before the Collector completes its first Docker observation it returns `source: UNAVAILABLE`, `quality: UNKNOWN`; cached observations older than 15 seconds return `quality: STALE`. The Collector refreshes snapshots in the background every 5 seconds and API requests do not perform Docker daemon calls. If an opt-in collector is reachable, it returns sanitized candidate records and source `DOCKER_COLLECTOR`. Listing a candidate never creates a service. Candidate projections omit env, arbitrary labels, mount/source paths, commands, health log contents, and raw inspect data. The collector profile is not enabled by the default Compose invocation.

When the opt-in Collector is connected, Docker listing uses Engine `all=1`: a stopped but existing container remains a candidate with `execution_state: STOPPED`. Runtime metrics are `null` with `metrics_state: NOT_RUNNING`; no stats request is made for a stopped container. After removal it is absent from the candidate list. Collector unavailable remains `UNAVAILABLE` / `NOT_CONFIGURED`.
# Phase 5 알림 API

모든 `/api/v1` endpoint는 기존 관리자 세션을 요구한다. POST/PUT/PATCH/DELETE에는 동일 Origin 검증을 적용한다. 목록은 `limit` 1–100, `offset` 0 이상을 지원한다. 시각은 UTC로 저장하고 기존 API 시간 직렬화 정책을 따른다.

| Method | Path | 설명 |
| --- | --- | --- |
| GET, POST | `/api/v1/alert-rules` | 규칙 목록과 생성 |
| PUT, DELETE | `/api/v1/alert-rules/{rule_id}` | 전체 규칙 변경, 삭제(이전 incident 보존) |
| GET | `/api/v1/incidents?status=&severity=&target_id=&limit=&offset=` | 장애 사건 필터 및 페이지네이션 |
| GET | `/api/v1/incidents/{incident_id}` | 장애 사건 상세 |
| POST | `/api/v1/incidents/{incident_id}/acknowledge` | 확인 메모 저장. 복구를 수행하지 않음 |
| GET | `/api/v1/notifications?unread_only=&limit=&offset=` | 알림 목록, 전체/미확인 건수 |
| POST | `/api/v1/notifications/{notification_id}/read` | 개별 읽음 처리 |
| POST | `/api/v1/notifications/read-all` | 미확인 알림을 일괄 읽음 처리 |
| GET, POST | `/api/v1/notification-channels` | 채널 조회/생성 |
| PUT, DELETE | `/api/v1/notification-channels/{channel_id}` | 채널 변경/비활성화 |
| POST | `/api/v1/notification-channels/{channel_id}/test` | 테스트 전달을 outbox에 등록 |
| GET | `/api/v1/notification-deliveries?limit=&offset=` | 전달 시도 이력 |

규칙 유형은 CPU, MEMORY, DISK, SERVICE_HEALTH, SERVICE_EXECUTION, RESPONSE_TIME, TASK_FAILURE, COLLECTOR, DATA_FRESHNESS다. 규칙 입력에는 `name`, `rule_type`, `target_type`, `target_id`, `enabled`, `warning_threshold`, `critical_threshold`, `duration_seconds`, `critical_duration_seconds`, `consecutive_failures`, `recovery_successes`, `cooldown_seconds`, `channel_ids`가 포함된다. 두 metric threshold는 경고값이 장애값보다 클 수 없다.

ntfy API 응답은 server URL과 Topic 설정 여부만 제공하고 Topic 원문은 가린다. Telegram token/chat ID는 API 모델에 포함하지 않는다. 실제 외부 발송은 채널 활성화 및 안전한 서버 환경변수 설정이 필요하다.

예시:

```json
{
  "name": "호스트 CPU 사용률",
  "rule_type": "CPU",
  "target_type": "HOST",
  "target_id": null,
  "enabled": true,
  "warning_threshold": 80,
  "critical_threshold": 95,
  "duration_seconds": 300,
  "critical_duration_seconds": 180,
  "consecutive_failures": 1,
  "recovery_successes": 2,
  "cooldown_seconds": 300,
  "channel_ids": []
}
```

빈 `channel_ids`는 내장 HomePilot 알림만 사용한다.

## Phase 6 복구

모든 경로는 관리자 세션이 필요합니다. 정책 변경, 요청/승인/거부/취소, 유지보수 변경에는 same-origin 검증과 최근 재인증이 추가됩니다.

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| GET, PUT | `/api/v1/recovery/policies[/{service_id}]` | 정책 조회/서비스별 갱신 |
| POST | `/api/v1/recovery/policies/{service_id}/circuit-breaker/reset` | 관리자 재인증 및 사유 필수인 breaker 수동 해제. 시도 수/cooldown은 유지 |
| POST | `/api/v1/recovery/dry-run` | 관측 및 정책 판정. 외부 동작 없음 |
| POST, GET | `/api/v1/recovery/actions` | idempotency key로 승인 요청 생성 / 요청 목록 |
| GET | `/api/v1/recovery/actions/{id}` | 요청 상세 |
| GET | `/api/v1/recovery/actions/{id}/attempts` | 시도 이력 |
| POST | `/api/v1/recovery/actions/{id}/approve` | 관리자 승인 및 단일 사용 승인 생성 |
| POST | `/api/v1/recovery/actions/{id}/reject` | 요청 거부 |
| POST | `/api/v1/recovery/actions/{id}/cancel` | 요청 취소 |
| POST | `/api/v1/recovery/actions/{id}/execute` | 테스트 환경 전용 대기열 등록. `QUEUED` 반환, 별도 Worker가 처리 |
| POST | `/api/v1/recovery/actions/{id}/reconcile` | 불확실 결과에 대한 최신 관측 기록 |
| GET, POST | `/api/v1/recovery/maintenance` | 유지보수 목록/생성 (`service_id` query 필수) |
| DELETE | `/api/v1/recovery/maintenance/{id}` | 유지보수 구간 비활성화 |
| GET | `/api/v1/recovery/audit` | 복구 감사 기록 |

`POST /api/v1/auth/reauth`는 `{ "password": "..." }`를 받아 현재 관리자 세션에 최근 재인증 시각을 설정합니다. 암호를 로그/저장소에 기록하지 않습니다. 모든 기본 설정에서 운영 executor는 비활성입니다. `/execute`는 `QUEUED`로 등록하고 테스트 전용 Worker가 처리합니다. 작업 상태는 `QUEUED`, `RUNNING`, `VERIFYING`, `SIMULATED`, `FAILED`, `DENIED`, `BLOCKED`, `UNKNOWN_OUTCOME` 등으로 서비스 Health와 별도로 관리합니다. `VERIFYING`은 실제 복구 성공을 뜻하지 않습니다. TEST+MOCK의 `SIMULATED`도 실제 제어 또는 복구 성공을 뜻하지 않습니다. TEST+LOOPBACK_FIXTURE는 고정 loopback test fixture만 호출하며 운영에서 사용할 수 없습니다.

Action 상세 응답은 `execution_result`와 `verification_state`를 따로 반환합니다. `completed_at`은 executor 종료 시각이며 `verification_started_at`, `verification_deadline_at`, `verification_completed_at`, `verification_last_observation_id`, `verification_last_observed_at`, `verification_consecutive_successes`, `verification_reason`은 새 Health 관측 기반 확인 과정입니다. START/RESTART의 terminal `SUCCEEDED`는 신규 관측으로 회복 threshold를 충족했다는 뜻입니다. STOP의 성공은 STOPPED 관측을 의미하고 incident 해소를 의미하지 않습니다. HEALTH_CHECK의 검증 상태는 관측된 Health 결과를 담을 수 있으므로 작업 성공과 서비스 HEALTHY를 구분해야 합니다. 결과 알림은 in-app 알림만 생성하며 운영 외부 채널을 발송하지 않습니다.

Recovery Policy 응답은 `automatic_runtime_enabled`, circuit breaker 상태/사유/개방 시각/관련 Incident 및 Action, 마지막 관리자 해제 시각·사유를 반환합니다. 중첩 `evaluation`은 마지막 평가 UTC 시각, 결과/차단 사유, 관측 cursor, 연속 실패 횟수, Incident/hour/day 시도 수, cooldown 종료 시각과 최근 queue action을 제공합니다. `/api/v1/characters/states`도 서비스 Health 상태와 분리된 recovery overlay로 breaker, 차단 사유, cooldown, 실패/시도 count 및 관리자 개입 여부를 표시합니다.
## Phase 7-A 통계 분석 API

모든 endpoint는 관리자 인증을 요구합니다. 시간은 UTC ISO-8601 형식입니다.

- `GET /api/v1/analysis/status`: 분석 설정과 최근 실행
- `GET /api/v1/analysis/runs?limit=20&offset=0`: 실행 이력 페이지
- `GET /api/v1/analysis/anomalies?state=OPEN&target_id=...&metric=...`: 이상 징후 조회
- `GET /api/v1/analysis/trends?target_id=...&metric=...`: 자원 추세 및 조건부 ETA
- `GET /api/v1/analysis/incidents?window_days=30`: 장애와 검증 복구 통계
- `GET /api/v1/analysis/correlations?start=...&end=...`: 사건 시간 공존 조회. 최대 7일이며 인과관계를 뜻하지 않습니다.

표본 부족과 계산 불가는 quality 및 `null` 값으로 표현합니다.

## Phase 7-B AI ??

?? /api/v1/ai ??? ??? ??? ????. ?? ?? ? Provider/?? ?? ??? ?? Origin ??? ????.

| Method and path | Purpose |
| --- | --- |
| GET /api/v1/ai/provider | ?? Provider, ?? ?? ? ?? ?? ?? |
| PUT /api/v1/ai/provider | Provider ? ??? ?? ?? ?? |
| POST /api/v1/ai/jobs | ??? ?? ?? ?? |
| GET /api/v1/ai/jobs | ??/?? ??, limit/offset ?? |
| GET /api/v1/ai/jobs/{job_id} | ?? ?? ? ??? ?? |
| POST /api/v1/ai/reports | ??/?? ??? ?? ?? |
| GET /api/v1/ai/reports | ?? ??? ??? ?? |
| GET /api/v1/ai/reports/{report_id} | ??? ?? |
| GET /api/v1/ai/usage | HomePilot ?? Provider ?? ? |

?? ??? analysis_type, target_key, period_start, period_end ? ?? provider?. ??? UTC? ???? ?? 30???. ??? ANOMALY_ANALYSIS, INCIDENT_ANALYSIS, DAILY_REPORT, WEEKLY_REPORT?. Codex CLI? ?? ?????? ?? ?? ???? ??? ?? ??? ??? ????. Mock? TEST??? ????.

job ??? PENDING, RUNNING, SUCCEEDED, FAILED, CANCELLED, AUTH_REQUIRED, RATE_LIMITED, UNAVAILABLE, INVALID_RESPONSE, UNKNOWN_OUTCOME??. result? schema_version? ??? ??? JSON?? evidence_refs? ?? ?? ??? ????. ?? ???? raw CLI stderr? ???? ???.

?? ??: analysis_type=ANOMALY_ANALYSIS, target_key=system, period_start? period_end? ISO-8601 UTC ???.

## Phase 7-C ?? ??

AI ?? ??? ?? ??? API? ????: `/api/v1/analysis/status`, `/anomalies`, `/trends`, `/incidents`, `/api/v1/ai/provider`, `/jobs`, `/reports`. ?? ??? ?? ???? ????? ?? ??? ??? same-origin CSRF ??? ????. ??? AI ?? ??? Provider/job ???? ???? ??? Health ??? ???? ???.

## Phase 8-C 연동 상태

Adapter endpoint 및 지원 범위는 [SERVICE_INTEGRATION_CONTRACTS.md](SERVICE_INTEGRATION_CONTRACTS.md)에 기록했습니다. 운영 Docker Collector와 Recovery Executor는 권한 경계가 검증되지 않아 비활성 상태입니다. Codex CLI와 외부 알림도 기본 비활성입니다.

## 예약 백업 자동화 상태

`GET /api/v1/automation/backup`은 관리자 세션이 필요한 읽기 전용 API입니다. 운영 Compose가 제공하는 `/automation-status/summary.json` 상태 projection만 읽으며, 설정되지 않음, 기록 없음, 실행 중, 성공, 실패, 잠금 거부, 오래된 성공(`STALE`) 및 잘못된 상태 파일을 구분합니다. 성공 상태는 scheduler가 백업 생성과 SQLite integrity check를 마쳤다는 의미입니다. 응답은 시작·완료 UTC 시각, 백업 바이트 크기, 상태와 제한된 실행 이력만 포함하고 백업 파일명·digest·절대 경로는 포함하지 않습니다. 백업 파일 자체에 대한 API 접근은 제공하지 않습니다.

`GET /api/v1/automation/report`는 예약 운영 보고서의 상태만 반환하는 관리자 전용 읽기 API입니다. `report.json` projection에는 상태, 시작·완료 UTC 시각 및 결과 파일 크기만 포함됩니다. 보고서 본문, 경로, digest, 호스트명, 서비스명과 예외 원문은 반환하지 않습니다. 36시간을 넘긴 성공과 2시간 넘게 끝나지 않은 실행은 `STALE`로 투영됩니다.
# Worker 운영 이력

`GET /api/v1/automation/workers/history?hours=24`는 관리자 인증이 필요한 읽기 전용 API다. `hours`는 1~168로 제한하고 최대 10,000개 표본만 반환한다. 표본마다 Worker 이름, 제한된 상태 값, 표본 UTC 시각, 마지막 heartbeat UTC 시각을 반환한다. 내부 예외, 파일 경로, 환경변수 및 credential은 포함하지 않는다. 전체 기본 수집 간격은 300초, 보관은 30일이다.

`GET /api/v1/automation/backup` 응답의 `restore_verification`은 별도 상태 파일의 안전한 projection입니다. 상태, UTC 시작/완료 시각 및 백업 크기만 제공하며, 파일명·경로·digest·오류 메시지는 반환하지 않습니다. 미실행, 잘못된 기록 및 14일 지난 성공은 각각 `NO_RECORDED_RUN`, `STATUS_INVALID`, `STALE`로 구분됩니다.

`GET /api/v1/automation/workers/trend?days=30`는 관리자 전용 읽기 API다. `days`는 1~30 범위이며 요청 기간은 `HOMEPILOT_WORKER_HEALTH_RETENTION_DAYS`를 초과할 수 없다. 응답은 최근 표본을 Worker별 48개 시간 구간으로 축약하고 각 구간의 가장 최근 상태만 반환한다. `bucket_interval_seconds`와 `source_sample_count`로 집계 범위와 검사한 원본 표본 수를 명시한다. 원본 읽기는 최대 500,000개이며 초과 시 `truncated=true`를 반환한다. 빈 구간은 항목이 없으며 정상 상태로 간주하지 않는다.
