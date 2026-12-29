# PWA 및 캐시 경계

## 구현

Frontend에는 Web App Manifest, 앱 아이콘과 theme color가 있다. Service Worker는 지원 브라우저의 secure context에서 등록한다. localhost는 브라우저의 secure-context 예외로 취급될 수 있다.

Service Worker 캐시는 같은 origin의 정적 `/assets/` 및 `/icons/` GET 리소스로 제한한다. HTML navigation, API, 인증 세션, CSRF, 운영 데이터, incident, 복구 및 AI 결과는 캐시하지 않는다. 따라서 오프라인 상태에서도 최신 운영 현황을 사용할 수 있다고 보장하지 않는다.

## 확인된 상태와 제한

개발 Chromium에서 manifest, worker 등록 경로 및 정적 자산 cache allowlist를 확인했다. Phase 8 UI 데모 Compose의 화면 반응형 검사는 별도로 수행했지만 실제 Android/iOS 설치, push 알림, 오프라인 재로그인 또는 브라우저별 캐시 제거는 확인하지 않았다.

모바일에서 설치 여부를 확인하고, 로그아웃과 사용자 전환 때 민감한 정보가 캐시되지 않는지 운영 HTTPS 구성에서 검증해야 한다. 정적 자산 캐시 경로를 늘릴 경우 API 또는 사용자 데이터가 포함되지 않는지 다시 검토한다.
