# 캐릭터 및 시각 자산

## 직접 생성 자산

가상 사무실 캐릭터는 Canvas 2D로 32×44 pixel sprite를 런타임에 그립니다. 역할에 따라 팔레트와 작은 장식이 바뀌고 서비스 관측 상태를 색상 표식으로 표시합니다. 외부 이미지, 외부 CDN, 유료 에셋은 사용하지 않습니다.

홈 화면 아이콘은 `frontend/public/icons/homepilot-192.svg`, `homepilot-512.svg`의 저장소 자체 SVG입니다. 512 아이콘은 `any maskable` 용도로 선언했습니다.

## 한계

현재 역할별 sprite는 동일한 기본 body 형태를 공유합니다. 역할마다 고유 silhouette, walk/type/inspect/repair 애니메이션, 작업 공간 편집, 고해상도 모션은 제공하지 않습니다. 다음 단계에서 자산을 추가한다면 라이선스 출처를 `docs/ASSET_LICENSES.md`에 기록하고 저장소 자체 자산만 사용해야 합니다.
