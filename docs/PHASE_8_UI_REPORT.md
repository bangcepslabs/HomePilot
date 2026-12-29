# Phase 8 UI 보완 결과

## 범위

이번 변경은 제품 화면과 가상 사무실 사용성, 격리 데모 환경에 한정했다. API 계약, 데이터베이스 schema, 운영 배포 구성은 변경하지 않았다. 데모 시나리오 데이터는 브라우저 메모리에서 만드는 합성 fixture로, 실제 서비스 관측이나 백엔드 연동 증거로 간주하지 않는다.

## 구현 및 화면 구성

- 가상 사무실을 픽셀 아트 사무 공간으로 구성했다. 작업 구역, 회의 공간, 서버 랙, 휴게 공간과 서비스별 책상을 배치한다.
- 서비스 수에 따라 3·4·5열 배치 옵션을 제공하고, 최대 30개 서비스까지 장면을 구성한다.
- 캐릭터를 선택하면 기존 서비스 상세 정보로 연결한다. 서비스 상태와 작업 상태를 분리하고, 알 수 없는 상태를 정상으로 표시하지 않는다. 중지 상태는 빈자리 표현을 사용한다.
- 이름, 역할, 색상 계열, 말풍선 및 움직임 설정은 브라우저 localStorage에 보관한다. 서버로 전송하지 않는다.
- 라이트/다크 외형, 확대·축소, 장식 및 애니메이션 줄이기 설정을 제공한다.
- `/demo/office`는 15개 합성 시나리오를 제공한다. 실제 API 요청은 없으며 외부 서비스, DB, 알림, AI, Docker 또는 복구 작업을 호출하지 않는다.
- 운영 기능 화면과 데모를 구분하는 안내를 표시한다. PixiJS 장면은 lazy chunk로 분리했다.

## 검증 결과

| 검사 | 결과 |
| --- | --- |
| Frontend typecheck | 통과 |
| ESLint | 통과 |
| Vitest | 10개 통과 |
| npm audit | high 이상 취약점 0개 |
| Production build | 통과. 초기 JS 373.66 kB, gzip 114.06 kB. 가상 사무실 renderer chunk 293.11 kB, gzip 92.07 kB. 데모 페이지 chunk 5.67 kB, gzip 2.69 kB |
| 기존 Playwright 전체 실행 | 24개 통과, 2개 건너뜀. 건너뛴 항목은 disposable 계정이 필요한 실제 서비스 연동 검증으로, 이 환경에 계정이 없어 실행하지 않았다. |
| 데모 브라우저 검사 | 15개 시나리오, API 요청 0건, 페이지 오류 0건. 1920×1080, 1440×900, 768×1024, 390×844, 360×800에서 가로 넘침 없음 |
| 백엔드 회귀 | 격리된 Docker test 이미지에서 170개 통과. 호스트 Python에는 해당 프로젝트 의존성이 없어 직접 실행하지 않았다. |
| Ruff 및 compileall | 격리 test 이미지에서 통과 |
| Compose 설정 | 기본, `docker-collector`, `test`, 운영 및 demo Compose 구성을 `config --quiet`로 확인. 운영/기본 profile 검사는 YAML 구성 확인이며 운영 서비스를 시작하지 않았다. |

### 가상 사무실 렌더링 관측

측정 JSON은 `artifacts/verification/phase8/ui/performance/rendering-5-10-30.json`에 있다. Chromium headless와 SwiftShader 소프트웨어 렌더링을 사용했다. 물리 GPU 결과로 해석해서는 안 된다.

| 서비스 수 | 관측 FPS | 프레임 평균 | 프레임 p95 | 프레임 최대 | JS heap 관측 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 5 | 30 | 33.89 ms | 33.40 ms | 50.0 ms | 약 15.2 MB |
| 10 | 30 | 34.03 ms | 33.40 ms | 50.0 ms | 약 15.2 MB |
| 30 | 20 | 51.94 ms | 66.60 ms | 66.7 ms | 약 15.2 MB |

표본은 각 배치 전환 후 약 8초 구간이다. FPS가 ticker의 보고값이며 Chromium SwiftShader에서 측정되어, 실제 GPU 성능이나 장시간 평균을 뜻하지 않는다. 브라우저 프로세스 CPU/RAM은 미측정이다. `performance.memory`는 Chromium 전용 heap 지표다. Sprite/texture 개수, 페이지 이동 뒤 WebGL context 해제는 이 측정에서 직접 계측하지 않았다.

## 격리 데모 실행

전용 Compose project `homepilot-ui-demo`, volume, network, `127.0.0.1:8095` 포트를 사용한다. 실제 실행 확인에서 `/ready`가 `ready`를 반환했고 컨테이너가 healthy였다. 데모의 Compose network는 host port publish를 위해 일반 bridge로 구성되어 egress 차단을 보장하지 않는다. 외부 기능은 설정상 비활성화되어 있고 Docker socket도 연결하지 않는다.

```powershell
docker compose -f deploy/compose.demo.yaml --env-file .env.demo.example up --build -d
```

데모 컨테이너는 사용자가 직접 확인할 수 있도록 검증 후 실행 상태로 남겼다. 중지하되 데이터 volume은 보존하려면 다음을 쓴다.

```powershell
docker compose -f deploy/compose.demo.yaml --env-file .env.demo.example stop
```

## 보존 증거

- `artifacts/verification/phase8/ui/after/`에 데스크톱, 태블릿, 모바일과 라이트/다크 캡처를 보존한다.
- 최신 데모 스크린샷은 `demo-office-desktop-1920-light.png`, `demo-office-desktop-1440-light.png`, `demo-office-desktop-1440-dark.png`, `demo-office-tablet-768-light.png`, `demo-office-mobile-390-light.png`, `demo-office-mobile-360-light.png`다.
- `artifacts/verification/phase8/ui/performance/demo-browser-check.json`에 반응형/오류 검사 결과를 보존한다.
- `artifacts/verification/phase8/ui/performance/rendering-5-10-30.json`에 렌더링 지표를 보존한다.
- `artifacts/verification/phase8/ui/video/phase8-ui-demo-30s.webm`에 30초 시연 녹화를 보존한다. 운영 정보나 인증정보는 포함하지 않는다.

## 제한 및 미완료 검증

- 운영 Ubuntu 환경의 실제 브라우저 및 GPU 검증은 수행하지 않았다.
- 실제 운영 API, Docker collector, AI, 외부 알림 및 복구 executor는 데모에서 사용하지 않았다.
- 브라우저 CPU/RAM, 다중 장시간 렌더링, WebGL context 해제와 저사양 물리 기기 결과는 미측정이다.
- PWA 설치와 오프라인 동작은 별도 모바일 실기기 검증이 필요하다.
- 로컬에 Gitleaks와 Trivy 실행 파일이 없어 이번 변경 기준 검사 및 이미지 SBOM 갱신은 실행하지 않았다. 기존 CI 결과를 이번 새 커밋 검증으로 대체하지 않는다.
- 전체 Git 이력 Gitleaks, Trivy DB revision 및 Linux runner 배포 검증도 미완료다.

## Git 상태

이 보고서는 `feature/phase-8-deployment` 브랜치의 로컬 Phase 8 UI 작업에 포함된다. 원격 push는 승인되지 않아 수행하지 않았다. 최종 로컬 commit과 작업 트리 상태는 작업 완료 보고에서 별도로 확인한다.
