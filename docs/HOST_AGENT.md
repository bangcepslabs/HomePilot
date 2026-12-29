# Ubuntu Host Agent

## 목적과 신뢰 경계

`HOST_AGENT`는 Ubuntu 호스트에서만 실행하는 별도 비특권 Python 프로세스다. Agent는 psutil로 CPU, load average, 메모리, swap, `/` 파일시스템 용량, disk/network I/O 누적값, uptime, 지원되는 온도를 읽고 5초 간격으로 HomePilot의 loopback API에 관측 DTO를 보낸다. 컨테이너에서 읽은 값은 이 경로로 전송하지 않는다.

Agent는 Docker socket, HomePilot DB, 관리자 세션, SSH key, 임의 명령 실행 권한을 갖지 않는다. systemd unit은 전용 `homepilot-agent` 사용자, `ProtectSystem=strict`, `ProtectHome=true`, `NoNewPrivileges`, 읽기 전용 `/proc`·`/sys`, localhost만 허용하는 IP 제한을 사용한다. sequence 상태 파일만 `/var/lib/homepilot-agent`에 기록한다. Agent 침해 시에도 호스트의 읽기 권한 및 loopback HomePilot 입력 권한은 남으므로 이를 완전한 sandbox로 간주하지 않는다.

## 관측 계약

POST `/internal/v1/host-agent/observations`는 Bearer token, 고정 Agent/host ID, UTC offset이 있는 측정 시각, `HOST_AGENT` 출처, Agent 버전, 단조 증가 sequence, UUID observation ID, 품질과 제한된 metric DTO를 요구한다. extra 필드는 거부하고 CPU/메모리/카운터 범위, JSON body 64 KiB, 15 요청/분, 기본 30초 최대 관측 age, 30초 미래 시계 오차를 제한한다.

같은 Agent sequence 재전송은 중복 성공으로 응답하고 저장 행을 추가하지 않는다. 이미 저장된 sequence보다 낮은 신규 요청은 거부한다. 너무 오래된 관측은 422로 거부되며, 연결이 끊겨 최신 관측 age가 30초를 넘으면 API의 freshness는 `STALE`, Agent 상태는 `STALE`로 나타난다. 지원되지 않는 온도/load/disk I/O는 0으로 대체하지 않고 null과 `unsupported` 사유로 보낸다. Host Agent host ID는 기존 container observation ID와 다르게 설정하여 이력과 분석 baseline이 섞이지 않도록 한다.

## 시험 구성 활성화

기본 `deploy/compose.yaml`은 `CONTAINER` 모드이며 Agent를 끈다. 운영자가 별도 신규 token을 안전한 경로에 provision한 뒤에만 `deploy/compose.host-agent.yaml` overlay를 명시해 API ingestion을 켠다. Compose secret은 컨테이너에 읽기 전용 파일을 제공하는 전달 방식이지 저장 매체 암호화를 보장하지 않는다. secret 파일은 HomePilot UID 10001만 읽도록 소유자/그룹과 `0440` 권한을 점검한다. Token을 `.env`, 인자, 보고서, 로그에 넣지 않는다.

Host에서 `/etc/homepilot/host-agent.env`를 만들고 `deploy/host-agent/host-agent.env.example`을 참고해 endpoint, 고유 Agent ID, 별도 host ID를 설정한다. `/etc/homepilot/host-agent.token`에는 서로 새로 발급한 Agent token을 두고 `root:homepilot-agent`, `0640`으로 제한한다. `LoadCredential`이 실행 시 token을 systemd credential 디렉터리에 전달한다. systemd unit에는 토큰을 환경변수로 싣지 않는다.

다음 절차는 운영자 승인 뒤 Ubuntu에서 수행할 운영 준비 예시이며 이번 단계에서 실행하지 않았다.

```sh
sudo useradd --system --home-dir /nonexistent --shell /usr/sbin/nologin homepilot-agent
sudo install -d -o root -g homepilot-agent -m 0750 /etc/homepilot
sudo install -o root -g homepilot-agent -m 0640 host-agent.env /etc/homepilot/host-agent.env
sudo install -o root -g homepilot-agent -m 0640 host-agent.token /etc/homepilot/host-agent.token
sudo install -o root -g root -m 0644 homepilot-host-agent.py /opt/HomePilot/host-agent/homepilot-host-agent.py
sudo install -o root -g root -m 0644 homepilot-host-agent.service /etc/systemd/system/homepilot-host-agent.service
sudo systemctl daemon-reload
sudo systemctl enable --now homepilot-host-agent.service
```

이 예시의 token 파일 생성과 service 활성화는 Phase 8-E 이후 별도 확인 항목이다. 재발급 시 Agent와 API의 token을 한 번에 교체하고, 연결 및 sequence 진행을 검증한 뒤 구 credential을 폐기한다. Agent logs에는 예외 종류와 HTTP 상태 코드만 남기며 body, authorization header, host payload는 출력하지 않는다.

## 테스트 현황

격리 FastAPI/SQLite test client에서 정상 인증, 인증 실패, 중복 sequence, host scope, metric projection, 오래된 관측 거부, 범위 초과 metric 거부를 검사한다. Linux systemd confinement, 실제 Ubuntu metric 특성, host credentials 권한, agent 재연결은 Windows에서 실행되지 않았으며 Phase 8-D/8-E 검증 대상이다.
