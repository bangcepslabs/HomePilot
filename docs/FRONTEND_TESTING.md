# 프런트엔드 검증

## 개발 명령

저장소 `frontend` 폴더에서 Node.js 24.19.0과 npm을 사용합니다.

```sh
npm ci
npm run typecheck
npm run lint
npm test
npm run build
npx playwright install chromium
npm run e2e
npm run e2e:soak
```

Vite 개발 포트는 `127.0.0.1:5173`, FastAPI proxy 대상은 `127.0.0.1:8094`입니다. Playwright는 전용 브라우저 context 안에서 API fixture를 사용하고 운영 서버나 실제 인증정보에 연결하지 않습니다.

## 검사 범위

- TypeScript strict 검사, ESLint, Vite production build
- null 값을 0으로 표시하지 않는 포맷 단위 테스트
- 관리자 로그인 경로, 화면 데이터 출처, Docker 미구성 및 실제 컨테이너 미생성 화면의 데스크톱/모바일 browser test
- API 요청은 same-origin 쿠키를 사용하고 인증 token을 localStorage에 저장하지 않음
- 별도 `e2e:soak`은 15분 polling 확인용이며 기본 CI에서 매 push 실행하지 않음

E2E 스크린샷은 `artifacts/verification/phase3/`에 생성합니다. fixture 화면의 MOCK 상태를 검토 증거와 혼동하지 않도록 명시합니다.
