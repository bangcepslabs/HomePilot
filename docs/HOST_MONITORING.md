# 호스트 모니터링

## 관측 모드

| 모드 | 의미 | Phase 1 범위 |
| --- | --- | --- |
| `MOCK` | 결정적 테스트 샘플 | 응답 `quality=MOCK`, `scope=mock`. 실제 관측으로 저장하지 않도록 테스트 용도 |
| `LOCAL_PROCESS` | psutil을 직접 실행하는 OS 프로세스 | Windows에서 Windows 시스템 API가 반환하는 개발 PC 범위. Ubuntu에서 직접 실행하면 그 Ubuntu host 범위가 될 수 있음. Ubuntu는 아직 미검증 |
| `CONTAINER` | Docker 컨테이너/cgroup/network namespace 안에서 관측 | Compose 개발 기본값. Docker Desktop에서는 Linux VM/컨테이너 범위이지 실제 Windows 호스트가 아님 |
| `HOST_AGENT` | 별도 최소 권한 host agent로부터 관측 예정 | 인터페이스/상태값만 마련됨. agent와 전송 API는 구현하지 않아 모든 수치는 `null`/`UNAVAILABLE` |

모드와 scope를 모든 current/history 결과에 넣습니다. 숫자만 보고 다른 시스템의 값으로 해석하지 않습니다.

## 측정값과 미지원 처리

직접 프로세스 모드는 psutil CPU 전체/논리 코어별 사용률, 메모리 total/available/used, swap, 시스템 root disk, network interface 누적 바이트, boot time/uptime, CPU 식별정보와 센서 값을 읽습니다. Windows는 센서 API가 없을 수 있습니다. 초기 CPU interval이 준비되지 않았거나 sensor/OS가 값을 제공하지 않으면 `null`과 `unsupported` 이유를 반환합니다.

컨테이너 모드는 Linux cgroup v2에서 제공하는 CPU quota 기준 사용률, memory/swap current/limit을 사용하고 컨테이너 root filesystem과 network namespace 바이트 카운터를 측정합니다. cgroup 파일/limit가 없으면 해당 값은 `null`입니다. 물리 core, 호스트 boot time, 호스트 CPU 모델, 호스트 이름, 호스트 온도와 per-core CPU를 컨테이너 사실로 추측하지 않습니다. 컨테이너 uptime은 collector process의 관측 시작 이후 시간입니다. OS/kernel 필드는 컨테이너가 공유하는 커널 범위로 표시합니다.

`HOST_AGENT`를 선택하면 collector는 준비되지 않은 상태를 분명히 반환합니다. 이 상태를 호스트 `HEALTHY`나 0으로 대체하지 않습니다.

## 주기, 오류, 카운터

- current cache 수집 기본 간격: 5초. 설정은 `HOMEPILOT_COLLECTION_INTERVAL_SECONDS`.
- history 기본 저장 간격: 60초. 설정은 `HOMEPILOT_HISTORY_INTERVAL_SECONDS`.
- 초기 이력 보관: 7일. 설정은 `HOMEPILOT_HISTORY_RETENTION_DAYS`.
- 단일 background loop가 수집을 수행해 동일 작업이 겹치지 않습니다. psutil 작업은 thread에 위임해 API event loop를 막지 않습니다.
- collector 예외는 타입만 기록하고 다음 주기에 재시도합니다. API와 `/health`는 collector 실패로 종료되지 않습니다. 기존 값은 나이가 지나면 `STALE`이 됩니다.
- 누적 network 카운터가 초기화/감소하면 음수 delta를 만들지 않고 현재 누적값과 품질 사유를 표시합니다.
- 이력 정리는 시간당 수행됩니다. 수집은 5초, 영구 보존은 기본 60초 기준입니다.

## 정확한 host 통합

실제 Ubuntu host 메트릭이 필요한 경우 privileged 컨테이너, 전체 host filesystem 또는 Docker Socket을 추가하지 않습니다. 향후 별도 non-root host agent를 설계해 제한된 메트릭만 authenticated HomePilot API에 전달하는 방식을 검토합니다. Ubuntu 운영 host 실제 값은 현재 미검증입니다.
