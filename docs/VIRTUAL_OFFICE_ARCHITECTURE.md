# 가상 사무실 아키텍처

## 범위

Phase 4는 기존 HomePilot 서비스 레지스트리와 캐릭터 상태 API를 이용해 등록된 서비스를 2D 공간으로 표현합니다. 화면에서 서비스를 시작하거나 중지하는 기능, Docker daemon 접근, 운영 서비스 변경은 제공하지 않습니다.

## 데이터 흐름

1. React Router가 `/office` 경로를 엽니다. 이 경로와 PixiJS 렌더러는 동적 import로 분리되어 기본 대시보드 초기 로딩에서 빠집니다.
2. TanStack Query가 `GET /api/v1/services?limit=100&offset=0`, `GET /api/v1/characters/states`, `GET /api/v1/docker/containers`를 같은 origin으로 조회합니다. 조회 주기는 사용자 설정을 따릅니다.
3. 프런트엔드가 `service_id`로 캐릭터 상태를 서비스 레지스트리에 결합합니다. 레지스트리에 없는 Docker 발견 후보는 추가하지 않습니다.
4. PixiJS v8은 등록된 각 서비스의 단순 가구와 원본 픽셀 패턴 캐릭터를 그립니다. 상세 정보와 상태 목록은 React/HTML로 별도 제공합니다.
5. 선택한 서비스의 이벤트만 기존 이벤트 API에서 조회합니다. 페이지 이동 시 React Query가 구독을 해제하고 Pixi Application, ticker, DOM 리스너와 observer를 정리합니다.

```mermaid
flowchart LR
  API[FastAPI 서비스 및 캐릭터 API] --> Q[TanStack Query]
  Q --> M[서비스 ID 결합 및 신선도 처리]
  M --> P[지연 로딩 PixiJS 사무실]
  M --> H[접근 가능한 HTML 상태 목록과 상세]
  E[서비스 이벤트 API] --> H
```

## 렌더링과 성능

- PixiJS `8.24.0`을 정확한 npm 버전으로 고정합니다. `OfficeCanvas`는 별도 비동기 청크이고 가상 사무실 경로에 들어갈 때 로드됩니다.
- WebGL 렌더러를 사용하고 `ticker.maxFPS = 30`으로 제한합니다. 화면이 숨겨지거나 viewport에서 벗어나면 ticker를 멈춥니다.
- 운영체제의 `prefers-reduced-motion`을 초기값으로 사용하며 사용자가 화면에서 애니메이션을 끌 수 있습니다.
- 5개 열의 격자를 사용합니다. HTML 목록은 항상 제공되어 작은 화면, 키보드, WebGL 비지원 환경에서 상태를 확인할 수 있습니다.
- 줌 버튼과 포인터 드래그로 장면을 탐색합니다. 모바일에서는 캔버스가 가로 스크롤과 드래그 입력을 받습니다.
- 서비스 이름은 텍스처에 굽지 않고 독립된 Pixi Text로 표시합니다. 민감한 URL, label, inspect 응답은 장면에 사용하지 않습니다.

## 수집 경계

Docker Collector가 `NOT_CONFIGURED` 또는 `UNAVAILABLE`이면 해당 상태만 표시합니다. 실제 Docker 수집기가 비활성화된 상태에서 운영 컨테이너를 추정하거나 생성하지 않습니다. 브라우저가 표시하는 서비스 집합은 등록 API가 반환한 항목뿐입니다.

## 실패 동작

- 서비스나 캐릭터 API 오류: 개별 오류 안내와 가능한 서비스 목록을 유지합니다.
- Pixi/WebGL 초기화 실패: 캔버스 대신 React 서비스 목록과 상세 정보를 유지합니다.
- 캐릭터 상태 누락: `UNKNOWN`으로 표시합니다.
- 서비스 관측 `STALE`: `WORKING` 애니메이션을 지우고 `UNKNOWN` 캐릭터와 별도 `STALE` 건강 상태를 표시합니다.
- 메트릭이나 응답 값이 `null`이면 0을 만들어내지 않습니다.
