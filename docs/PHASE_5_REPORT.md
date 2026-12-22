# HomePilot Phase 5 결과 보고

## 구현 범위

Phase 5는 기존 `HostMetric`과 `ServiceObservation`을 읽어 규칙을 평가합니다. 별도의 메트릭 수집기를 추가하지 않았습니다. CPU/RAM/Disk 임계값, 서비스 Health/실행/응답시간/작업 실패, Collector 및 데이터 신선도 규칙을 지원합니다. 지속 시간, 심각도, 연속 실패와 복구 표본, cooldown, 채널을 설정할 수 있습니다.

`AlertRuleState`, `Incident`, `Notification`, `NotificationChannel`, `NotificationDelivery`를 SQLAlchemy 모델과 Alembic migration으로 추가했습니다. 열린 사건 partial unique index와 transaction으로 중복을 억제합니다. acknowledgement는 사건 확인으로만 처리하고 복구와 구분합니다. 알림 평가는 장애 사건 상태와 분리되며, bounded retry, exponential backoff, 429 `Retry-After`, 채널/전역 rate limit을 적용합니다. 재시작 시 `SENDING` delivery는 `PENDING`으로 복구합니다. 외부 서버가 요청을 받았지만 응답 전에 프로세스가 끊기면 재전송될 수 있어 exactly-once는 보장하지 않습니다.

알림센터에는 알림, 사건, 규칙, 채널/outbox 화면이 있습니다. 가상 사무실 서비스 상세는 해당 서비스 사건을 표시하되 사건 확인으로 캐릭터 상태를 변경하지 않습니다. Telegram/ntfy는 설정 기능만 추가했습니다. 실제 계정 발송은 하지 않았으며 기본 외부 전송 gate는 꺼져 있습니다.

## 검증

마지막 전체 검사 결과:

- Backend pytest: **59 passed**
- Ruff 및 Python `compileall`: 통과
- Frontend typecheck, ESLint, Vitest: 통과 (Vitest 9 tests)
- Production build: 통과
- Playwright: 데스크톱/모바일 **18 passed**
- `pip-audit` runtime 및 dev lock: 각각 `No known vulnerabilities found`
- `npm audit --audit-level=high`: 취약점 0건
- `docker compose config -q`: 통과. 이미지 빌드나 컨테이너 생성은 하지 않음
- CycloneDX JSON: runtime/dev Python lock SBOM 생성. 파일은 로컬 증거 디렉터리에 보존

첫 soak 시도에서 incident 목록의 ORM 직렬화 오류를 발견해 중단했습니다. 목록 응답 모델에 `from_attributes` 스키마를 적용하고 목록/상세 API 회귀 테스트를 추가한 뒤 최종 15분 soak을 완료했습니다.

실제 FastAPI와 SQLite를 `TestClient`로 구동해 인증, CSRF, rule/channel API, incident/notification 목록 및 상세 응답 직렬화, 비밀값 숨김을 검증했습니다. 브라우저 테스트는 합성 fixture API 응답을 사용했습니다. 따라서 브라우저에서 실제 백엔드와 연결한 end-to-end 검증은 완료하지 않았습니다. fixture 기반 알림센터 캡처는 `artifacts/verification/phase5/alerts-desktop.png`, `artifacts/verification/phase5/alerts-mobile.png`에 있습니다.

Telegram 요청 payload는 loopback 전용 mock HTTP server로 확인했습니다. 429와 Retry-After는 mock transport로 확인했고, ntfy allowlist/SSRF 거부는 단위 테스트로 확인했습니다. 외부 Telegram/ntfy 서버 또는 사용자 계정은 사용하지 않았습니다.

## 15분 격리 soak

실제 실행 시간은 **900.0초**입니다. 임시 SQLite, Windows 로컬 프로세스, 합성 관측값을 사용했습니다. 단계별 5초 표본은 서비스/규칙 `5/10`, `10/50`, `30/100`에서 각각 60개입니다.

| 측정 | 결과 |
| --- | ---: |
| API 요청 / 실패 | 1,800 / 0 (HTTP 200 1,800건) |
| API 지연 평균 / p95 / p99 / 최대 | 5.891 / 9.894 / 21.291 / 40.561 ms |
| 규칙 평가 평균 / p95 / 최대 | 45.276 / 101.211 / 203.015 ms |
| 프로세스 CPU 평균 / p95 / 최대 | 5.921 / 8.6 / 121.9% |
| RSS 평균 / 최대 | 86,966,704 / 88,707,072 bytes (약 82.9 / 84.6 MiB) |
| HostMetric 행 | 180 (예상 180) |
| ServiceObservation 행 | 2,725 (시나리오 예상 2,700 + startup monitor 표본 25) |
| Incident / Notification / Delivery 행 | 16 / 32 / 32 |
| 대기 중 delivery / 열린 중복 사건 그룹 | 0 / 0 |
| SQLite DB 파일 before → after (증가) | 4,096 → 917,504 ( +913,408 bytes ) |
| SQLite WAL before → after (증가) | 630,392 → 4,284,832 ( +3,654,440 bytes ) |

CPU 최대값은 Windows 프로세스 측정의 다중 논리 코어 합산으로 100%를 넘을 수 있습니다. DB/WAL 크기는 soak가 사용한 임시 파일의 실측이며 Ubuntu 운영 디스크 예측이 아닙니다. 임시 DB는 실행 종료 시 제거했고 JSON/Markdown 측정값은 보존했습니다. 90분 테스트, 운영 서비스, Docker Collector, 외부 전송 지연/장애 부하, 재시작 간 데이터 보존은 이 soak에서 다루지 않았습니다.

## 보안 및 미완료 검증

- `pip-audit`와 `npm audit`는 통과했습니다. CycloneDX 파일은 Python lock dependency SBOM이며 OS 패키지/runtime 이미지 전체 SBOM이 아닙니다.
- 로컬 환경에서 `gitleaks` 및 `trivy` 실행 파일을 찾지 못했습니다. 따라서 현재 변경 파일의 Gitleaks 검사, OS/라이브러리 Trivy 검사, High/Critical 0건 여부는 **미검증**입니다. 검사 DB revision/시각도 기록할 수 없습니다. 검사 기준을 낮추거나 예외를 추가하지 않았습니다.
- GitHub Actions는 push를 하지 않았으므로 이번 branch tip에서 실행하지 않았습니다. 원격 push는 별도 승인 전까지 보류합니다.
- Docker daemon은 읽기 전용 상태 조회와 Compose 설정 검증만 했습니다. 테스트 컨테이너/볼륨/네트워크를 만들거나 삭제하지 않았고 기존 서비스를 변경하지 않았습니다.
- 운영 Ubuntu, real host metrics, real Docker 권한 경계, 실제 외부 계정 발송은 검증하지 않았습니다. Docker Collector는 계속 기본 비활성입니다.
- 재시작 시 전송 중 항목 복구와 단일 평가 재호출 idempotence를 단위 테스트했습니다. 다중 프로세스 동시 평가 경쟁은 부하 검증하지 않았습니다. 알림/사건/delivery 보존 만료 정책은 코드에 반영했으나, 이번 Phase에서는 만료 삭제의 장기 데이터 검증을 별도로 수행하지 않았습니다.

## Git과 다음 단계

기준은 `feature/phase-4-virtual-office`의 `92084e936c2d1fe23b3c5e14bbb0d5987ded2fc0`이며, 작업 브랜치는 `feature/phase-5-alerting`입니다. 이 결과는 로컬 커밋으로만 남깁니다. main, Phase 4, 운영 서버 및 원격 브랜치는 변경하지 않습니다.

**Phase 6 진입은 보류합니다.** Gitleaks와 Trivy를 같은 최종 코드/이미지 대상으로 실행하고 High/Critical 결과를 확보한 뒤 재평가해야 합니다. 또한 운영 적용 전 Ubuntu host 수집 범위 및 Docker 권한 경계를 별도 검증해야 합니다.
