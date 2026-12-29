# 격리 데모 모드

## 목적과 경계

데모는 HomePilot 화면과 가상 사무실을 안전하게 둘러보기 위한 독립 구성이다. `/demo/office` 화면의 15개 시나리오는 브라우저 메모리에서 만든 합성 fixture다. 실제 API, 운영 서비스, 알림, AI, Docker daemon 또는 복구 기능에 요청하지 않는다. 화면에 보이는 서비스 이름도 예시용이다.

데모 Compose는 project `homepilot-ui-demo`, 자체 DB volume, 자체 network와 `127.0.0.1:8095` 포트를 사용한다. 운영 Compose와 volume을 공유하지 않고 Docker socket을 마운트하지 않는다. 현재 network는 loopback 포트 publish를 위해 일반 bridge를 사용한다. egress 자체를 차단하지 않으므로 데모 설정에서 외부 기능을 비활성화하며, 이 구성을 운영 배포에 사용하지 않는다.

## 실행

PowerShell에서 저장소 루트 기준으로 실행한다.

```powershell
docker compose -f deploy/compose.demo.yaml --env-file .env.demo.example config --quiet
docker compose -f deploy/compose.demo.yaml --env-file .env.demo.example up --build -d
```

`http://127.0.0.1:8095/demo/office`를 연다. 확인 가능한 readiness endpoint는 `http://127.0.0.1:8095/ready`다. 테스트/시연 구성의 DB는 이 Compose 전용 volume 아래에 유지된다.

```powershell
docker compose -f deploy/compose.demo.yaml --env-file .env.demo.example ps
docker compose -f deploy/compose.demo.yaml --env-file .env.demo.example stop
```

`stop`은 컨테이너를 중지하고 volume은 보존한다. 이 안내는 volume 삭제를 포함하지 않는다.

## 시나리오 및 설정

시연 화면은 서비스 5개, 10개, 30개 배치와 정상, 작업 중, 완료, 주의, 장애, 오프라인, UNKNOWN, 오래된 관측, 혼합 상태 예시 등을 제공한다. 캐릭터 표시와 사무실 설정은 브라우저 localStorage에만 저장된다. 화면의 배너와 footer는 fixture가 실제 수집 데이터가 아님을 알린다.

## 검증

브라우저 검증에서 15개 시나리오가 보였고 API 요청 0건, 페이지 오류 0건이었다. 가로 넘침은 데스크톱, 태블릿, 390px 및 360px 폭에서 관측되지 않았다. 렌더링 수치는 `docs/PHASE_8_UI_REPORT.md`와 JSON 증거를 참조한다. 관측값은 SwiftShader 소프트웨어 렌더링 결과다.
