# 데이터베이스

## 테이블

| 테이블 | 역할 | 주요 인덱스/제약 |
| --- | --- | --- |
| `hosts` | host ID, 첫/최근 관측시각, 이름/OS/kernel/CPU/core/memory/boot time, collection mode/scope | host ID PK |
| `host_metrics` | 시각별 CPU/per-core, memory, swap, disk, network 누적값, uptime, 온도, mode/scope/status/quality/미지원 사유 | `(host_id, measured_at)`, `measured_at`, host FK |
| `admins` | 관리자 이름, Argon2id password hash, 활성 여부, 생성시각 | username unique |
| `auth_sessions` | token SHA-256, admin ID, 생성/만료시각 | 만료시각, 관리자 FK |
| `login_throttles` | 계정별 실패 횟수와 잠금 종료 시각 | username PK |
| `services` | 사용자가 승인 등록한 서비스와 adapter/health 정책 | enabled/type, ID PK |
| `service_observations` | 실행·health·task 상태 축, 출처/품질, 마지막 성공/실패와 수집 시각 | `(service_id, observed_at)`, FK |
| `health_check_history` | HTTP 결과, 응답시간/status/error와 연속 카운터 | `(service_id, checked_at)`, FK |
| `service_events` | health 전이 및 등록/stale 이벤트 | `occurred_at`, FK |
| `container_metrics` | 향후 Docker 수집 시 container CPU/memory/network/block I/O 측정 스키마 | `(container_id, measured_at)` |
| `alembic_version` | 스키마 migration 상태 | Alembic 관리 |

모든 내부 datetime은 UTC로 정규화해 저장합니다. SQLite timezone column은 저장 시 UTC naive로 기록되고 조회 시 UTC aware로 복원됩니다. API 화면용 `Asia/Seoul` 변환은 표현 계층에서 수행합니다.

## 동시성, 잠금, 보관

초기 single-process/single-Uvicorn-worker에서 SQLAlchemy sync engine과 SQLite WAL을 사용합니다. `busy_timeout=30s`, foreign key 활성화를 설정하고 수집은 짧은 insert transaction으로 분리합니다. WAL은 reader와 writer의 동시 접근을 개선하지만 SQLite를 다중 writer DB로 바꾸지는 않습니다. 추가 worker/다중 host가 필요해지면 부하를 측정해 PostgreSQL을 평가합니다.

현재 화면은 RAM cache에서 읽고 API는 SQLite를 조회합니다. 이력 insert 작업이 진행 중이어도 WAL reader 조회를 지원합니다. 보관 만료 row는 기본 7일 기준으로 시간당 삭제합니다. SQLite는 삭제 후 파일 공간을 자동으로 반환하지 않을 수 있으므로 system status에서 DB 및 WAL 파일 byte 크기를 보고합니다. 운영자 관리 VACUUM/백업 정책은 배포 전 정해야 합니다.

## 크기 추정

60초마다 1개 행, 7일이면 host당 약 `7 × 24 × 60 = 10,080`개 행입니다. JSON 코어 배열, quality payload, SQLite index/페이지와 WAL을 포함한 실제 용량은 CPU core 수와 데이터 값에 따라 달라지므로 설치 후 측정해야 합니다. Phase 1의 API는 현재 DB/WAL 크기를 byte로 제공합니다. 부하 시험 결과와 정확한 성장률은 Phase 1 보고서에 기록합니다.

## 영속 경로와 마이그레이션

Docker Compose named volume은 전용 project volume으로 `/data`에 연결하고 DB는 `/data/homepilot.db`에 둡니다. 운영 컨테이너는 읽기 전용 root filesystem이고 다른 프로젝트의 볼륨을 공유하지 않습니다. 앱 시작 시 Alembic `upgrade head`를 적용합니다. 데이터 삭제/다운그레이드가 자동 수행되지는 않습니다. DB/볼륨 백업과 복구 시험은 Ubuntu 배포 전에 정해야 합니다.

Phase 2 schema revision `c71e6d9a32b1`은 Phase 1 revision 다음에 추가됩니다. 기존 host/admin/metrics 행을 복사하거나 재생성하지 않고 새 서비스 테이블만 추가합니다. Health history는 기본 30일, event는 90일 보존하며 1시간마다 정리합니다. 서비스 observation은 서비스당 최근 500개만 남깁니다. 서비스 설정 최대 100개가 기본입니다. 실제 30개 대상의 15분 이상 부하/DB 증가 측정 결과는 Phase 2 보고서에 기록하며 이번 runtime은 HomePilot 전용 DB volume을 사용합니다.
# Phase 2-1 retention and file maintenance

Configured host raw metrics currently retain the established seven-day default; SQLite uses WAL and a 30-second busy timeout. Target retention horizons and gaps are documented in [DATA_RETENTION.md](DATA_RETENTION.md). Multi-resolution aggregate tables are not implemented in this phase-2-1 change, so do not interpret configured event/service history as satisfying the complete target policy. No migration was added; existing schema/data remains compatible. Measure the database main file and `-wal` independently.
# Phase 6 스키마

Alembic revision `138d874eb9a8`은 recovery_policies, action_requests, action_approvals, action_attempts, maintenance_windows, audit_logs를 추가하고 auth_sessions에 최근 재인증 시각을 추가합니다. 정책별 서비스 고유성, 요청 idempotency, 요청별 단일 승인/attempt 번호와 활성 서비스 요청의 SQLite partial unique index를 둡니다. Mock 실행은 시도와 감사 결과를 저장하지만 서비스 상태 데이터를 바꾸지 않습니다.


## WAL ?? ??

`deploy/scripts/database-maintenance.sh --status`? HomePilot ?????? DB/WAL byte ??, journal mode, page size/count, freelist? `wal_autocheckpoint`? ?? ?????. `--checkpoint-passive`? SQLite? PASSIVE checkpoint? ???? writer? ????? WAL truncate/VACUUM? ?? ????. ??? HomePilot Compose project? ?????. ?? TRUNCATE, ?? VACUUM ?? ?? ??? ????? ?????. ?? ?? DB ??? ?? WAL ?? ? checkpoint ???? Ubuntu?? ???? ???.

## DB/WAL 용량 상태

관리자용 시스템 상태 API와 대시보드는 SQLite 본 파일과 `-wal` 파일 크기를 따로 보여주고 합계를 설정된 경고 한도와 비교한다. 기본 경고 한도는 1 GiB, 위험 한도는 2 GiB이며 `HOMEPILOT_DATABASE_SIZE_WARNING_BYTES`와 `HOMEPILOT_DATABASE_SIZE_CRITICAL_BYTES`로 조정한다. 위험 한도는 경고 한도보다 커야 한다. SQLite 파일 크기를 확인할 수 없거나 in-memory DB이면 상태는 `UNKNOWN`이다. 이 관측은 자동 삭제, checkpoint, VACUUM 또는 서비스 제어를 실행하지 않는다.
# Worker 상태 표본

`worker_health_samples`는 백그라운드 loop의 상태와 마지막 heartbeat 시각을 5분 간격 기본값으로 보존한다. 기본 보관은 30일이며 `HOMEPILOT_WORKER_HEALTH_SAMPLE_INTERVAL_SECONDS`(60~3600초), `HOMEPILOT_WORKER_HEALTH_RETENTION_DAYS`(1~365일)로 설정한다. worker 이름과 표본 시각의 복합키는 중복 기록을 무시하고, 시각 인덱스로 기간 조회 및 만료 정리를 지원한다. 표본은 상태 감시 증거이며 진행률, 작업 성공률 또는 외부 연동의 준비 상태를 뜻하지 않는다.

Worker 장기 이력 API는 30일 데이터를 Worker별 48개 시간 버킷으로 제한하여 반환한다. 각 버킷의 마지막 관측 상태만 표시하고 데이터가 없으면 빈 구간으로 남긴다. 원본 표본은 요청당 최대 500,000개까지 검사하며 `truncated`를 통해 제한 도달 여부를 알린다. 이 응답은 장기 추세용 projection이며 원시 이력 API의 표본을 대체하지 않는다.
