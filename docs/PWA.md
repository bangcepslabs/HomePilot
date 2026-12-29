# PWA 구성과 캐시 정책

## 현재 구현

- `frontend/index.html`이 Web App Manifest와 theme color를 연결합니다.
- manifest는 standalone display, 저장소 자체 SVG 192/512 아이콘, `any maskable` 아이콘 용도를 선언합니다.
- Service Worker 등록은 secure context 및 브라우저 지원 확인 뒤에 수행합니다. 로컬 HTTP loopback도 secure context로 취급될 수 있습니다.
- 설정 화면은 Service Worker 준비 및 브라우저 설치 이벤트를 안내합니다. 설치 이벤트가 없는 브라우저에서는 설치 버튼을 임의로 노출하지 않습니다.

## 캐시 allowlist

Service Worker는 same-origin GET의 `/assets/`와 `/icons/` 자원만 캐시합니다. `/`, HTML navigation, `/api/`, 로그인·세션·CSRF, 메트릭, 장애/복구, AI 결과는 캐시하지 않습니다. 네트워크가 끊긴 상태에서 저장된 운영 데이터를 정상 최신값처럼 표시하지 않습니다.

새 정적 자산 경로를 캐시 대상으로 추가할 때에는 경로 allowlist와 개인정보 영향부터 다시 검토합니다. HTTPS를 사용하지 않는 LAN 접근에서는 Service Worker 설치가 브라우저에 의해 제한될 수 있습니다.

## 검증 경계

개발 브라우저에서 manifest, secure-context 등록 코드, 정적 아이콘 캐시 경계를 확인할 수 있습니다. 실제 모바일 홈 화면 설치, 앱 아이콘 렌더링, HTTPS reverse proxy 구성 및 실기기 오프라인 동작은 운영 환경 검증 전입니다.
