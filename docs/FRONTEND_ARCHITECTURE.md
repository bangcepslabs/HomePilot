# 프런트엔드 아키텍처

## 목적과 범위

Phase 3은 기존 Phase 2 API를 읽어 홈서버 상태를 PC와 모바일에서 확인하는 React 단일 페이지 앱을 추가합니다. 서비스 제어, Docker 제어, 캐릭터 애니메이션, 실제 Ubuntu 배포는 포함하지 않습니다.

## 구성

- React 19.3.1, TypeScript 5.9.3, Vite 8.4.5
- React Router 8.5.5, TanStack Query 5.108.9, Zustand 5.1.0
- Tailwind CSS 4.3.5, shadcn/ui의 토큰 및 접근성 패턴을 따른 로컬 UI 구성요소
- Recharts 3.11.3, Lucide React 1.94.0
- Vitest 5.1.2, Playwright 1.66.1, ESLint 10.17.0
- Node.js 24.19.0 Alpine 이미지는 Docker 멀티스테이지 빌드에만 사용하며 런타임 이미지에는 포함하지 않습니다.

정확한 npm 의존성은 `frontend/package-lock.json`에 고정합니다. Docker Node 빌드 단계는 `node:24.19.0-alpine3.23` digest로, 기존 Python 런타임 단계는 Phase 2-1 digest 그대로 고정합니다.

## 데이터 흐름

브라우저 → same-origin FastAPI API → 기존 인증 및 응답 모델 → SQLite/수집기. Vite 개발 서버는 127.0.0.1:5173에서만 실행하고 API 요청을 127.0.0.1:8094로 proxy합니다. Docker 런타임에서는 빌드된 정적 파일을 FastAPI가 같은 origin에서 제공합니다.

TanStack Query가 서버 응답 캐시, 재요청, 오류 및 polling을 관리합니다. 호스트 현재값은 10초, 서비스/Docker는 기본 15초, 이벤트는 30초 간격이며 사용자가 서비스/Docker 갱신을 15/30/60초로 바꿀 수 있습니다. 브라우저 탭이 비활성 상태면 불필요한 요청을 줄이고 다시 포커스될 때 재검증합니다. 사용자 환경 설정(테마, 갱신 간격, 차트 기간, 표시 시간대)은 Zustand 및 `localStorage`에만 저장합니다.

## 경로

| 화면 | 데이터 계약 |
| --- | --- |
| 로그인 | `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `POST /api/v1/auth/logout` |
| 개요 | dashboard summary, system status, host metrics current/history, events |
| 호스트 | host info 및 current/history metrics |
| 서비스 목록/상세 | services, summary, detail, 제한된 registry PATCH |
| Docker 발견 | Docker containers; NOT_CONFIGURED/UNKNOWN/STALE/관측 결과를 구분 |
| 이벤트 | event list 및 summary |
| 환경 설정 | 화면 테마, 시간대 표시, 인스턴스 상태 |

Phase 4 연결을 위해 backend `/api/v1/characters/states` 응답 타입을 제공하지만 이번 UI에서는 캐릭터 및 가상 사무실을 표시하지 않습니다.

## 데이터 품질

응답 타입은 backend 계약과 일치합니다. `null` 수치는 “확인 불가”로 표시하고 0으로 치환하지 않습니다. `UNKNOWN`, `STALE`, `NOT_CONFIGURED`, `MOCK` 및 실제 collector 관측 출처를 별도로 표시합니다. Docker Collector가 없으면 빈 실제 컨테이너 표를 만들지 않고 미구성 안내를 표시합니다.

모든 날짜 표시는 브라우저 `Intl`을 사용해 `Asia/Seoul`로 변환합니다. API 및 내부 UTC 값은 원본으로 보존합니다.
## Phase 4 가상 사무실

`/office` 경로는 React Router의 `React.lazy`/`Suspense`로 분리하며, 가상 사무실에 진입한 뒤 PixiJS 캔버스를 별도 청크로 불러옵니다. 초기 dashboard JavaScript bundle에는 PixiJS 렌더러가 들어가지 않습니다. 서비스 및 캐릭터 데이터는 각각 기존 `services`와 `characters` TanStack Query cache key를 사용해 기존 polling과 결합합니다. 서비스 상태 외에 선택 서비스 이벤트를 기존 events endpoint에서 요청합니다.

실제 등록 서비스만 화면에 넣고 `service_id`로 API 상태를 결합합니다. 캐릭터 API 응답이 없으면 `UNKNOWN`, 서비스 Health가 `STALE`이면 이전 작업 상태와 무관하게 `UNKNOWN`으로 그립니다. 상태 목록, 서비스 상세 및 장애 표시는 Pixi canvas 바깥의 React/HTML입니다. WebGL이 시작되지 않아도 텍스트 목록을 사용할 수 있습니다.

PixiJS `8.24.0`은 exact version으로 고정했습니다. 최대 30 FPS, 문서 hidden/offscreen 시 ticker 중지, reduced motion 지원과 경로 해제 시 Application/observer/listener 정리를 구현했습니다. 새 경로의 설계 및 상태 규칙은 [가상 사무실 아키텍처](VIRTUAL_OFFICE_ARCHITECTURE.md)와 [캐릭터 상태 매핑](CHARACTER_STATE_MAPPING.md)을 참조합니다.

Vite 개발 proxy는 API 요청의 `Origin`을 `http://127.0.0.1:8094`로 고정 전달합니다. 이 설정은 개발 proxy의 upstream 요청에만 적용하며 FastAPI의 same-origin 검사 조건은 그대로 유지합니다.
