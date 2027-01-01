# FastAPI 통합 데모

## Visual Demo와 차이

`/demo/office`는 브라우저 장면을 보여 주며 복구 API를 호출하지 않는다. 이 통합 데모는 별도 FastAPI와 임시 SQLite를 시작하고 실제 로그인, incident, 복구 승인, TEST 실행과 회복 흐름을 브라우저로 검사한다.

실행마다 임시 SQLite와 임시 관리자 계정을 만든다. 운영 DB, 운영 인증정보, Docker daemon, 외부 AI 및 알림 채널에는 연결하지 않는다. Health와 Recovery 대상은 loopback fixture이며 recovery는 `LOOPBACK_FIXTURE` TEST transport만 사용한다.

## 시나리오

- `manual`: 실제 fixture 장애 관측, incident, Dry Run, 재인증/승인, TEST executor, 신규 HEALTHY 관측 및 복구 결과 확인
- `automatic`: TEST 정책 평가, action 생성, Worker 실행과 신규 Health 기반 결과 확인
- `circuit`: fixture 실패 반복, circuit breaker 차단, 관리자 reset 및 감사 로그 확인
- `office`: 독립 FastAPI/SQLite에서 브라우저 로그인, fixture 서비스의 실제 관측 전이, Mock AI 결과 표시, 서비스 등록·캐릭터 자동 배치, 서비스별 동시 `SUCCESS`/`WORKING`/`UNKNOWN` projection 확인. 이 흐름은 API 응답을 가로채지 않으며 테스트 수집기가 기록한 관측을 사용한다.

각 시나리오는 별도 프로세스와 임시 DB로 실행한다. 비밀번호와 token은 subprocess 환경에만 전달하며 JSON, Markdown, PNG 증거에 쓰지 않는다. 생성 증거는 `HOMEPILOT_PHASE6_EVIDENCE_DIR` 아래에 둔다.

## 로컬 실행

Python backend 의존성과 `frontend` npm 의존성을 설치한 다음:

```bash
python scripts/phase8_integration_demo.py manual
python scripts/phase8_integration_demo.py automatic
python scripts/phase8_integration_demo.py circuit
python scripts/phase8_integration_demo.py office
```

선택적으로 다음 환경 변수로 loopback 포트와 증거 위치를 바꿀 수 있다.

```text
HOMEPILOT_PHASE6_API_PORT
HOMEPILOT_PHASE6_FRONTEND_PORT
HOMEPILOT_PHASE6_EVIDENCE_DIR
```

기본값은 API `8094`, frontend `5173`이다. 포트는 로컬에서 사용 중이지 않은 loopback 포트로 지정한다.

## Linux CI

`.github/workflows/deployment-linux.yml`의 `browser-integration-demo` job은 GitHub-hosted Ubuntu runner에서 Chromium과 locked dependency를 설치하고 세 시나리오를 실행한다. 실행 JSON 및 화면 증거는 14일 Artifact로 업로드한다. job의 성공 여부와 artifact 생성은 workflow run에서 확인한다.

이 workflow의 존재만으로 테스트 통과를 의미하지 않는다. 실패한 시나리오는 전체 job 실패로 남는다. 결과 artifact에 민감정보가 발견되면 공개 저장소에 올리지 말고 job 설계를 수정한다.
