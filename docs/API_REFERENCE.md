# API 참조

API base path는 `/api/v1`입니다. JSON의 `*_utc` 시간은 UTC이며 응답의 `*_local` 시간은 설정된 `HOMEPILOT_DISPLAY_TIMEZONE`(기본 `Asia/Seoul`) 기준입니다. Compose 기본 host origin은 `http://127.0.0.1:8093`입니다.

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
curl -i -c cookies.txt -H 'Origin: http://127.0.0.1:8093' \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"<관리자 암호를 입력>"}' \
  http://127.0.0.1:8093/api/v1/auth/login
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

History query:

| Parameter | 기본/제약 |
| --- | --- |
| `start`, `end` | ISO 8601, 기본 최근 설정 시간 범위, start < end, 조회 간격은 보관 기간 이내 |
| `limit` | 기본 500, API 상한 1000이며 설정 상한보다 클 수 없음 |
| `bucket_seconds` | 생략 시 저장 row, 지정 시 60~3600초 bucket 평균. 허용 범위 외 값은 422 |

시간 역전, retention 초과 및 잘못된 query는 `422`입니다. 저장 상한을 넘어 자른 경우 `truncated=true`입니다. CPU/메모리 등 gauge는 평균으로 집계하고, 누적 네트워크 카운터는 bucket의 마지막 관측값을 사용합니다.

```sh
curl -b cookies.txt 'http://127.0.0.1:8093/api/v1/host/metrics/current'
curl -b cookies.txt 'http://127.0.0.1:8093/api/v1/host/metrics/history?limit=120&bucket_seconds=300'
```

## 오류 형식

잘못된 요청은 입력값이나 암호를 포함하지 않는 공통 envelope를 사용합니다. `401`은 인증 필요, `403`은 origin 거부, `422`는 요청 범위 오류, `429`는 로그인 잠금, `503`은 readiness/초기 관측 미준비를 나타냅니다.

```json
{"error":{"code":"invalid_request","message":"Request validation failed"}}
```
